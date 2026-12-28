#!/usr/bin/env python3
"""Сверка страницы учебного проекта с таблицей на 15 мая 2026 года. Только чтение."""
import csv
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
import sys

TASKS = Path("inputs/tasks.csv")
PAGE = Path("outputs/status.html")
AS_OF = date(2026, 5, 15)
MONTHS = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
RISK = "Блокеры и просрочки"
DONE = "Готово"
WORK = "В работе"


def tidy(value):
    return " ".join(value.split())


class Status(HTMLParser):
    """Формат страницы из scripts/build_status.py. Скрипты и комментарии не учитываются."""
    def __init__(self):
        super().__init__()
        self.section = None
        self.headings = []
        self.rows = []
        self.verdict = []
        self.row = None
        self.tag = None
        self.buffer = []
        self.body = False

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self.body = True
        if not self.body:
            return
        if tag == "section":
            self.section = None
        if tag == "tr":
            self.row = []
        if tag in {"h1", "h2", "td"}:
            self.tag, self.buffer = tag, []

    def handle_data(self, data):
        if self.body and self.tag:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if tag == self.tag:
            value = tidy("".join(self.buffer))
            if tag == "h1":
                self.verdict.append(value)
            if tag == "h2":
                self.headings.append(value)
                self.section = value
            if tag == "td" and self.row is not None:
                self.row.append(value)
            self.tag = None
        if tag == "tr" and self.row:
            self.rows.append((self.section, *self.row))
            self.row = None
        if tag == "section":
            self.section = None
        if tag == "body":
            self.body = False


def expected(task):
    state = task["status"].strip()
    if state not in {"блокер", "не начато", "готово", "в работе"}:
        raise ValueError(f"неизвестный статус в строке «{task['task']}»")
    due = date.fromisoformat(task["due"].strip())
    label = f"{due.day} {MONTHS[due.month-1]}"
    marks = []
    if state == "готово":
        section = DONE
    elif state == "блокер":
        section = RISK
        marks.append("блокер: " + (tidy(task["note"]) or "причина не указана"))
    elif due < AS_OF:
        section = RISK
        marks.append("просрочено")
    else:
        section = WORK
    if not task["owner"].strip():
        marks.append("ответственный не назначен")
    return section, tidy(task["task"]), tidy(task["owner"]), label, "; ".join(marks)


def compare():
    with TASKS.open(encoding="utf-8-sig", newline="") as f:
        wanted = [expected(t) for t in csv.DictReader(f)]
    names = [row[1] for row in wanted]
    if not names or "" in names or len(set(names)) != len(names):
        raise ValueError("проверьте пустые или повторяющиеся названия в inputs/tasks.csv")
    page = Status()
    page.feed(PAGE.read_text(encoding="utf-8"))
    page.close()
    if any(page.headings.count(h) != 1 for h in (RISK, WORK, DONE)):
        raise ValueError("проверьте заголовки трёх разделов")
    for row in wanted:
        matches = [r for r in page.rows if r[1] == row[1]]
        if len(matches) != 1:
            raise ValueError(f"задача «{row[1]}» встречается в таблицах {len(matches)} раз")
        actual = matches[0]
        if row[0] != actual[0]:
            raise ValueError(f"«{row[1]}» находится в разделе «{actual[0]}». По CSV нужен раздел «{row[0]}»")
        if actual != row:
            raise ValueError(f"сверьте ответственного, срок и пометки у «{row[1]}»")
    if len(page.rows) != len(wanted):
        raise ValueError("на странице есть лишние строки задач")
    verdict = "Запуск под риском" if any(r[0] == RISK for r in wanted) else "Запуск по плану"
    if page.verdict != [verdict]:
        raise ValueError("вывод о запуске не соответствует задачам")
    return len(wanted)


if __name__ == "__main__":
    try:
        count = compare()
    except (OSError, ValueError, KeyError, AttributeError, csv.Error) as exc:
        print(f"FAIL: {exc}")
        sys.exit(1)
    print(f"OK: {count} задач. Разделы, ответственные, сроки, пометки и вывод сверены с CSV.")
