# -*- coding: utf-8 -*-
"""
符号数学工具（SymPy）—— 供数学/校验等 Agent 独立复核推导

覆盖：化简、展开、求解、积分、求导、极限、级数、数值代入、恒等式验证。
表达式仅允许数学语法：数字、符号、算术和下列环境中的数学函数。
"""
import ast
import keyword
import operator
import re
import tokenize
from io import StringIO
from types import MappingProxyType

import sympy as sp
from sympy.parsing.sympy_parser import (
    auto_symbol, auto_number, factorial_notation,
    implicit_multiplication_application,
)

from tools.registry import tool

# 仅做词法转换；转换结果也必须经过下方 AST 解释器，绝不交给 eval。
_TRANSFORMS = (auto_symbol, auto_number, factorial_notation,
               implicit_multiplication_application)

# 常用符号与环境函数：表达式里直接写 x, y, z, t, f, sigma, Q 函数等
_ENV = {
    n: sp.Symbol(n) for n in
    ("x y z t u v w a b c d k n m p q r s f g h alpha beta gamma delta "
     "epsilon sigma mu omega theta phi psi rho tau x0 y0 Eb N0 B W SNR SINR").split()
}
_ENV.update({
    "exp": sp.exp, "log": sp.log, "ln": sp.log, "sqrt": sp.sqrt,
    "sin": sp.sin, "cos": sp.cos, "tan": sp.tan,
    "sinh": sp.sinh, "cosh": sp.cosh, "tanh": sp.tanh,
    "asin": sp.asin, "acos": sp.acos, "atan": sp.atan,
    "erf": sp.erf, "erfc": sp.erfc, "abs": sp.Abs, "Abs": sp.Abs,
    "factorial": sp.factorial, "gamma": sp.gamma,
    "pi": sp.pi, "E": sp.E, "oo": sp.oo, "zoo": sp.zoo, "I": sp.I,
    "Q": lambda e: sp.Rational(1, 2) * sp.erfc(sp.sqrt(e)),  # 标准 Q(x) 以能量自变量近似
    "binom": sp.binomial, "Qfunc": lambda x: sp.erfc(x) / 2,
})
_ENV = MappingProxyType(_ENV)
_BINARY_OPS = MappingProxyType({
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow,
    ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
})
_UNARY_OPS = MappingProxyType({ast.UAdd: operator.pos, ast.USub: operator.neg})
_DECIMAL = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _symbol_name(name):
    return name.isidentifier() and name[0].isalpha() and not keyword.iskeyword(name)


def _math_tokens(expr):
    """正向限定原始词法，尤其不能让未知调用被隐式乘法转换成普通乘积。"""
    tokens = []
    for token in tokenize.generate_tokens(StringIO(expr.strip()).readline):
        kind, text = token.type, token.string
        if kind == tokenize.NAME:
            if not _symbol_name(text):
                raise ValueError("数学表达式中只允许普通符号名")
        elif kind == tokenize.OP and text in {
            "+", "-", "*", "/", "**", "//", "%", "(", ")", ",", "!",
        }:
            pass
        elif kind == tokenize.ERRORTOKEN and text == "!":
            pass  # Python 3.12 之前的阶乘记号
        elif kind in {tokenize.NUMBER, tokenize.NEWLINE, tokenize.NL,
                      tokenize.ENDMARKER}:
            pass
        else:
            raise ValueError("数学表达式包含不允许的语法")
        tokens.append((kind, text))
    significant = [token for token in tokens if token[0] not in {
        tokenize.NEWLINE, tokenize.NL, tokenize.ENDMARKER,
    }]
    for index, (kind, text) in enumerate(significant):
        if kind != tokenize.NAME:
            continue
        left, right = index - 1, index + 1
        # 同样拒绝 (unknown)(x)，但保留 sin(x)(x+1) 等函数值的隐式乘法。
        while (left >= 0 and right < len(significant)
               and significant[left] == (tokenize.OP, "(")
               and significant[right] == (tokenize.OP, ")")):
            if left > 0 and significant[left - 1][0] == tokenize.NAME:
                break
            left, right = left - 1, right + 1
        if right < len(significant) and significant[right] == (tokenize.OP, "("):
            if text not in _ENV or not callable(_ENV[text]):
                raise ValueError(f"不允许调用函数「{text}」，仅支持预设数学函数")
    return tokens


def _interpret_math(node):
    """只构造 SymPy 数学对象；没有通用名称解析、属性查找或 Python 执行。"""
    if isinstance(node, ast.Expression):
        return _interpret_math(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return sp.Integer(node.value) if type(node.value) is int else sp.Float(node.value)
    if isinstance(node, ast.Name):
        value = _ENV.get(node.id)
        if isinstance(value, sp.Expr):
            return value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
        return _BINARY_OPS[type(node.op)](
            _interpret_math(node.left), _interpret_math(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_interpret_math(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
        name = node.func.id
        # 转换器生成的构造器仅接收经类型和格式校验的字面量，不能解析任意字符串。
        if len(node.args) == 1 and isinstance(node.args[0], ast.Constant):
            literal = node.args[0].value
            if name == "Integer" and type(literal) is int:
                return sp.Integer(literal)
            if type(literal) is str:
                if name == "Symbol" and _symbol_name(literal):
                    return sp.Symbol(literal)
                number = literal.replace("_", "")
                if name == "Float" and _DECIMAL.fullmatch(number):
                    return sp.Float(number)
                if name == "Number" and re.fullmatch(r"[0-9]+", number):
                    return sp.Integer(number)
        function = _ENV.get(name)
        if callable(function):
            return function(*(_interpret_math(arg) for arg in node.args))
    raise ValueError("数学表达式包含不允许的节点或函数调用")


def _parse(expr: str):
    if not isinstance(expr, str):
        raise ValueError("数学表达式必须是字符串")
    try:
        tokens = _math_tokens(expr)
        # SymPy 转换器可能修改字典；每次解析均使用独立副本，不共享解析状态。
        local_dict = dict(_ENV)
        global_dict = {"Symbol": sp.Symbol, "Integer": sp.Integer,
                       "Float": sp.Float, "Number": sp.Number}
        for transform in _TRANSFORMS:
            tokens = transform(tokens, local_dict, global_dict)
        tree = ast.parse(tokenize.untokenize(tokens), mode="eval")
        return _interpret_math(tree)
    except (SyntaxError, tokenize.TokenError, TypeError, IndexError) as exc:
        raise ValueError("无效或不支持的数学表达式") from exc


def _symbols(var: str):
    """把 "x" 或 "x,t" 解析成符号元组。"""
    return tuple(sp.Symbol(v.strip()) for v in str(var).split(",") if v.strip())


@tool(
    "sympy_compute",
    "符号数学计算：化简/展开/求解方程/定积分/不定积分/求导/极限/泰勒级数/数值代入",
    {"op": "操作，取 simplify|expand|solve|integrate|definite_integrate|diff|limit|series|evalf",
     "expression": "表达式，如 exp(-x**2) 或 x**2-5*x+6（方程求解时写 x**2-5*x+6=0）",
     "var": "变量名，如 x；多变量求导用逗号分隔顺序如 x,t",
     "extra": "补充参数：definite_integrate 写 '下限,上限'（如 0,oo）；limit 写 '点,方向'（如 0,+）；series 写 '展开点,阶数'（如 0,5）；其余留空"},
)
def sympy_compute(op: str, expression: str, var: str = "x", extra: str = ""):
    op = str(op).strip().lower()
    # 含等号的方程（solve 场景）先拆成 左-右 再解析，避免 parse 报错
    if "=" in str(expression) and op in ("solve", "evalf"):
        lhs, rhs = str(expression).split("=", 1)
        expr = _parse(lhs) - _parse(rhs)
    else:
        expr = _parse(expression)
    syms = _symbols(var) if var else ()
    x = syms[0] if syms else sp.Symbol("x")

    if op == "simplify":
        out = sp.simplify(expr)
    elif op == "expand":
        out = sp.expand(expr)
    elif op == "solve":
        sol = sp.solve(expr, *syms) if syms else sp.solve(expr)
        return {"解": str(sol), "说明": f"方程 {expression} 关于 {var} 的解"}
    elif op == "integrate":
        out = sp.integrate(expr, x)
    elif op == "definite_integrate":
        lo, _, hi = str(extra).partition(",")
        out = sp.integrate(expr, (x, _parse(lo.strip()), _parse(hi.strip())))
    elif op == "diff":
        out = sp.diff(expr, *syms) if len(syms) > 1 else sp.diff(expr, x)
    elif op == "limit":
        pt, _, direction = str(extra).partition(",")
        out = sp.limit(expr, x, _parse(pt.strip() or "0"),
                       direction.strip() or "+")
    elif op == "series":
        pt, _, order = str(extra).partition(",")
        out = sp.series(expr, x, _parse(pt.strip() or "0"),
                        int(order.strip() or 5)).removeO()
    elif op == "evalf":
        out = sp.N(expr, 12)
    else:
        raise ValueError(f"不支持的操作「{op}」，可选：simplify/expand/solve/integrate/"
                         f"definite_integrate/diff/limit/series/evalf")

    return {
        "结果": str(out),
        "LaTeX": sp.latex(out),
        "数值近似": str(sp.N(out, 8)) if out.is_number else "",
    }


@tool(
    "sympy_check_equality",
    "验证两个表达式是否恒等，返回成立、不成立或无法判定，以及差式化简结果",
    {"left": "左边表达式，如 0.5*erfc(sqrt(x))",
     "right": "右边表达式，如 (1-sqrt(x/(1+x)))/2"},
)
def sympy_check_equality(left: str, right: str):
    a, b = _parse(left), _parse(right)
    diff = sp.simplify(a - b)
    equal = True if diff == 0 else diff.equals(0)
    return {
        "恒等": equal,
        "差式化简": str(diff),
        "结论": ("两式恒等（推导正确）" if equal is True else
                 "在当前符号假设下两式不恒等，请检查定义域与推导" if equal is False else
                 "符号化简无法判定；请检查定义域、变量假设或补充独立数值/解析验证"),
    }
