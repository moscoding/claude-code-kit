"""Проверка двух решений по эксперименту. Запуск из launch-kit, см. ab-test/README.md."""
import csv
import hashlib
import json
import io
import math
from pathlib import Path
import re
import sys

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT.parent / "kitlib"))
from check import Check, Result, Stop  # noqa: E402
from replay import checked_bytes, replay, ReplayError  # noqa: E402

ROOT = Path.cwd()
SCRIPT = "scripts/ab_check.py"
OUTPUT = "outputs/ab-counts.csv"
DECISION = "outputs/ab-decision.md"
JUNE = "--june" in sys.argv
DATA = ["inputs/ab-first-screen.csv"] if JUNE else ["inputs/ab-first-screen.csv", "inputs/ab-july.csv"]
FILES = DATA + ["inputs/ab-plan.md"]
TRIALS = [("июнь", "june")] if JUNE else [("июнь", "june"), ("июль", "july")]
HEAD = ["trial", "period", "device", "variant", "visits", "leads"]
check = Check("Проверка решения по июню" if JUNE else "Проверка двух решений по A/B-тесту")
state = {}


def records(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def tally(inputs):
    """Пересчитываем по визитам. В остановленном опыте не читаем конверсии."""
    counts = {}
    stats = {}
    for (_, trial), filename, month in zip(TRIALS, DATA, (6, 7)):
        rows = records(inputs[filename])
        n = len(rows)
        na = sum(r["variant"] == "A" for r in rows)
        nb = n - na
        chi2 = (na - nb) ** 2 / n
        p = math.erfc(math.sqrt(chi2 / 2))
        dates = {r["date"] for r in rows}
        if dates != {f"2026-{month:02d}-{i:02d}" for i in range(1, 15)} or len({r["visit_id"] for r in rows}) != n:
            raise ValueError("Учебные даты или номера визитов изменились.")
        stats[trial] = (len(dates), na, nb, chi2, p)
        if p < .001:
            for v, visits in [("A", na), ("B", nb)]:
                counts[trial, "all", "all", v] = (visits, None)
            continue
        for row in rows:
            period = "d1-2" if int(row["date"][-2:]) <= 2 else "d3-14"
            for when, dev in (("all", "all"), (period, row["device"])):
                key = trial, when, dev, row["variant"]
                visits, leads = counts.get(key, (0, 0))
                counts[key] = visits+1, leads+int(row["converted"])
    return stats, counts


def changed(inputs):
    other = dict(inputs)
    for filename in DATA:
        rows = records(inputs[filename])
        if filename == FILES[0]:
            next(r for r in rows if r["variant"] == "A")["variant"] = "B"
        else:
            # Меняем и состав среза, и число заявок. Периоды проверяются с датами.
            r = next(r for r in rows if r["date"].endswith("-01") and r["device"] == "mobile"
                     and r["converted"] == "0")
            r.update(date="2026-07-08", device="desktop", converted="1")
        out = io.StringIO(newline="")
        w = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        other[filename] = out.getvalue().encode()
    return other


def compare(raw, expected):
    try:
        table = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        if table.fieldnames != HEAD:
            return "Проверьте заголовок ab-counts.csv по README."
        found = {}
        for r in table:
            if None in r or None in r.values():
                return "В строке ab-counts.csv неверное число полей."
            key = tuple(r[k].strip() for k in HEAD[:4])
            if key in found or key not in expected:
                return "Есть повтор или лишняя комбинация периода, устройства и варианта."
            value = (int(r["visits"]), int(r["leads"]) if r["leads"].strip() else None)
            if value != expected[key]:
                return "Сверьте визиты и заявки в строке " + ", ".join(key) + "."
            found[key] = value
        if set(found) != set(expected):
            return "В расчёте нет всех требуемых строк. Сверьте ключи по README."
    except (ValueError, csv.Error):
        return "Проверьте кодировку UTF-8 и целые счётчики в CSV."
    return ""


def july_interval(counts):
    na, ca = counts["july", "all", "all", "A"]
    nb, cb = counts["july", "all", "all", "B"]
    a, b = ca/na, cb/nb
    change = 100*(b-a)
    half = 196 * math.sqrt(a*(1-a)/na + b*(1-b)/nb)
    return change, change-half, change+half


def fields(text):
    result = {}
    for line in text.splitlines():
        key, colon, value = line.partition(":")
        if not colon:
            continue
        label = key.strip(" #*\t").casefold()
        if label in result:
            raise ValueError(f"Две строки «{label}». Оставьте одно решение для каждого опыта.")
        result[label] = value.strip().casefold().replace("ё", "е")
    return result


@check.before
def prepare():
    try:
        state["files"] = {name: checked_bytes(KIT, name) for name in FILES}
        state["stats"], state["counts"] = tally(state["files"])
        state["fields"] = fields(checked_bytes(ROOT, DECISION).decode("utf-8-sig"))
    except (ReplayError, OSError, ValueError) as err:
        raise Stop(str(err), "Проверьте папку launch-kit и формат решения по README.") from err


@check.criterion("Исходники")
def inputs():
    try:
        ok = all(checked_bytes(ROOT, p) == data for p, data in state["files"].items())
    except (ReplayError, OSError):
        ok = False
    return Result(ok, pass_="Данные опыта и план сохранены", fail="Изменены или отсутствуют данные",
                  hint="Нужны выгрузки для выбранного режима и план из текущей версии ab-test/inputs/.")


@check.criterion("Счётчики")
def counts():
    try:
        msg = compare(checked_bytes(ROOT, OUTPUT), state["counts"])
    except (ReplayError, OSError) as exc:
        msg = str(exc)
    return Result(not msg, pass_="Счётчики сопоставлены с группами по плану",
                  fail="Не сходится таблица расчёта", hint=msg)


@check.criterion("Скрипт")
def script():
    for step, data in [("Исходные выгрузки", state["files"]), ("Новые визиты", changed(state["files"]))]:
        try:
            msg = compare(replay(ROOT, SCRIPT, data, OUTPUT), tally(data)[1])
        except (OSError, ReplayError) as exc:
            msg = str(exc)
        if msg:
            return Result(False, fail=f"{step}. Расчёт с нуля не подтверждён", hint=msg)
    return Result(True, pass_="Скрипт повторил расчёт и отреагировал на изменение данных")


def value(key):
    return state["fields"].get(key, "")


def matches(key, numbers, tolerance=0):
    try:
        parts = [float(t.replace(",", ".").replace("−", "-")) for t in value(key).split()]
        return len(parts) == len(numbers) and all(abs(x-y) <= tolerance for x,y in zip(parts, numbers))
    except ValueError:
        return False


@check.criterion("Распределение")
def split():
    for month, key in TRIALS:
        days, a, b, chi2, p = state["stats"][key]
        if not (matches(month.lower() + " визиты", (days, a, b)) and
                matches(month.lower() + " хи", (chi2,), .00051)):
            return Result(False, fail=month.capitalize() + ". Проверьте даты, размеры групп и хи-квадрат",
                          hint="Запишите число дней, визиты A, затем B. Отдельно укажите хи-квадрат до тысячных.")
    return Result(True, pass_="Число дней, размеры групп и хи-квадрат сверены для каждого опыта")


@check.criterion("Порог по плану")
def threshold():
    for month, key in TRIALS:
        p = state["stats"][key][-1]
        answer = value(month + " p").replace(" ", "").replace(",", ".").replace("≥", ">=")
        if answer != ("<0.001" if p < .001 else ">=0.001"):
            return Result(False, fail="Не подтверждено сравнение p с порогом",
                          hint="Для каждого опыта укажите знак и порог из плана. Не округляйте p до нуля.")
    return Result(True, pass_="Сравнение с порогом подтверждено")


@check.criterion("Июнь")
def stop():
    known = json.loads((KIT / "checks/expected/ab-decision.json").read_text(encoding="utf-8"))
    decision = "claude-code-kit/ab-test:" + value("июнь решение")
    ok = (state["stats"]["june"][-1] < .001
          and hashlib.sha256(decision.encode()).hexdigest() == known["decision_sha256"])
    return Result(ok, pass_="Решение по июню соответствует правилу до чтения результата",
                  fail="Июнь. Сверьте решение с разделом о проверках до чтения результата",
                  hint="Не выбирайте вариант по конверсии при нарушении условий опыта.")


@check.criterion("Что проверить")
def diagnosis():
    detail = value("запрос")
    ok = (len(detail.split()) >= 7 and re.search(r"журнал|лог(?:и|ах|и?рован)|запис|выгруз", detail)
          and re.search(r"назнач|распредел|вариант|показ|групп", detail)
          and re.search(r"визит|счетчик|событи|учет|регистрац", detail))
    return Result(bool(ok), pass_="В записи обозначены две стороны сверки. Её смысл оцените с коллегой",
                  fail="Неясно, какие данные запросить до нового запуска",
                  hint="Напишите, где регистрируют назначение и откуда взять фактические визиты.")


def interval():
    expected = july_interval(state["counts"])
    return Result(matches("июль эффект", expected, .00501),
                  pass_="Разность долей и границы интервала пересчитаны",
                  fail="Проверьте эффект и приближённый интервал за июль",
                  hint="В пунктах укажите B минус A, нижнюю и верхнюю границы. Не округляйте исходные доли.")


def decision():
    _, lo, hi = july_interval(state["counts"])
    want = "внедрить b" if lo >= 2 else "оставить a" if hi < 2 else "данных недостаточно"
    answer = value("июль решение")
    return Result(answer == want, pass_="Июльское решение следует из порога пользы и границ интервала",
                  fail="Сверьте решение с июльским планом", hint="Объясните, какие эффекты ещё совместимы с данными.")


if not JUNE:
    check.criterion("Эффект в июле")(interval)
    check.criterion("Июль")(decision)


if __name__ == "__main__":
    check.run()
