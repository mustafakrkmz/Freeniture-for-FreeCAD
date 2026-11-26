"""One expression text, two consumers: FreeCAD's native expression engine and Python.

The cabinet generator writes every size/position once, in the FreeCAD expression
subset below. FreeCAD evaluates it parametrically; Python evaluates the same text to
obtain the expected numbers. Numbers and expressions therefore cannot drift apart.

Allowed: numbers, ``<number> mm`` literals, parameter names, + - * / and parentheses.
Shared with FreeCAD Python 3.11; standard library only.
"""
import ast
from functools import lru_cache
import re

from mobilya.i18n import tr

_MM_LITERAL = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*mm\b")
_ALLOWED_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div)
_ALLOWED_UNARY = (ast.UAdd, ast.USub)


def evaluate(expression: str, values: dict[str, float]) -> float:
    """Evaluate an expression with mm treated as the unit length; rejects anything else."""
    if not isinstance(expression, str) or len(expression) > 2000:
        raise ValueError(tr("Invalid expression."))
    compiled = _compiled(expression)
    if compiled is not None and type(values) is dict and values.keys() >= compiled[1]:
        try:
            return float(eval(compiled[0], _NO_BUILTINS, values))     # noqa: S307 - checked: numbers, names, + - * /
        except ZeroDivisionError:
            pass                        # the walk below says it in words
    return float(_eval(_parse(expression), values))


_NO_BUILTINS = {"__builtins__": {}}


@lru_cache(maxsize=8192)
def _compiled(expression: str) -> tuple | None:
    """November 2026: the text compiled to Python bytecode once, when it holds only what ``_eval`` allows (numbers,
    names, + - * / and signs): the same operations in the same order, so the same number, many times faster (a
    cabinet evaluates hundreds of texts, a part page builds dozens of cabinets). None: walked by ``_eval``, which
    names what is wrong. With the names it needs (a name missing is ``_eval``'s message too)."""
    try:
        node = _parse(expression)
    except (SyntaxError, ValueError):
        return None
    found = set()
    for item in ast.walk(node):
        if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load):
            found.add(item.id)
        elif isinstance(item, ast.Constant):
            if not isinstance(item.value, (int, float)) or isinstance(item.value, bool):
                return None
        elif isinstance(item, ast.BinOp):
            if not isinstance(item.op, _ALLOWED_BINOPS):
                return None
        elif isinstance(item, ast.UnaryOp):
            if not isinstance(item.op, _ALLOWED_UNARY):
                return None
        elif not isinstance(item, (ast.operator, ast.unaryop, ast.expr_context)):
            return None
    return compile(ast.Expression(body=node), "<expression>", "eval"), frozenset(found)


@lru_cache(maxsize=8192)
def _parse(expression: str) -> ast.AST:
    """Parsed once per text: a project evaluates the same few hundred expressions thousands of times."""
    return ast.parse(_MM_LITERAL.sub(r"(\1)", expression), mode="eval").body


def _eval(node: ast.AST, values: dict[str, float]) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in values:
            raise ValueError(tr("Unknown parameter: {name}", name=node.id))
        return values[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, _ALLOWED_BINOPS):
        left, right = _eval(node.left, values), _eval(node.right, values)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if right == 0:
            raise ValueError(tr("Division by zero in an expression."))
        return left / right
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, _ALLOWED_UNARY):
        value = _eval(node.operand, values)
        return -value if isinstance(node.op, ast.USub) else value
    raise ValueError(tr("The expression contains something that is not allowed."))


def names(expression: str) -> set[str]:
    tree = ast.parse(_MM_LITERAL.sub(r"(\1)", expression), mode="eval")
    return {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
