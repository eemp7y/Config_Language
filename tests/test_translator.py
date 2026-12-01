"""Проверки синтаксиса, вычислений, примеров и CLI."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

from src.translator import TranslationError, translate


ROOT = Path(__file__).resolve().parents[1]


def result(source):
    """Получить объект из YAML, созданного транслятором."""
    return yaml.safe_load(translate(source))


def cli(*args):
    """Запустить CLI как отдельный процесс."""
    return subprocess.run(
        [sys.executable, "-m", "src.main", *args],
        cwd=ROOT, capture_output=True, encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        check=False,
    )


class LanguageTests(unittest.TestCase):
    def test_octal_literals(self):
        self.assertEqual(result("@{ a = 0o10; b = 0O037; }"), {
            "a": 8, "b": 31,
        })

    def test_root_number(self):
        self.assertEqual(result("0o77"), 63)

    def test_empty_and_nested_mappings(self):
        self.assertEqual(result("@{ _A = @{ child = @{}; }; }"), {
            "_A": {"child": {}},
        })

    def test_comments(self):
        source = "\\ комментарий\n@{ key = 0o1; \\ }\n} \\ конец"
        self.assertEqual(result(source), {"key": 1})

    def test_constants_and_dictionary_lookup(self):
        source = """
            var a = 0o2
            var b = |a + 1|
            var defaults = @{ value = |b|; }
            @{ first = |defaults|; second = |defaults|; }
        """
        self.assertEqual(result(source), {
            "first": {"value": 3}, "second": {"value": 3},
        })
        self.assertNotIn("&id", translate(source))

    def test_operators_and_precedence(self):
        cases = {
            "2 + 3 * 4": 14, "(2 + 3) * 4": 20,
            "12 - 5 - 2": 5, "12 / 3 / 2": 2.0,
            "3 / 2": 1.5, "-2 * +3": -6, "0O10 + 1": 9,
        }
        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                self.assertEqual(result(f"|{expression}|"), expected)

    def test_functions_and_nested_expressions(self):
        self.assertEqual(result("|min(abs(2 - 7), 3 * 2, abs(-8))|"), 5)

    def test_yaml_ambiguous_names_stay_strings(self):
        self.assertEqual(result("@{ true = 0o1; on = 0o2; }"), {
            "true": 1, "on": 2,
        })

    def test_syntax_errors(self):
        invalid = (
            "", "0o8", "@{ a = 0O18; }", "@{ a = 12; }", "@{ a1 = 0o1; }",
            "@{ a = 0o1 }", "@{ a = @{ b = 0o1; };", "@{} extra",
            "@{ a = |1 + |; }", "|max(1, 2)|", "|abs(1, 2)|",
            "|min()|", "var a = 0o1", "@{ x = a; }",
        )
        for source in invalid:
            with self.subTest(source=source):
                with self.assertRaisesRegex(TranslationError, "синтаксическая"):
                    translate(source)

    def test_semantic_errors(self):
        cases = {
            "|missing + 1|": "неизвестная константа",
            "var a = 0o1\nvar a = 0o2\n|a|": "повтор объявления",
            "@{ x = 0o1; x = 0o2; }": "повтор ключа",
            "|1 / (2 - 2)|": "деление на ноль",
            "var d = @{}\n|abs(d)|": "числового операнда",
            "var a = |b|\nvar b = 0o1\n|a|": "неизвестная константа",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                with self.assertRaisesRegex(TranslationError, expected):
                    translate(source)


class CLITests(unittest.TestCase):
    def test_http_service_example(self):
        run = cli("-i", "examples/http_service.conf")
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        self.assertEqual(yaml.safe_load(run.stdout), {
            "server": {"port": 8144, "workers": 8},
            "limits": {"timeout": 30, "retry_delay": 1.5},
        })

    def test_greenhouse_example(self):
        run = cli("--input", "examples/greenhouse.conf")
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        self.assertEqual(yaml.safe_load(run.stdout), {
            "interval": 60,
            "zones": {
                "north": {"sensors": 4, "moisture_min": 20},
                "south": {"sensors": 6, "moisture_min": 22},
            },
        })

    def test_bad_input_reports_line_and_column_on_stderr(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "плохой ввод.conf"
            path.write_text("\\ комментарий\n@{ a = |1 / 0|; }", "utf-8")
            run = cli("--input", str(path))
        self.assertEqual((run.returncode, run.stdout), (1, ""))
        self.assertIn("строка 2, столбец", run.stderr)
        self.assertIn("деление на ноль", run.stderr)

    def test_missing_file(self):
        run = cli("-i", "examples/absent.conf")
        self.assertEqual((run.returncode, run.stdout), (1, ""))
        self.assertIn("absent.conf", run.stderr)

    def test_missing_required_option(self):
        run = cli()
        self.assertEqual((run.returncode, run.stdout), (2, ""))
        self.assertIn("--input", run.stderr)
