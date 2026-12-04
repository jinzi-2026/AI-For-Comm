# -*- coding: utf-8 -*-
"""完全离线的数学工具回归：python -B tests/test_math_tools_safety.py。"""
import ast
import builtins
import importlib.util
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import socket
import sys
import types
import unittest
from unittest import mock

import sympy as sp
from sympy.parsing import sympy_parser


# 只加载目标文件；不导入 tools/__init__、日志、配置、流水线或其他工具。
MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "math_tools.py"
registry = types.ModuleType("tools.registry")
registry.tool = lambda *args, **kwargs: lambda function: function
spec = importlib.util.spec_from_file_location("offline_math_tools", MODULE_PATH)
math_tools = importlib.util.module_from_spec(spec)
with mock.patch.dict(sys.modules, {
    "tools": types.ModuleType("tools"), "tools.registry": registry,
}), mock.patch.object(socket, "socket", side_effect=AssertionError("network forbidden")):
    spec.loader.exec_module(math_tools)


# 不包含文件、进程或网络操作；导入探针也由测试替身截获，绝不实际导入。
IMPORT_PROBE = "math_tools_safety_probe"
REJECTED = (
    "__import__('math_tools_safety_probe')", "__import__(1)",
    "x.__class__", "(0).__class__", "sin.__globals__", "x.real",
    "x[0]", "(1, 2)[0]", "[x for x in (1, 2)]",
    "{x for x in (1, 2)}", "{x: x for x in (1, 2)}", "(x for x in (1, 2))",
    "lambda x: x", "(lambda x: x)(1)",
    "unknown(x)", "(unknown)(x)", "((unknown))(x)", "(unknown\n(x))",
    "f(x)", "open(1)", "eval(1)", "getattr(x, x)",
    "Symbol(x)", "Function(x)", "sympify(x)", "Integer(1)", "Float(1)",
    "sin(x, evaluate=False)", "sin(*x)", "sin(**x)",
    "[1, 2]", "{'x': 1}", "(1, 2)", "'x'", "f'{x}'", "True", "None",
    "x if x else 0", "x and y", "x < y", "(x := 1)", "x; 1", "import math",
)


class MathToolsSafetyTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection"):
            patcher = mock.patch.object(socket, name, side_effect=AssertionError("network forbidden"))
            patcher.start()
            self.addCleanup(patcher.stop)
        real_import = builtins.__import__
        self.import_probe = mock.Mock(return_value=sp.Integer(123))

        def guarded_import(name, *args, **kwargs):
            if name == IMPORT_PROBE:
                return self.import_probe(name)
            return real_import(name, *args, **kwargs)

        patcher = mock.patch.object(builtins, "__import__", side_effect=guarded_import)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.import_probe.assert_not_called()

    def test_existing_operations(self):
        cases = (
            ("simplify", "sin(x)**2 + cos(x)**2", "x", "", "1"),
            ("expand", "(x+1)**2", "x", "", "x**2 + 2*x + 1"),
            ("integrate", "2x", "x", "", "x**2"),
            ("definite_integrate", "exp(-x**2)", "x", "-oo,oo", "sqrt(pi)"),
            ("definite_integrate", "x", "x", "0,2pi", "2*pi**2"),
            ("diff", "x**2*t**3", "x,t", "", "6*t**2*x"),
            ("diff", "sin(x)", "x", "", "cos(x)"),
            ("limit", "sin(x)/x", "x", "0,+", "1"),
            ("limit", "1/x", "x", "0,-", "-oo"),
            ("limit", "sin(x)/x", "x", "", "1"),
            ("series", "exp(x)", "x", "0,5", "x**4/24 + x**3/6 + x**2/2 + x + 1"),
            ("series", "exp(x)", "x", "", "x**4/24 + x**3/6 + x**2/2 + x + 1"),
        )
        for op, expression, var, extra, expected in cases:
            with self.subTest(op=op, expression=expression, extra=extra):
                result = math_tools.sympy_compute(op, expression, var, extra)
                self.assertEqual(expected, result["结果"])
                self.assertIn("LaTeX", result)
                self.assertIn("数值近似", result)

    def test_equations_and_numeric_evaluation(self):
        result = math_tools.sympy_compute("solve", "x**2-5x+6=0")
        self.assertEqual("[2, 3]", result["解"])
        self.assertEqual("[2]", math_tools.sympy_compute("solve", "x+1=3")["解"])
        self.assertAlmostEqual(
            1.41421356237, float(math_tools.sympy_compute("evalf", "sqrt(2)")["结果"]), places=10)
        self.assertEqual("0", math_tools.sympy_compute("evalf", "sqrt(4)=2")["结果"])

    def test_equality_entrypoint(self):
        for left, right in (
            ("erfc(sqrt(x/2))/2", "Qfunc(sqrt(x/2))"),
            ("Q(x)", "erfc(sqrt(x))/2"),
            ("sin(x)**2 + cos(x)**2", "1"),
            ("2x*(x+1)", "2*x*(x+1)"),
        ):
            with self.subTest(left=left):
                result = math_tools.sympy_check_equality(left, right)
                self.assertTrue(result["恒等"])
                self.assertEqual("0", result["差式化简"])
        self.assertFalse(math_tools.sympy_check_equality("sqrt(x)", "x")["恒等"])

    def test_numbers_symbols_and_implicit_multiplication(self):
        x, y, z = sp.symbols("x y z")
        cases = (
            ("1/3", sp.Rational(1, 3)), ("-x**2 + +x", -x**2 + x),
            ("2**3**2", sp.Integer(512)), ("7 % 3 + 7 // 3", sp.Integer(3)),
            ("0.125 + 1e-3", sp.Float("0.125") + sp.Float("1e-3")),
            ("0.1234567890123456789012345", sp.Float("0.1234567890123456789012345")),
            (".5", sp.Float("0.5")), ("0x10 + 0b10", sp.Integer(18)),
            ("1_000", sp.Integer(1000)), ("2j + I", 3*sp.I),
            ("2x + 3xyz", 2*x + 3*x*y*z),
            ("2(x+1)(x-1)", 2*(x+1)*(x-1)),
            ("sin 2x", sp.sin(2*x)), ("sin**2(x) + cos**2 x", sp.sin(x)**2 + sp.cos(x)**2),
            ("sin(x)(x+1)", sp.sin(x)*(x+1)),
            ("sin((x))(x+1)", sp.sin(x)*(x+1)),
            ("3! + factorial(4)", sp.Integer(30)),
            ("Eb/N0 + SNR + x0", sp.Symbol("Eb")/sp.Symbol("N0") + sp.Symbol("SNR") + sp.Symbol("x0")),
            ("alpha + theta + R_1", sp.Symbol("alpha") + sp.Symbol("theta") + sp.Symbol("R_1")),
        )
        for expression, expected in cases:
            with self.subTest(expression=expression):
                self.assertEqual(expected, math_tools._parse(expression))

    def test_all_environment_functions_and_constants(self):
        x = sp.Symbol("x")
        for name, value in math_tools._ENV.items():
            with self.subTest(name=name):
                if callable(value):
                    args = (x, sp.Integer(2)) if name == "binom" else (x,)
                    text = "x,2" if name == "binom" else "x"
                    self.assertEqual(value(*args), math_tools._parse(f"{name}({text})"))
                else:
                    self.assertEqual(value, math_tools._parse(name))
        self.assertEqual(sp.Integer(3), math_tools._parse("log(8,2)"))
        self.assertEqual(sp.Integer(6), math_tools._parse("binom(4,2)"))

    def test_forbidden_syntax_and_calls(self):
        for expression in REJECTED:
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError):
                    math_tools._parse(expression)

    def test_both_math_entrypoints_reject_payloads(self):
        for expression in REJECTED:
            calls = (
                (math_tools.sympy_compute, ("simplify", expression)),
                (math_tools.sympy_check_equality, (expression, "0")),
                (math_tools.sympy_check_equality, ("0", expression)),
            )
            for function, args in calls:
                with self.subTest(function=function.__name__, args=args):
                    with self.assertRaises(ValueError):
                        function(*args)

    def test_equation_sides_cannot_bypass_parser(self):
        for payload in REJECTED:
            for expression in (f"{payload}=0", f"0={payload}"):
                for op in ("solve", "evalf"):
                    with self.subTest(op=op, expression=expression):
                        with self.assertRaises(ValueError):
                            math_tools.sympy_compute(op, expression)

    def test_extra_parameters_cannot_bypass_parser(self):
        for payload in REJECTED:
            for op, extra in (
                ("definite_integrate", f"{payload},1"),
                ("definite_integrate", f"0,{payload}"),
                ("limit", f"{payload},+"), ("limit", f"0,{payload}"),
                ("series", f"{payload},5"), ("series", f"0,{payload}"),
            ):
                with self.subTest(op=op, extra=extra):
                    with self.assertRaises(ValueError):
                        math_tools.sympy_compute(op, "x", "x", extra)

    def test_transformed_ast_is_also_allowlisted(self):
        # 即使词法转换输出这些节点，AST 层仍拒绝；不使用 eval 执行测试输入。
        expressions = (
            "__import__(1)", "x.real", "x[0]", "unknown(x)", "(lambda x: x)(1)",
            "[x for x in (1,2)]", "(1,2)", "True", "'x'", "sin(*x)",
            "sin(x, evaluate=False)", "sin('x')", "Integer(True)", "Integer(x)",
            "Float('x + 1')", "Number('1+2')", "Symbol('__import__')",
        )
        for expression in expressions:
            tree = ast.parse(expression, mode="eval")
            with self.subTest(expression=expression):
                with mock.patch.object(math_tools.ast, "parse", return_value=tree):
                    with self.assertRaises(ValueError):
                        math_tools._parse("1")

    def test_sympy_eval_path_is_not_used(self):
        with mock.patch.object(sympy_parser, "parse_expr", side_effect=AssertionError("parse_expr forbidden")), \
             mock.patch.object(sympy_parser, "eval_expr", side_effect=AssertionError("eval_expr forbidden")), \
             mock.patch.object(math_tools, "eval", create=True, side_effect=AssertionError("eval forbidden")):
            self.assertEqual(2*sp.Symbol("x") + 1, math_tools._parse("2x + sin(pi/2)"))
            self.assertEqual(sp.Float("0.25"), math_tools._parse("0.25"))

    def test_parse_dictionaries_are_fresh(self):
        before = dict(math_tools._ENV)
        seen = []

        def mark_dictionaries(tokens, local_dict, global_dict):
            self.assertNotIn("probe", local_dict)
            self.assertNotIn("probe", global_dict)
            seen.append((local_dict, global_dict))
            local_dict["probe"] = sp.Symbol("probe")
            global_dict["probe"] = sp.Symbol("probe")
            return tokens

        with mock.patch.object(math_tools, "_TRANSFORMS", (mark_dictionaries,) + math_tools._TRANSFORMS):
            for _ in range(3):
                self.assertEqual(sp.Symbol("x") + 1, math_tools._parse("x+1"))
        self.assertEqual(3, len({id(local) for local, _ in seen}))
        self.assertEqual(3, len({id(global_) for _, global_ in seen}))
        self.assertEqual(before, dict(math_tools._ENV))
        with self.assertRaises(ValueError):
            math_tools._parse("unknown(x)")
        with ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(math_tools._parse, ["2x + 3xyz"] * 12))
        self.assertTrue(all(result == results[0] for result in results))
        self.assertEqual(before, dict(math_tools._ENV))

    def test_invalid_inputs(self):
        for expression in ("", "(", ")", "sin(", "x+", "x=1", "# comment", 1, None):
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError):
                    math_tools._parse(expression)


if __name__ == "__main__":
    unittest.main(verbosity=2)
