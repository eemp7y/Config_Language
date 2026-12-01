"""Консольная точка входа для транслятора."""

import argparse
from pathlib import Path
import sys

from .translator import TranslationError, translate


def main(argv=None):
    """Прочитать файл UTF-8 и записать результат в стандартный вывод."""
    parser = argparse.ArgumentParser(
        description="Преобразовать учебную конфигурацию в YAML."
    )
    parser.add_argument(
        "-i", "--input", type=Path, required=True, metavar="ФАЙЛ",
        help="путь к входной конфигурации в UTF-8",
    )
    args = parser.parse_args(argv)
    try:
        source = args.input.read_text(encoding="utf-8-sig")
        result = translate(source)
    except (OSError, UnicodeError, TranslationError) as error:
        print(f"{args.input}: {error}", file=sys.stderr)
        return 1
    except RecursionError:
        print(f"{args.input}: слишком глубокая вложенность", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"{args.input}: неверное числовое значение: {error}",
              file=sys.stderr)
        return 1
    sys.stdout.write(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
