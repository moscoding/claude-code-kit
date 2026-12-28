#!/usr/bin/env python3
"""Проверка итогового проекта из корня followup-kit после слияния PR.

Для запуска нужны --docker или --local. Своя задача добавляет --own.
Подробнее о правах запуска, структуре и границах проверки в capstone/README.md.
Скрипт читает main через Git, обновляет указатели origin через git fetch,
читает сведения о PR через gh. Каждый запуск получает новую копию файлов main.
"""
import base64
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile

KIT_ROOT = pathlib.Path(__file__).resolve().parents[2]
PROBE = pathlib.Path(__file__).resolve().parent / "probe"
sys.path.insert(0, str(KIT_ROOT / "kitlib"))
from check import Check, Result, Stop  # noqa: E402

from replay import mode, run_copy, ReplayError, MAX_FILE  # noqa: E402

OWN = "--own" in sys.argv
STUDY_SCRIPT = "scripts/check_followup.py"
STUDY_INPUTS = ["inputs/notes.md", "inputs/notes-hard.md", "inputs/notes-repeat.md"]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
SAFE_EMAIL = re.compile(r"@(?:[A-Za-z0-9-]+\.)*example\.(?:com|org|net)$|@users\.noreply\.github\.com$", re.I)
PHONE = re.compile(r"(?<!\d)(?:\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?!\d)")
TOKEN = re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
                   r"|xox[abp]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
ENV_FILE = re.compile(r"(^|/)\.env(\.[^/]+)?$")

check = Check("Проверка итогового проекта" + (" (своя задача)" if OWN else ""))
ctx = {}


def run(cmd, cwd=None, timeout=120, env=None):
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(cmd, 124, "", str(exc))


def git(*args, timeout=60):
    res = run(["git", "-C", str(ctx["repo"]), *args], timeout=timeout)
    return res.stdout if res.returncode == 0 else None


def show(path):
    return git("show", f"{ctx['main']}:{path}")


def first_add(*pathspecs):
    out = git("log", ctx["main"], "--diff-filter=A", "--topo-order", "--reverse", "--format=%H", "--", *pathspecs) or ""
    lines = out.split()
    return lines[0] if lines else None


def earlier(a, b):
    if not a or not b or a == b:
        return False
    return run(["git", "-C", str(ctx["repo"]), "merge-base", "--is-ancestor", a, b]).returncode == 0


def subject(sha):
    return (git("log", "-1", "--format=%h «%s»", sha) or sha[:7]).strip()


def gh_json(*args):
    res = run(["gh", *args], timeout=90)
    if res.returncode != 0:
        return None
    try:
        return json.loads(res.stdout)
    except json.JSONDecodeError:
        return None


def execution(args, replacements=None):
    files = {**ctx["files"], **(replacements or {})}
    runner = pathlib.Path(__file__).with_name("isolated.py").read_text(encoding="utf-8")
    spec = {"args": args, "files": {p: base64.b64encode(v).decode("ascii") for p, v in files.items()}}
    data = json.dumps(spec).encode()
    try:
        return json.loads(run_copy(ctx["mode"], runner, data, {
            12: "Запуск занял больше 20 секунд.",
            13: "В проекте недопустимый путь.",
            14: "Вывод длиннее 64 КиБ. Уберите отладочные сообщения.",
            15: "В копии появился особый файл, ссылка или файл больше 4 МиБ.",
        }, "журнал запуска"))
    except ReplayError as exc:
        raise Stop(str(exc)) from exc


def run_script(notes, result, probe=None):
    return execution([ctx["script"], notes, result], {notes: (PROBE / probe).read_bytes()} if probe else None)


def changed():
    return Result(False, fail="Во время запуска изменились файлы проекта",
                  hint="сравните входы и результаты. Скрипт проверки только печатает ответ, тесты пишут во временную папку.")


def result_path(path):
    rel = pathlib.PurePosixPath(path)
    return (path.startswith("outputs/") and not rel.name.startswith(".")
            and rel.name != "review.md" and bool(ctx["files"].get(path, b"").strip()))


@check.before
def _setup():
    try:
        ctx["mode"] = mode()
    except ReplayError as exc:
        raise Stop(str(exc)) from exc
    if set(sys.argv[1:]) - {"--own", "--local", "--docker"}:
        raise Stop("Укажите --docker или --local. Для своей задачи добавьте --own.")
    top = run(["git", "rev-parse", "--show-toplevel"])
    if top.returncode != 0:
        raise Stop("Здесь нет Git-репозитория. Запускайте проверку из корня followup-kit:",
                   "python3 ../claude-code-kit/capstone/checks/check_capstone.py")
    ctx["repo"] = pathlib.Path(top.stdout.strip())
    ctx["main"] = next((b for b in ("main", "master") if git("rev-parse", "-q", "--verify", b)), None)
    if not ctx["main"]:
        raise Stop("В репозитории нет ветки main. Первый коммит «Каркас и учебные данные» идёт в main.")
    branch = ctx["main"]
    if os.environ.get("GH_REPO"):
        raise Stop("Для проверки используйте origin. Уберите GH_REPO из окружения этой команды.")
    if not git("remote", "get-url", "origin"):
        raise Stop("Для проверки PR нужен origin с вашей закрытой копией учебного проекта.")
    if git("fetch", "-q", "origin", branch, timeout=90) is None:
        raise Stop("Не удалось обновить сведения об origin. Проверьте сеть и доступ к репозиторию.")
    local = (git("rev-parse", branch) or "").strip()
    remote = (git("rev-parse", "-q", "--verify", "FETCH_HEAD") or "").strip()
    if not local or local != remote:
        raise Stop(f"Локальная ветка {branch} отличается от {branch} на GitHub.",
                   f"Сохраните свою работу и сравните ветки. После слияния PR обновите {branch} через git pull --ff-only.")
    ctx["branch"] = branch
    ctx["main"] = main = local
    ctx["tracked"] = set((git("-c", "core.quotepath=false", "ls-tree", "-rz", "--name-only", main) or "").split("\0")) - {""}
    if not OWN and "inputs/notes.md" not in ctx["tracked"]:
        raise Stop(f"В {branch} нет inputs/notes.md учебного маршрута.",
                   "Если пакет собран на своей задаче, запустите проверку с флагом --own.")
    archive = subprocess.run(["git", "-C", str(ctx["repo"]), "archive", main], capture_output=True)
    if archive.returncode:
        raise Stop("Не удалось прочитать main через git archive.")
    ctx["files"] = {}
    total = 0
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        for member in tar:
            path = pathlib.Path(member.name)
            if path.is_absolute() or ".." in path.parts or path.as_posix() != member.name:
                raise Stop("В архиве есть недопустимый путь.")
            if member.isdir():
                continue
            if (not member.isreg() or member.name in ctx["files"] or member.size > MAX_FILE):
                raise Stop("Для учебной проверки нужны обычные файлы до 4 МиБ, без ссылок.")
            total += member.size
            if total > 12 * 1024 * 1024:
                raise Stop("Для учебного проекта используйте небольшие вымышленные примеры, суммарно до 12 МиБ.")
            ctx["files"][member.name] = tar.extractfile(member).read()
    if set(ctx["files"]) != ctx["tracked"]:
        raise Stop("git archive не содержит все файлы main. Проверьте правила архива и вложенные репозитории.")
    if OWN:
        scripts = sorted(p for p in ctx["tracked"] if re.fullmatch(r"scripts/check_[^/]+\.py", p))
        if len(scripts) > 1:
            raise Stop("В своём проекте выберите один основной scripts/check_*.py. Дайте вспомогательным скриптам другие имена.")
        ctx["script"] = scripts[0] if scripts else None
    else:
        ctx["script"] = STUDY_SCRIPT if STUDY_SCRIPT in ctx["tracked"] else None
    ctx["tests"] = sorted(p for p in ctx["tracked"] if re.fullmatch(r"tests/(?:[^/]+/)*test[^/]*\.py", p))


@check.criterion("Каркас")
def _frame():
    missing = [f for f in ("CLAUDE.md", "brief.md", ".claude/settings.json") if f not in ctx["tracked"]]
    if missing:
        return Result(False, fail=f"В main нет: {', '.join(missing)}",
                      hint="каркас переносят из launch-kit в первом коммите «Каркас и учебные данные».")
    try:
        deny = json.loads(show(".claude/settings.json") or "{}").get("permissions", {}).get("deny", [])
    except (json.JSONDecodeError, AttributeError):
        return Result(False, fail=".claude/settings.json не читается как JSON",
                      hint="попросите Claude показать файл и исправить синтаксис.")
    rules = deny if isinstance(deny, list) else []
    lacks = [d for d in ("inputs", "tests") if not any(f"Edit({start}{d}/**)" in rules for start in ("/", "./"))]
    return Result(not lacks, pass_="Каркас на месте: CLAUDE.md, бриф, запреты правок inputs/ и tests/",
                  fail="В deny файла .claude/settings.json нет запрета правок: " + ", ".join(d + "/" for d in lacks),
                  hint="правила вида Edit(/inputs/**) и Edit(/tests/**); tests/ закрывают после коммита теста.")


@check.criterion("Входы")
def _inputs():
    if not OWN:
        absent = [f for f in STUDY_INPUTS if f not in ctx["tracked"]]
        if absent:
            return Result(False, fail="В main нет учебных заметок: " + ", ".join(absent),
                          hint="три файла заметок создают в подготовке и коммитят первым коммитом.")
    commits = (git("log", ctx["main"], "--full-history", "--no-merges", "--topo-order", "--reverse", "--format=%H", "--", "inputs/") or "").split()
    if not commits:
        return Result(False, fail="В main нет папки inputs/", hint="входы лежат в inputs/ с первого коммита.")
    roots = (git("rev-list", "--max-parents=0", ctx["main"]) or "").split()
    if roots != [commits[0]]:
        return Result(False, fail="У проекта должен быть один начальный коммит с исходными данными",
                      hint="сопоставьте первое появление inputs/ с началом истории. Не переписывайте уже опубликованную историю.")
    before = git("rev-parse", f"{commits[0]}:inputs")
    same = bool(before and before == git("rev-parse", f"{ctx['main']}:inputs")
                and any(p.startswith("inputs/") and ctx["files"][p].strip() for p in ctx["tracked"]))
    details = [f"История помнит правки входов в обычных коммитах: {len(commits) - 1}; содержимое вернулось к исходному."] \
        if same and len(commits) > 1 else []
    return Result(same, pass_=f"inputs/ в main такие же, как в коммите {subject(commits[0])}",
                  fail=f"inputs/ изменены после коммита {subject(commits[0])}",
                  hint=["входы не правят под результат. Найдите правку: git log --oneline -- inputs/,",
                        "отмените её через git revert в ветке и PR и опишите случай в review.md."],
                  details=details)


def _first_result():
    if not OWN:
        return first_add("outputs/followup.md")
    out = git("-c", "core.quotepath=false", "log", ctx["main"], "--diff-filter=A", "--topo-order", "--reverse", "--name-only", "--format=@%H", "--", "outputs/") or ""
    sha = None
    for line in out.splitlines():
        if line.startswith("@"):
            sha = line[1:]
        elif result_path(line):
            return sha
    return None


@check.criterion("Критерии раньше результата")
def _criteria_first():
    acc, res = first_add("work/acceptance.md"), _first_result()
    if not acc:
        return Result(False, fail="В main нет work/acceptance.md", hint="критерии приёмки — шаг ❷.")
    if not res:
        return Result(False, fail="В main нет результата в outputs/", hint="первый проход — шаг ❺.")
    return Result(earlier(acc, res),
                  pass_=f"Критерии ({subject(acc)}) закоммичены раньше результата ({subject(res)})",
                  fail="Результат появился раньше критериев приёмки или в одном коммите с ними",
                  hint="критерии коммитят отдельно и до первого прохода: иначе их подгоняют под результат.")


@check.criterion("Тест раньше скрипта")
def _test_first():
    if not ctx["tests"]:
        return Result(False, fail="В main нет тестов tests/test_*.py", hint="тест — шаг ❸, до скрипта.")
    if not ctx["script"]:
        return Result(False, fail="В main нет скрипта проверки " + ("scripts/check_*.py" if OWN else STUDY_SCRIPT),
                      hint="скрипт — шаг ❹.")
    t, s = first_add(*ctx["tests"]), first_add(ctx["script"])
    return Result(earlier(t, s), pass_=f"Тест ({subject(t)}) закоммичен раньше скрипта ({subject(s)})",
                  fail="Тест закоммичен вместе со скриптом или после него",
                  hint="сначала сохраните тест отдельным коммитом. Сам факт отсутствия скрипта ничего не говорит о качестве теста.")


@check.criterion("Тесты зелёные")
def _tests_green():
    if not ctx["tests"]:
        return Result(False, fail="Тестов нет, запускать нечего", hint="тест — шаг ❸.")
    code, out, clean = execution(["-m", "unittest", "-v"])
    if not clean:
        return changed()
    ran = re.findall(r"^Ran (\d+) tests?", out, re.M)
    n = int(ran[-1]) if ran else 0
    ok = code == 0 and re.search(r"^OK\s*$", out, re.M)
    if n == 0:
        return Result(False, fail="python3 -m unittest в main не нашёл ни одного теста",
                      hint="нужен пустой tests/__init__.py, а имена файлов тестов начинаются с test.")
    ctx["ran"] = n
    if not ok:
        return Result(False, fail=f"python3 -m unittest в main: Ran {n}, итог не OK",
                      hint="запустите python3 -m unittest -v в main. Разберите причину падения или пропуска.")
    minimum = 3 if OWN else 4
    ctx["green"] = True
    return Result(n >= minimum, pass_=f"python3 -m unittest в main. Ran {n} tests, OK",
                  fail=f"В main запустилось тестов {n}, требуется не меньше {minimum}",
                  hint="сверьте случаи со своими критериями. Нужен пример, на котором скрипт обязан сообщить о нарушении.")


@check.criterion("Скрипт проверки")
def _script():
    if not ctx["script"]:
        return Result(False, fail="В main нет скрипта проверки", hint="напишите скрипт после теста.")
    if OWN:
        if not ctx.get("green"):
            return Result(False, fail="Сначала добейтесь успешного запуска исходных тестов")
        # По заданию тесты запускают программу через командную строку. Ошибка
        # импорта вместо падения утверждения ничего не говорит о качестве теста.
        code, out, clean = execution(["-m", "unittest", "-v"], {ctx["script"]: b'print("OK")\n'})
        if not clean:
            return changed()
        ran = re.findall(r"^Ran (\d+) tests?", out, re.M)
        caught = bool(code == 1 and ran and int(ran[-1]) == ctx["ran"] and
                      re.search(r"^FAIL: ", out, re.M) and "AssertionError" in out and
                      not re.search(r"^ERROR: ", out, re.M))
        return Result(caught, pass_="Тест поймал замену скрипта программой, которая всегда отвечает OK",
                      fail="На заведомо неверной версии нет падения по ожидаемому значению либо запуск завершился ошибкой",
                      hint="запускайте сам скрипт как команду. Для ошибочного результата проверьте код 1 и объяснение.")
    followup = "outputs/followup.md"
    if not result_path(followup):
        return Result(False, fail="Нет содержимого outputs/followup.md", hint="сохраните и проверьте первые итоги.")
    notes = "inputs/notes.md"
    code_ok, out_ok, clean = run_script(notes, followup)
    if not clean:
        return changed()
    if code_ok != 0 or out_ok.strip() != "OK":
        return Result(False, fail="На inputs/notes.md и outputs/followup.md скрипт не печатает OK",
                      hint=f"запустите python3 {STUDY_SCRIPT} inputs/notes.md outputs/followup.md и сверьте правила.")
    code_maybe, out_maybe, clean = run_script(notes, followup, "notes-maybe.md")
    if not clean:
        return changed()
    if code_maybe != 1 or "Илья" not in out_maybe or "Traceback" in out_maybe:
        return Result(False, fail="Скрипт пропустил владельца, названного в заметках только с «возможно»",
                      hint=["правило ловит одну формулировку, а не слово «возможно» в строке с владельцем.",
                            "Меняют его вслед за критериями: правило, отдельным коммитом тест, затем скрипт."])
    code_gone, out_gone, clean = run_script(notes, followup, "notes-missing.md")
    if not clean:
        return changed()
    if code_gone != 1 or "Илья" not in out_gone or "Traceback" in out_gone:
        return Result(False, fail="Скрипт пропустил владельца, которого нет в заметках",
                      hint="каждый владелец из итогов должен найтись в заметках как исполнитель.")
    return Result(True, pass_="Скрипт различает прямое поручение, предположение и отсутствие имени. Файлы в копиях сохранились.")


@check.criterion("Результаты")
def _results():
    if OWN:
        outs = [p for p in ctx["tracked"] if result_path(p)]
        return Result(len(outs) >= 3, pass_=f"Непустых результатов в outputs/ как минимум три. Содержание проверьте сами.",
                      fail="Нужно три разных непустых файла в outputs/", hint="сохраните основной, трудный и повторный результаты.")
    f, h = show("outputs/followup.md") or "", show("outputs/followup-hard.md")
    lacks = [w for w in ("Марина", "Илья", "18 июля") if w not in f]
    for name in ("Марина", "Илья"):
        if not re.search(rf"владелец:\s*{name}\s*;", f, re.I):
            lacks.append(name)
    if lacks or "Никит" in f:
        return Result(False, fail="outputs/followup.md не сходится с заметками",
                      hint="сверьте каждый пункт с inputs/notes.md: владельцы, дата, ничего сверх заметок.")
    if h is None:
        return Result(False, fail="В main нет outputs/followup-hard.md", hint="спорное место — шаг ❻.")
    if re.search(r"владел\w*\W{0,3}\s*Никит", h, re.I) or not re.search(r"баннер[^\n]*владелец:\s*уточнить\s*;", h, re.I):
        return Result(False, fail="В outputs/followup-hard.md владельцем баннеров стоит не «уточнить»",
                      hint="предположение «возможно, возьмёт» не делает человека владельцем: правьте критерии и повторите проход.")
    if not ctx["script"]:
        return Result(False, fail="В main нет скрипта для проверки второго результата")
    code, out, clean = run_script("inputs/notes-hard.md", "outputs/followup-hard.md")
    if not clean:
        return changed()
    return Result(code == 0 and out.strip() == "OK", pass_="В итогах есть нужные поля. Второй пример прошёл скрипт. Сверьте остальные факты сами.",
                  fail="Скрипт проверки находит нарушения в outputs/followup-hard.md",
                  hint=f"запустите python3 {STUDY_SCRIPT} inputs/notes-hard.md outputs/followup-hard.md.")


def fields(text, names):
    # Читаем ровно одну строку каждого поля. Смысл записи проверяет человек.
    values = {}
    for key in names:
        matches = re.findall(r"^[ \t]*" + re.escape(key) + r":[ \t]*([^\r\n]+)$", text, re.M | re.I)
        if len(matches) == 1 and len(matches[0].strip()) >= 8:
            values[key] = matches[0].strip()
    return values, [name for name in names if name not in values]


@check.criterion("Разбор")
def _review():
    text = show("outputs/review.md") or ""
    parts, lacks = fields(text, ["Источник", "Ожидание", "Наблюдение", "Решение", "Проверка"])
    if lacks:
        return Result(False, fail="В outputs/review.md заполните строки " + ", ".join(lacks),
                      hint="укажите файл и точную цитату. Опишите ход проверки, даже если результат вас устроил.")
    src, _, quote = parts["Источник"].partition(" — ")
    quote = quote.strip().strip("«»\"")
    ok = (src.startswith("inputs/") and src in ctx["tracked"] and len(quote) >= 5
          and quote in (show(src) or ""))
    return Result(ok, pass_="Цитата из разбора нашлась в исходном файле. Обоснованность решения оцените сами.",
                  fail="Источник в outputs/review.md не удалось сверить",
                  hint="формат строки «Источник: inputs/имя.md — точная цитата из файла». Для своих данных возьмите текстовый пример.")


def skills():
    for path in sorted(ctx["tracked"]):
        match = re.fullmatch(r"\.claude/skills/([a-z0-9-]+)/SKILL\.md", path)
        if not match or (not OWN and match[1] != "followup"):
            continue
        name = match[1]
        text = (show(path) or "").replace("\r\n", "\n")
        meta = re.match(r"\A---\n(.*?)\n---\n(.*)", text, re.S)
        if not meta:
            continue
        head, body = meta.groups()
        if not all(re.search("^" + rule + "[ \t]*$", head, re.M) for rule in (
            r"name:[ \t]*" + name, r"description:[ \t]*\S[^\n]+", r"disable-model-invocation:[ \t]*true"
        )):
            continue
        # Задание просит явную команду отдельной строкой. Это проверка
        # инструкции, а не наблюдение за выполнением в Claude.
        if ctx["script"] and re.search(r"^python3 " + re.escape(ctx["script"]) +
                                        r" [^\s]+ [^\s]+[ \t]*$", body, re.M):
            yield name


@check.criterion("Навык по команде")
def _automation():
    name = next(skills(), None)
    return Result(bool(name), pass_=f"В инструкции /{name} есть ручной вызов и команда проверки. Выполнение подтвердите отдельно.",
                  fail="Не найден навык для ручного запуска с явной командой проверки в теле инструкции",
                  hint="сверьте имя папки, name, description и disable-model-invocation. Напишите команду python3 со скриптом и двумя аргументами отдельной строкой.")


@check.criterion("Передача и повтор")
def _handoff():
    text = show("handoff.md") or ""
    chunk = re.search(r"^## Как продолжить[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    section = chunk[1] if chunk else ""
    if not re.search(r"^python3 -m unittest(?: -v)?[ \t]*$", section, re.M) or "outputs/review.md" not in section:
        return Result(False, fail="В handoff.md нужен раздел «Как продолжить» с командой запуска тестов и ссылкой на разбор",
                      hint="поместите python3 -m unittest -v на отдельную строку. Укажите, где найти outputs/review.md.")
    log, absent = fields(show("outputs/review.md") or "", ["Вызов", "Итог", "Сверка"])
    if absent:
        return Result(False, fail="В записи о повторе не хватает строк " + ", ".join(absent),
                      hint="в outputs/review.md запишите команду с обоими путями, что изменилось и что осталось прежним.")
    call = re.fullmatch(r"/([a-z0-9-]+) (inputs/[^\s]+) (outputs/[^\s]+)", log["Вызов"])
    if not call or log["Вызов"] not in section or call[2] not in ctx["tracked"] or not result_path(call[3]):
        return Result(False, fail="Вызов из разбора не совпал с инструкцией или не найдены файлы из него",
                      hint="сверьте пути к новому входу и результату в разделе «Как продолжить» и строке «Вызов» в разборе.")
    if call[1] not in skills():
        return Result(False, fail="Имя из записи о повторе не соответствует проверенному навыку")
    predicted, repeat = first_add("work/forecast.md"), first_add(call[3])
    if not earlier(predicted, repeat):
        return Result(False, fail="Отдельный прогноз в work/forecast.md должен появиться раньше результата повтора")
    forecast_at_repeat = git("rev-parse", f"{repeat}^:work/forecast.md")
    prediction = git("show", f"{repeat}^:work/forecast.md") or ""
    _, missing = fields(prediction, ["Изменится", "Сохранится"])
    if missing or call[2] not in prediction or forecast_at_repeat != git("rev-parse", f"{ctx['main']}:work/forecast.md"):
        return Result(False, fail="Нужен исходный прогноз с путём нового входа и строками «Изменится» и «Сохранится»",
                      hint="прогноз не подгоняют под итог. Расхождение объясните в outputs/review.md.")
    if OWN:
        return Result(True, pass_="Нашлись разбор, прогноз до повтора и непустой результат. Попросите получателя повторить работу.")
    if (call[2], call[3]) != ("inputs/notes-repeat.md", "outputs/repeat.md"):
        return Result(False, fail="В учебном примере для повтора нужны notes-repeat.md и отдельный repeat.md")
    rep = (show(call[3]) or "").lower().replace("ё", "е")
    date = bool(re.search(r"\b25\s+июля\b", rep)) and not re.search(r"\b18\s+июля\b", rep)
    budget = any("бюджет" in line and re.search(r"не\s+подтвержд|уточн|открыт|не\s+соглас|не\s+утвержд", line)
                 for line in rep.splitlines())
    draft = "черновик" in rep and not re.search(r"письмо\s+отправлено", rep)
    return Result(date and budget and draft,
                  pass_="Нашлись прогноз, запись о повторе, дата, статус бюджета и черновик. Содержание и факт запуска сверьте сами.",
                  fail="Проверьте актуальную дату, статус бюджета и черновик в outputs/repeat.md",
                  hint="сравните с новыми заметками. Укажите статус в строке с бюджетом и обозначьте черновик письма.")


@check.criterion("PR")
def _pr():
    if shutil.which("gh") is None:
        return Result(False, fail="GitHub CLI не найден", hint="brew install gh, затем gh auth login.")
    if run(["gh", "auth", "status"]).returncode != 0:
        return Result(False, fail="GitHub CLI не вошёл в аккаунт", hint="gh auth login во встроенном терминале.")
    info = gh_json("repo", "view", "--json", "nameWithOwner,visibility,defaultBranchRef")
    if not info:
        return Result(False, fail="Репозиторий на GitHub не найден",
                      hint="gh repo create followup-kit --private --source=. --remote=origin --push — подготовка.")
    if info.get("visibility") != "PRIVATE":
        return Result(False, fail=f"Репозиторий {info['nameWithOwner']} открыт всем",
                      hint="сделайте его закрытым: Settings репозитория на GitHub, раздел Danger Zone.")
    default = (info.get("defaultBranchRef") or {}).get("name") or ctx["branch"]
    if default != ctx["branch"]:
        return Result(False, fail="Основная ветка на GitHub отличается от проверяемой локальной ветки")
    prs = gh_json("pr", "list", "--state", "merged", "--limit", "100",
                  "--json", "number,body,baseRefName,files,mergeCommit") or []
    for pr in prs:
        paths = {f.get("path") for f in pr.get("files") or []}
        sha = (pr.get("mergeCommit") or {}).get("oid") or ""
        if (pr.get("baseRefName") != default or ctx["script"] not in paths
                or not paths.intersection(ctx["tests"]) or not any(result_path(p) for p in paths if p)
                or not re.fullmatch("[0-9a-f]{40,64}", sha)
                or (sha != ctx["main"] and not earlier(sha, ctx["main"]))):
            continue
        body = (pr.get("body") or "").replace("\r", "")
        result = re.search(r"^Проверка: python3 -m unittest(?: -v)? — Ran (\d+) tests, OK\.?[ \t]*$", body, re.M)
        return Result(bool(result and int(result[1]) == ctx.get("ran")),
                      pass_=f"Закрытый репозиторий. PR #{pr['number']} есть в истории {default}, число тестов совпало с запуском.",
                      fail=f"В описании PR #{pr['number']} нет команды с совпадающим числом пройденных тестов",
                      hint="сверьте журнал и main. Формат строки «Проверка: python3 -m unittest -v — Ran N tests, OK».")
    return Result(False, fail=f"Не нашёл в {default} слитый PR со скриптом, тестом и результатом",
                  hint="проверьте origin и историю. Видны последние 100 слитых PR и доступная GitHub CLI часть списка файлов.")


@check.criterion("Секреты")
def _secrets():
    env_files = sorted(p for p in ctx["tracked"] if ENV_FILE.search(p) and not p.endswith(".env.example"))
    if env_files:
        return Result(False, fail="В репозитории файл с секретами: " + ", ".join(env_files),
                      hint="удалите его из Git, добавьте в .gitignore и отзовите ключ: история его помнит.")
    found = []
    for rel in sorted(ctx["tracked"]):
        text = ctx["files"][rel].decode("utf-8", "ignore")
        kinds = []
        if any(not SAFE_EMAIL.search(m.group(0)) for m in EMAIL.finditer(text)):
            kinds.append("email")
        if PHONE.search(text):
            kinds.append("телефон")
        if TOKEN.search(text):
            kinds.append("похоже на ключ")
        if kinds:
            found.append(f"{rel} ({', '.join(kinds)})")
    return Result(not found, pass_="В файлах main не встретились известные проверке шаблоны ключей и контактов. Историю и скрытые данные проверьте отдельно",
                  fail="Найдены данные, которым не место в пакете", details=found[:10],
                  hint="замените на мок-данные (email на example.com); ключ, попавший в коммит, отзывают.")


if __name__ == "__main__":
    check.run()
