"""Проверка констант, вычисление выражений и сериализация в YAML."""

from copy import deepcopy
from math import isfinite
from operator import add, mul, sub, truediv

import pyparsing as pp
import yaml

from .grammar import DOCUMENT, Node


OPERATIONS = {"+": add, "-": sub, "*": mul, "/": truediv}


class TranslationError(ValueError):
    """Ошибка перевода со строкой и столбцом исходного текста."""

    def __init__(self, source, position, message):
        super().__init__(
            f"строка {pp.lineno(position, source)}, "
            f"столбец {pp.col(position, source)}: {message}"
        )


class Evaluator:
    """Вычисляет узлы дерева с учётом уже объявленных констант."""

    def __init__(self, source):
        self.source = source
        self.constants = {}

    def error(self, node, message):
        """Создать исключение в позиции узла."""
        return TranslationError(self.source, node.position, message)

    def evaluate(self, value):
        """Вычислить число, словарь или выражение."""
        if not isinstance(value, Node):
            return value
        kind = value.kind
        if kind == "mapping":
            return self.mapping(value)
        if kind == "reference":
            return self.reference(value)
        if kind == "call":
            return self.call(value)
        if kind == "unary":
            sign, operand = value.parts
            number = self.number(operand, value)
            return -number if sign == "-" else number
        return self.binary(value)

    def reference(self, node):
        """Получить объявленную константу."""
        (name,) = node.parts
        if name not in self.constants:
            raise self.error(node, f"неизвестная константа {name!r}")
        return deepcopy(self.constants[name])

    def mapping(self, node):
        """Вычислить поля словаря в исходном порядке."""
        result = {}
        for entry in node.parts:
            name, value = entry.parts
            if name in result:
                raise self.error(entry, f"повтор ключа {name!r}")
            result[name] = self.evaluate(value)
        return result

    def declare(self, node):
        """Вычислить и сохранить новое объявление."""
        name, value = node.parts
        if name in self.constants:
            raise self.error(node, f"повтор объявления константы {name!r}")
        self.constants[name] = self.evaluate(value)

    def number(self, operand, node):
        """Проверить, что операнд является числом."""
        value = self.evaluate(operand)
        if not isinstance(value, (int, float)):
            raise self.error(node, "операция требует числового операнда")
        return value

    def call(self, node):
        """Выполнить min или abs над числовыми аргументами."""
        name, *operands = node.parts
        values = [self.number(operand, node) for operand in operands]
        return min(values) if name == "min" else abs(values[0])

    def binary(self, node):
        """Выполнить цепочку бинарных операций слева направо."""
        first, *rest = node.parts
        result = self.number(first, node)
        for operator, operand in zip(rest[::2], rest[1::2]):
            right = self.number(operand, node)
            result = self.apply(operator, result, right, node)
        return result

    def apply(self, operator, left, right, node):
        """Выполнить числовую операцию с контролем ошибок."""
        try:
            result = OPERATIONS[operator](left, right)
        except ZeroDivisionError as error:
            raise self.error(node, "деление на ноль") from error
        except OverflowError as error:
            raise self.error(node, "переполнение при вычислении") from error
        if isinstance(result, float) and not isfinite(result):
            raise self.error(node, "переполнение при вычислении")
        return result


def translate(source):
    """Преобразовать исходный текст в YAML или сообщить об ошибке."""
    try:
        *declarations, value = DOCUMENT.parse_string(source, parse_all=True)
    except pp.ParseBaseException as error:
        found = source[error.loc:error.loc + 20].splitlines()
        fragment = repr(found[0]) if found else "конец файла"
        message = f"синтаксическая ошибка около {fragment} ({error.msg})"
        raise TranslationError(source, error.loc, message) from error
    evaluator = Evaluator(source)
    for declaration in declarations:
        evaluator.declare(declaration)
    return yaml.safe_dump(
        evaluator.evaluate(value), allow_unicode=True, sort_keys=False
    )
