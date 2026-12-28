"""Проверка формата передачи решений без эталонов, сессий Claude и Git."""
import csv
import importlib.util
import pathlib
import sys
import unittest
from unittest.mock import patch


ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_team", ROOT / "team-pack/checks/check_team.py")
team = importlib.util.module_from_spec(spec)
with patch.object(sys, "path", sys.path.copy()):
    spec.loader.exec_module(team)

SOURCE = "Команда обещает тест, готовый через три дня."
VALID = """case,verdict,quote
memo-1.md,Принять,
memo-2,ВЕРНУТЬ,"тест, готовый через три дня"
memo-3,принять,
memo-4,принять,
memo-5,принять,
"""


class Verdicts(unittest.TestCase):
    def validate(self, text):
        decisions, fragments = team.parse_verdicts(text)
        with patch.object(team, "read", return_value=SOURCE) as read:
            team.check_quotes(decisions, fragments)
        read.assert_called_once_with("inputs/memos/memo-2.md")

    def test_exact_quote(self):
        self.validate("\ufeff" + VALID.replace("\n", "\r\n"))

    def test_wrong_cases(self):
        for bad in (VALID + "memo-1,принять,\n", VALID.replace("memo-5,принять,", ""),
                    VALID.replace("memo-1.md", "memo-10"), VALID.replace("memo-4", "4")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.validate(bad)

    def test_wrong_format(self):
        for bad in (VALID.replace(",quote", ""), VALID.replace('"', ""),
                    VALID.replace("memo-4,принять,", "memo-4,принять"), VALID.replace("case,", "id,")):
            with self.subTest(bad=bad), self.assertRaises((csv.Error, ValueError)):
                self.validate(bad)

    def test_wrong_quote(self):
        for bad in (VALID.replace("три дня", "два дня"), VALID.replace("Принять,", "Принять,тест"),
                    VALID.replace('"тест, готовый через три дня"', "")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.validate(bad)

    def test_meaning_is_checked_by_the_reader(self):
        # Подлинная цитата может не объяснять, почему памятку вернули.
        self.validate(VALID.replace('"тест, готовый через три дня"', "Команда"))


if __name__ == "__main__":
    unittest.main()
