"""Грамматика входного языка на pyparsing."""

from dataclasses import dataclass

import pyparsing as pp


@dataclass(frozen=True)
class Node:
    """Узел дерева разбора и позиция его начала в исходном тексте."""

    kind: str
    parts: tuple
    position: int


def as_node(parser, kind):
    """Заменить результат разбора конструкции одним узлом дерева."""
    return parser.set_parse_action(
        lambda source, position, tokens: Node(kind, tuple(tokens), position)
    )


def expression_parser(octal, name):
    """Описать операнды, вызовы функций и приоритет операций."""
    expression = pp.Forward()
    decimal = pp.Regex(r"[0-9]+").set_parse_action(lambda t: int(t[0]))
    args = pp.Suppress("(") + pp.DelimitedList(expression) + pp.Suppress(")")
    minimum = as_node(pp.Keyword("min") + args, "call")
    absolute = as_node(
        pp.Keyword("abs") + pp.Suppress("(") + expression + pp.Suppress(")"),
        "call",
    )
    reference = as_node(name.copy(), "reference")
    atom = minimum | absolute | octal | decimal | reference
    signs = pp.one_of("+ -")
    products = pp.one_of("* /")
    operators = [
        (signs, 1, pp.OpAssoc.RIGHT, operator_node("unary")),
        (products, 2, pp.OpAssoc.LEFT, operator_node("binary")),
        (signs, 2, pp.OpAssoc.LEFT, operator_node("binary")),
    ]
    expression <<= pp.infix_notation(atom, operators)
    return expression


def operator_node(kind):
    """Сохранить цепочку операндов и операторов одного приоритета."""
    return lambda source, position, tokens: Node(
        kind, tuple(tokens[0]), position
    )


def make_parser():
    """Описать документ, словари и объявления констант."""
    name = pp.Regex(r"[_a-zA-Z]+")
    octal = pp.Regex(r"0[oO][0-7]+").set_parse_action(
        lambda t: int(t[0], 8)
    )
    value = pp.Forward()
    expression = expression_parser(octal, name)
    evaluated = pp.Suppress("|") + expression + pp.Suppress("|")
    equals = pp.Suppress("=")
    entry = as_node(name + equals + value + pp.Suppress(";"), "entry")
    mapping = pp.Suppress("@{") + pp.ZeroOrMore(entry) + pp.Suppress("}")
    value <<= as_node(mapping, "mapping") | octal | evaluated
    declaration = as_node(
        pp.Keyword("var").suppress() + name + equals + value,
        "declaration",
    )
    document = pp.ZeroOrMore(declaration) + value
    document.ignore(pp.Regex(r"\\[^\r\n]*"))
    return document.parse_with_tabs()


DOCUMENT = make_parser()
