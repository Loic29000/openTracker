"""Custom stat formulas: counters, numbers, + - * / and parentheses.

Parsing goes through the Python syntax tree with a strict allow-list:
no function call, attribute or other construct is accepted.
"""

from __future__ import annotations

import ast
import operator
from functools import lru_cache

from opentracker.i18n import _

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


class FormulaError(ValueError):
    pass


@lru_cache(maxsize=512)
def compile_formula(expr: str, known: frozenset[str]) -> ast.Expression:
    expr = (expr or "").strip()
    if not expr:
        raise FormulaError(_("empty formula"))
    if len(expr) > 300:
        raise FormulaError(_("formula too long"))
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        raise FormulaError(_("unreadable formula: {formula}", formula=expr))
    unknown = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.USub, ast.UAdd, ast.Load)):
            continue
        if isinstance(node, tuple(_OPS)):
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            continue
        if isinstance(node, ast.Name):
            if node.id not in known:
                unknown.append(node.id)
            continue
        raise FormulaError(_("element not allowed in the formula: {element}", element=type(node).__name__))
    if unknown:
        raise FormulaError(_("unknown counter(s): {counters}", counters=", ".join(sorted(set(unknown)))))
    return tree


def _eval(node: ast.AST, values: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body, values)
    if isinstance(node, ast.Constant):
        return float(node.value)
    if isinstance(node, ast.Name):
        return float(values.get(node.id, 0.0))
    if isinstance(node, ast.UnaryOp):
        v = _eval(node.operand, values)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp):
        left, right = _eval(node.left, values), _eval(node.right, values)
        if isinstance(node.op, ast.Div) and right == 0:
            return 0.0
        return _OPS[type(node.op)](left, right)
    raise FormulaError(_("invalid formula"))


def evaluate(expr: str, values: dict[str, float], known: frozenset[str]) -> float:
    return _eval(compile_formula(expr, known), values)
