"""NO OTHER ROUTE, default deny: no text from a request reaches a parser or an evaluator in this package.

It walks the AST of every module under src/concordance and refuses, unless ALLOWED lists it by file and function with a
reason: any import, attribute or alias of sympify, parse_expr, parse_latex, eval, exec, compile or __import__, whether
called or passed as a value; any import of sympy, including a dynamic one; and any import of subprocess. The re module's
compile is exempt by its receiver. Planted cases prove the walk can fail. tools/ is outside it: tools/gauge_panel.py's
eval reads default values from this repo's own source.

The checks themselves are the core's (concordance_core), whose own tests walk its source the same way and watch its
parser as it runs.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Dict, Set, Tuple

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "concordance"
WATCHED = frozenset({"sympify", "parse_expr", "parse_latex", "eval", "exec", "compile", "__import__"})
IMPORT_SYMPY = "import sympy"
IMPORT_SUBPROCESS = "import subprocess"

# (file, function, what) -> why it is safe. A new site fails until someone classifies it here; a stale one fails too.
ALLOWED: Dict[Tuple[str, str, str], str] = {
    ("src/concordance/byom.py", "run_byom", "__import__"):
        "two lazy imports of this package's own airlock and discern, by literal names; no text reaches them",
    ("src/concordance/faces.py", "compose", "__import__"):
        "a lazy import of this package's own ask, by a literal name; no text reaches it",
    ("src/concordance/four_gates.py", "run", "__import__"):
        "a lazy import of this package's own ask, by a literal name; no text reaches it",
    ("src/concordance/web/helm_probes.py", "<module>", IMPORT_SUBPROCESS):
        "the Helm's probes, behind the operator gate: a request names a PROBES key and nothing else, and _run_tool "
        "spawns that key's tool by an argv of sys.executable, -I and a path resolved from this module, shell=False, "
        "with a timeout; no text from a request reaches the command: tests/test_helm_probes.py",
}


class _Walk(ast.NodeVisitor):
    """What one module's tree refers to, each finding as (function, what)."""

    def __init__(self, re_names: Set[str]):
        self.re_names = re_names
        self.stack, self.found = [], set()

    def _hit(self, what: str) -> None:
        self.found.add((".".join(self.stack) or "<module>", what))

    def _scope(self, node) -> None:
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _scope

    def _import_of_sympy(self, module: str) -> None:
        root = module.split(".")[0]
        if root == "sympy":
            self._hit(IMPORT_SYMPY)
        elif root == "subprocess":
            self._hit(IMPORT_SUBPROCESS)

    def visit_Import(self, node) -> None:
        for alias in node.names:
            self._import_of_sympy(alias.name)

    def visit_ImportFrom(self, node) -> None:
        module = node.module or ""
        self._import_of_sympy(module)
        for alias in node.names:
            if alias.name in WATCHED and not (module == "re" and alias.name == "compile"):
                self._hit(alias.name)

    def visit_Name(self, node) -> None:
        if node.id in WATCHED:
            self._hit(node.id)

    def visit_Attribute(self, node) -> None:
        receiver = node.value.id if isinstance(node.value, ast.Name) else None
        if node.attr in WATCHED and not (node.attr == "compile" and receiver in self.re_names):
            self._hit(node.attr)
        self.generic_visit(node)

    def visit_Call(self, node) -> None:
        if isinstance(node.func, ast.Name) and node.func.id == "getattr" and len(node.args) >= 2 \
                and isinstance(node.args[1], ast.Constant) and node.args[1].value in WATCHED:
            self._hit(node.args[1].value)
        self.generic_visit(node)

    def visit_Constant(self, node) -> None:     # a dynamic import names its module in a literal
        if isinstance(node.value, str) and node.value.split(".")[0] in ("sympy", "subprocess"):
            self._import_of_sympy(node.value)


def scan(source: str) -> Set[Tuple[str, str]]:
    tree = ast.parse(source)
    re_names = {alias.asname or alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
                for alias in node.names if alias.name == "re"}
    walk = _Walk(re_names)
    walk.visit(tree)
    return walk.found


def test_no_module_refers_to_an_evaluator_or_sympy_outside_the_list():
    found: Set[Tuple[str, str, str]] = set()
    modules = sorted(SRC.rglob("*.py"))
    assert len(modules) > 100
    for path in modules:
        rel = path.relative_to(ROOT).as_posix()
        found |= {(rel, function, what) for function, what in scan(path.read_text(encoding="utf-8"))}
    assert found - set(ALLOWED) == set(), "a new site: read it, then list it here with its reason"
    assert set(ALLOWED) - found == set(), "a listed site is gone: take it off the list"
    assert all(ALLOWED.values())


PLANTED = {
    "a direct call": ("def f(t):\n    return sympify(t)\n", ("f", "sympify")),
    "a direct call of eval": ("def f(t):\n    return eval(t)\n", ("f", "eval")),
    "a direct call of exec": ("def f(t):\n    exec(t)\n", ("f", "exec")),
    "a direct call of compile": ("def f(t):\n    return compile(t, 'x', 'eval')\n", ("f", "compile")),
    "a direct call of __import__": ("def f(t):\n    return __import__(t)\n", ("f", "__import__")),
    "a method": ("class C:\n    def f(self, t):\n        return sympify(t)\n", ("C.f", "sympify")),
    "an import alias": ("from sympy import sympify as harmless\n", ("<module>", "sympify")),
    "an import alias of parse_expr": ("from sympy.parsing.sympy_parser import parse_expr as p\n", ("<module>", "parse_expr")),
    "an import alias of parse_latex": ("from sympy.parsing.latex import parse_latex as p\n", ("<module>", "parse_latex")),
    "an import alias of a builtin": ("from builtins import eval as e\n", ("<module>", "eval")),
    "a module attribute": ("import sympy\ndef f(t):\n    return sympy.sympify(t)\n", ("f", "sympify")),
    "an aliased module attribute": ("import sympy as sp\ndef f(t):\n    return sp.parse_expr(t)\n", ("f", "parse_expr")),
    "a builtins attribute": ("import builtins\ndef f(t):\n    return builtins.eval(t)\n", ("f", "eval")),
    "getattr by name": ("import builtins\ndef f(t):\n    return getattr(builtins, 'exec')(t)\n", ("f", "exec")),
    "a function passed as a value": ("def f(ts):\n    return list(map(eval, ts))\n", ("f", "eval")),
    "an attribute passed as a value": ("import sympy\ndef f(ts):\n    return map(sympy.sympify, ts)\n", ("f", "sympify")),
    "a function kept in a name": ("parse = sympify\n", ("<module>", "sympify")),
    "compile off another receiver": ("import regex\ndef f(t):\n    return regex.compile(t)\n", ("f", "compile")),
    "compile off a value": ("def f(p, t):\n    return p.compile(t)\n", ("f", "compile")),
    "import sympy": ("import sympy\n", ("<module>", IMPORT_SYMPY)),
    "import sympy in a function": ("def f():\n    import sympy\n", ("f", IMPORT_SYMPY)),
    "from sympy": ("from sympy.core import Symbol\n", ("<module>", IMPORT_SYMPY)),
    "a dynamic import": ("import importlib\ndef f():\n    importlib.import_module('sympy')\n", ("f", IMPORT_SYMPY)),
    "a dynamic import of a part": ("import importlib\nimportlib.import_module('sympy.parsing')\n", ("<module>", IMPORT_SYMPY)),
    "import subprocess": ("import subprocess\n", ("<module>", IMPORT_SUBPROCESS)),
    "from subprocess": ("from subprocess import run\n", ("<module>", IMPORT_SUBPROCESS)),
    "import subprocess in a function": ("def f():\n    import subprocess as s\n", ("f", IMPORT_SUBPROCESS)),
    "a dynamic import of subprocess": ("import importlib\nimportlib.import_module('subprocess')\n", ("<module>", IMPORT_SUBPROCESS)),
}


@pytest.mark.parametrize("case", sorted(PLANTED))
def test_the_walk_fails_on_a_planted_case(case):
    source, finding = PLANTED[case]
    assert finding in scan(source)


@pytest.mark.parametrize("source", [
    "import re\nP = re.compile('x')\n",
    "import re as _re\nP = _re.compile('x')\n",
    "from re import compile as c\nP = c('x')\n",
    "def f(p):\n    return p.search('x')\n",
])
def test_the_re_modules_compile_is_exempt_by_its_receiver(source):
    assert scan(source) == set()
