"""Проверка практики «Отчёт по рекламным каналам».

Запуск из папки launch-kit после коммита:
    python3 ../claude-code-kit/channels-report/checks/check_channels.py --docker
    # --local только для своего проверенного кода без изоляции.

Критерии:
1. inputs/campaigns.csv, inputs/tasks.csv и inputs/period-test.csv совпадают с учебным набором;
2. есть outputs/channel-summary.csv (если нет — проверка останавливается);
3. в сводке семь каналов;
4. суммы spend и revenue по каналам равны контрольным;
5. CPL пяти каналов с расходом совпадает с контрольным (до 0,01);
6. у organic и unknown CPL не посчитан;
7. outputs/channels.svg содержит названия семи каналов, в том числе двух без CPL;
8. граница периода: report.py на пробных данных берёт 1 и 3 мая и не берёт 30 апреля и 4 мая;
9. в outputs/status.html есть названия задач, вывод, подпись раздела и график;
10. повторный запуск report.py и build_status.py даёт побайтно те же файлы;
11. повтор на файлах из одного коммита с проверкой порядка команд в outputs/method.md.

Проверка передаёт в отдельную папку три CSV и два скрипта.
Только --docker изолирует запуск от сети и остальных файлов проекта.
Без выбора режима студенческий код не выполняется.
"""
import base64
import csv
import hashlib
import math
import io
import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT.parent / "kitlib"))
from check import Check, Result, Stop  # noqa: E402

from replay import MAX_FILE, ReplayError, checked_bytes, mode, run_copy  # noqa: E402

PROJECT = Path.cwd()
EXP = json.loads((KIT / "checks" / "expected" / "channels.json").read_text(encoding="utf-8"))
check = Check("Проверка практики «Отчёт по рекламным каналам»")
state = {}


def norm_text(t):
    lines = [line.rstrip() for line in t.replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def num(s):
    s = re.sub(r"[\s  ]", "", s or "")
    if not s:
        return None
    try:
        value = float(s.replace(",", "."))
        return value if math.isfinite(value) else None
    except ValueError:
        return None


def read_summary(path):
    rows = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))))
    return [{(k or "").strip().lower(): (v or "") for k, v in r.items() if k is not None} for r in rows]


def clean_sources():
    """Выгружаем файлы одного коммита. Ни рабочая папка, ни старые результаты в запуск не попадают."""
    def git(*args):
        try:
            return subprocess.run(["git", *args], cwd=PROJECT, timeout=15, check=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
        except (OSError, subprocess.SubprocessError) as exc:
            raise ReplayError("Откройте корень проекта с сохранённым коммитом Git.") from exc

    if git("rev-parse", "--show-prefix").strip():
        raise ReplayError("Запустите проверку из корня проекта.")
    revision = git("rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    snapshot = {}
    files = [*SOURCES, METHOD, *RESULTS]
    for entry in git("ls-tree", "-rlz", revision, "--", *files).split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        name = os.fsdecode(name)
        if name not in files:
            continue
        perm, kind, oid, size = meta.split()
        if perm not in (b"100644", b"100755") or kind != b"blob" or int(size) > MAX_FILE:
            raise ReplayError(f"В коммите нужен обычный файл до 4 МиБ: {name}.")
        data = git("cat-file", "blob", oid.decode())
        # На Windows Git может менять окончания строк при извлечении текстовых файлов.
        local = checked_bytes(PROJECT, name)
        if local.replace(b"\r\n", b"\n") != data.replace(b"\r\n", b"\n"):
            raise ReplayError(f"Версия в рабочей папке отличается от последнего коммита: {name}.")
        snapshot[name] = data
    for name in files:
        if name not in snapshot:
            raise ReplayError(f"В последнем коммите нет {name}.")
    return snapshot


# Запускаются ровно две известные программы. Никаких команд из текста Markdown.
_JOB = r"""
import base64, csv, hashlib, io, json, pathlib, stat, subprocess, sys
P = pathlib.Path
spec = json.loads(sys.stdin.buffer.read())
for folder in ("inputs", "scripts", "work", "outputs"):
    P(folder).mkdir()
files = {name:base64.b64decode(raw) for name,raw in spec["files"].items()}
for name, data in files.items():
    P(name).write_bytes(data)

def read(name, failure):
    p = P(name)
    try:
        if any(x.is_symlink() for x in p.parents):
            sys.exit(12)
        st = p.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > 4194304:
            sys.exit(12)
        return p.read_bytes()
    except OSError:
        sys.exit(failure)

def run(script, failure):
    try:
        result = subprocess.run([sys.executable, "-IB", script], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
    except subprocess.TimeoutExpired:
        sys.exit(11)
    if result.returncode:
        sys.exit(failure)
    for name,data in files.items():
        if read(name, 12) != data:
            sys.exit(12)

run("scripts/report.py", 13)
summary = read("outputs/channel-summary.csv", 14)
if spec["probe"]:
    rows = list(csv.DictReader(io.StringIO(summary.decode("utf-8-sig"))))
    channels = [r.get("channel","").strip() for r in rows]
    print(json.dumps({"channels":channels}))
else:
    svg = read("outputs/channels.svg", 15)
    if P("outputs/status.html").exists():
        sys.exit(16)
    run("scripts/build_status.py", 17)
    if read("outputs/channel-summary.csv", 14) != summary or read("outputs/channels.svg", 15) != svg:
        sys.exit(18)
    results = {name:hashlib.sha256(read(name, 19)).hexdigest() for name in spec["results"]}
    print(json.dumps(results))
"""

SCRIPTS = ("scripts/report.py", "scripts/build_status.py")
SOURCES = (*SCRIPTS, "inputs/campaigns.csv", "inputs/period-test.csv", "inputs/tasks.csv")
METHOD = "outputs/method.md"
RESULTS = ("outputs/channel-summary.csv", "outputs/channels.svg", "outputs/status.html")


def compute(files, probe=False):
    selected = {name: files[name] for name in SOURCES if name in files}
    if probe:
        selected["inputs/campaigns.csv"] = EXP["period_probe"].encode()
    payload = json.dumps({
        "files": {name: base64.b64encode(raw).decode() for name, raw in selected.items()},
        "probe": probe, "results": RESULTS,
    }).encode()
    errors = {
        11: "Запуск занял больше 15 секунд.",
        12: "Не меняйте входные файлы или код. Результат должен быть обычным файлом до 4 МиБ.",
        13: "Проверьте запуск report.py из корня папки без готовой сводки.",
        14: "Скрипт report.py должен создать outputs/channel-summary.csv.",
        15: "Скрипт report.py должен создать outputs/channels.svg.",
        16: "Оставьте сборку status.html для build_status.py.",
        17: "Проверьте запуск build_status.py после report.py в пустой копии.",
        18: "При сборке страницы изменилась таблица или сам график.",
        19: "Скрипт build_status.py должен создать outputs/status.html.",
    }
    raw = run_copy(state["mode"], _JOB, payload, errors, "трёх файлов отчёта")
    try:
        return json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise ReplayError("Проверьте формат результатов.") from exc


def repeat(files, *, committed=False):
    results = compute(files)
    differences = []
    for name in RESULTS:
        expected = files[name] if committed else checked_bytes(PROJECT, name)
        if not expected or results.get(name) != hashlib.sha256(expected).hexdigest():
            differences.append(name)
    return differences


@check.before
def _():
    if not (PROJECT / ".git").exists() and not (PROJECT / "inputs").is_dir():
        raise Stop("Не найден Git-репозиторий в текущей папке.",
                   "Запускайте проверку из корня launch-kit.")
    try:
        state["mode"] = mode()
    except ReplayError as exc:
        raise Stop(str(exc)) from exc


@check.criterion("inputs")
def _():
    bad = []
    for name, text in EXP["inputs"].items():
        try:
            actual = checked_bytes(PROJECT, "inputs/" + name).decode("utf-8-sig")
        except (ReplayError, UnicodeError):
            actual = ""
        if norm_text(actual) != norm_text(text):
            bad.append("inputs/" + name)
    return Result(not bad,
                  pass_="campaigns.csv, tasks.csv и period-test.csv совпадают с набором",
                  fail="Учебные данные отличаются от образца: " + ", ".join(bad),
                  hint="сравните файлы с start/08/inputs. Сохраните собственные правки отдельно.")


def summary_rows():
    path = PROJECT / "outputs" / "channel-summary.csv"
    if not path.is_file():
        raise Stop("", "Остальные пункты читают сводку, поэтому проверка остановлена.",
                   "Соберите сводку командой python3 scripts/report.py и запустите проверку снова.", code=1)
    if "rows" not in state:
        state["rows"] = read_summary(path)
    return state["rows"]


@check.criterion("summary")
def _():
    ok = (PROJECT / "outputs" / "channel-summary.csv").is_file()
    return Result(ok, pass_="Есть outputs/channel-summary.csv",
                  fail="Нет outputs/channel-summary.csv",
                  hint="сводку пишет скрипт: запустите python3 scripts/report.py.")


def by_channel():
    return {(r.get("channel") or "").strip(): r for r in summary_rows()}


@check.criterion("channels")
def _():
    got = sorted((r.get("channel") or "").strip() for r in summary_rows())
    return Result(got == sorted(EXP["channels"]),
                  pass_="В сводке семь каналов",
                  fail="В сводке не те каналы",
                  hint=["каналы в сводке: " + (", ".join(c or "(пусто)" for c in got) or "нет") + ".",
                        "Строки не теряют и не объединяют: по строке на каждый channel из inputs/campaigns.csv за период."])


@check.criterion("totals")
def _():
    rows = summary_rows()
    spend = sum(num(r.get("spend")) or 0 for r in rows)
    revenue = sum(num(r.get("revenue")) or 0 for r in rows)
    ok = abs(spend - EXP["spend"]) < 0.01 and abs(revenue - EXP["revenue"]) < 0.01
    return Result(ok,
                  pass_="Суммы spend и revenue по каналам равны контрольным числам",
                  fail="Суммы spend и revenue по каналам не сходятся с контрольными числами",
                  hint="сверьте итоги с исходными строками. Проверьте даты и пустые расходы.")


@check.criterion("cpl")
def _():
    rows = by_channel()
    bad = [ch for ch, cpl in EXP["cpl"].items()
           if num((rows.get(ch) or {}).get("cpl")) is None
           or abs(num(rows[ch].get("cpl")) - cpl) > 0.01]
    return Result(not bad,
                  pass_="CPL каналов с расходом совпадает с контрольными значениями",
                  fail="CPL не сходится: " + ", ".join(bad),
                  hint="CPL = spend / leads за период, с округлением до двух знаков; колонка называется cpl.")


@check.criterion("no-spend")
def _():
    rows = by_channel()
    zeros = [ch for ch in EXP["no_spend"] if any(
        ((rows.get(ch) or {}).get(field) or "").strip() for field in ("spend", "cpl")
    )]
    return Result(not zeros,
                  pass_="Для каналов без данных о расходе поля spend и cpl оставлены пустыми",
                  fail="Для неизвестных расходов заполнено поле spend или cpl: " + ", ".join(zeros),
                  hint="Оставьте spend и cpl пустыми. Объясните причину в note.")


@check.criterion("svg")
def _():
    svg = PROJECT / "outputs" / "channels.svg"
    text = svg.read_text(encoding="utf-8", errors="replace") if svg.is_file() else ""
    missing = [ch for ch in list(EXP["cpl"]) + EXP["no_spend"] if ch not in text]
    ok = svg.is_file() and "<svg" in text and not missing
    if not svg.is_file():
        hint = "график должен создать scripts/report.py. Проверьте его запуск."
    else:
        hint = "в графике не найдены подписи: " + ", ".join(missing) + \
               ". Столбцы подписывают каналом и CPL, каналы без CPL перечисляют под графиком."
    return Result(ok,
                  pass_="В outputs/channels.svg найдены названия всех семи каналов",
                  fail="outputs/channels.svg не показывает все каналы",
                  hint=hint)


@check.criterion("period")
def _():
    try:
        files = {name: checked_bytes(PROJECT, name) for name in SOURCES if name != SCRIPTS[1]}
        channels = compute(files, probe=True)["channels"]
    except ReplayError as exc:
        return Result(False, fail="Не удалось проверить границы периода", hint=str(exc))
    ok = sorted(channels) == sorted(EXP["period_inside"])
    return Result(ok, pass_="Фильтр включает 1 и 3 мая, исключает 30 апреля и 4 мая",
                  fail="Фильтр периода ошибается на границе",
                  hint="Проверьте обе даты и строки со временем. Сравните с inputs/period-test.csv.")


class StatusPage(HTMLParser):
    """Текст страницы без служебных разделов. Видимость и расположение проверяют в браузере."""
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.text = []
        self.chart = False

    hidden = ("script", "style", "template", "head", "title")

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.skip += 1
        if self.skip:
            return
        if tag == "svg":
            self.chart = True
        if tag == "img" and (dict(attrs).get("src") or "").strip() in ("channels.svg", "./channels.svg"):
            self.chart = True

    def handle_endtag(self, tag):
        if tag in self.hidden and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data)


@check.criterion("status-page")
def _():
    page = StatusPage()
    try:
        page.feed(checked_bytes(PROJECT, "outputs/status.html").decode("utf-8-sig"))
        page.close()
    except (ReplayError, UnicodeError, ValueError):
        return Result(False, fail="Не удалось прочитать outputs/status.html",
                      hint="Соберите страницу в UTF-8. Проверьте путь и размер файла.")
    text = " ".join(" ".join(page.text).casefold().split())
    tasks = csv.DictReader(io.StringIO(EXP["inputs"]["tasks.csv"]))
    missing = [row["task"] for row in tasks if row["task"].casefold() not in text]
    if missing:
        return Result(False, fail="Не найдены названия задач: " + ", ".join(missing),
                      hint="Сравните страницу с inputs/tasks.csv. Перенесите все названия без сокращений.")
    ok = "рекламные каналы" in text and "запуск под риском" in text and page.chart
    return Result(ok, pass_="Найдены названия шести задач, вывод, подпись раздела и ссылка на рисунок или SVG",
                  fail="Проверьте вывод, название раздела и рисунок на странице статуса",
                  hint="Нужны «Запуск под риском», «Рекламные каналы» и рисунок channels.svg в той же папке или встроенный SVG.")


@check.criterion("repeat")
def _():
    try:
        diff = repeat({name: checked_bytes(PROJECT, name) for name in SOURCES})
        if diff:
            raise ReplayError("После повторной сборки отличаются файлы: " + ", ".join(diff) + ".")
    except ReplayError as exc:
        return Result(False, fail="Повтор из рабочей папки не удался", hint=str(exc))
    return Result(True, pass_="Оба скрипта заново создали таблицу, график и страницу без расхождений")


def check_method(source):
    text = source.decode("utf-8-sig", errors="replace")
    names = re.findall(r"(?m)^[ \t]*\x60?python3[ \t]+(scripts/[\w./-]+\.py)\x60?[ \t\r]*$", text)
    if names != list(SCRIPTS):
        raise ReplayError("Укажите в outputs/method.md две команды по одной на строку. "
                          "Сначала python3 scripts/report.py, затем python3 scripts/build_status.py.")
    if not re.search(r"(?<!\d)34700(?!\d)", re.sub(r"[ \t  ]", "", text)):
        raise ReplayError("Запишите сумму известных расходов за период в outputs/method.md.")


@check.criterion("clean-copy")
def _():
    try:
        files = clean_sources()
        check_method(files[METHOD])
        diff = repeat(files, committed=True)
        if diff:
            raise ReplayError("При сборке из коммита отличаются файлы: " + ", ".join(diff) + ".")
    except ReplayError as exc:
        return Result(False, fail="Не удалось повторить отчёт из последнего коммита", hint=str(exc))
    return Result(True, pass_="Две команды из инструкции проверены. Из файлов коммита заново получены те же три результата.")


if __name__ == "__main__":
    check.run()
