"""Mutation testing: plant one small bug at a time in the validator and check that the tests notice.

A test suite with high line coverage can still miss things: a line can run without anything checking its result.
Mutation testing asks a sharper question. For every comparison, boolean, constant and arithmetic operator in the
core modules it makes one change (< to <=, and to or, True to False, 800 to 801, + to -), runs the test suite
against that copy, and records whether some test failed ("killed") or everything still passed ("survived").
Survivors are behaviour that no test pins down.

    python scripts/mutation_test.py               # all core modules, 2 workers
    python scripts/mutation_test.py --list        # only show what would be mutated
"""
from __future__ import annotations

import argparse
import ast
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TARGETS = ["devcheck/checks/fields.py", "devcheck/checks/crossfield.py", "devcheck/checks/system.py",
           "devcheck/firmware.py", "devcheck/loader.py", "devcheck/paths.py", "devcheck/issues.py",
           "devcheck/validator.py", "devcheck/locate.py"]

SWAP_CMP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq,
            ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
SWAP_BIN = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}
SYMBOL = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=", ast.In: "in",
          ast.NotIn: "not in", ast.Is: "is", ast.IsNot: "is not", ast.Add: "+", ast.Sub: "-", ast.Mult: "*",
          ast.Div: "/", ast.And: "and", ast.Or: "or"}


@dataclass
class Mutant:
    module: str
    index: int
    line: int
    operator: str
    change: str
    status: str = ""
    seconds: float = 0.0


def _skip(node, parents) -> bool:
    """Leave alone: docstrings, f-strings, type annotations, and __all__/version metadata."""
    return any(isinstance(p, (ast.JoinedStr, ast.arg)) for p in parents)


class _Finder(ast.NodeVisitor):
    """Walk the tree in a fixed order and list every place a mutation can be made."""

    def __init__(self):
        self.sites: list[tuple[ast.AST, str, str, int]] = []      # node, operator kind, change, line
        self.parents: list[ast.AST] = []

    def generic_visit(self, node):
        self.parents.append(node)
        super().generic_visit(node)
        self.parents.pop()

    def visit_Compare(self, node):
        for i, op in enumerate(node.ops):
            if type(op) in SWAP_CMP:
                self.sites.append((node, f"cmp{i}", f"{SYMBOL[type(op)]} -> {SYMBOL[SWAP_CMP[type(op)]]}",
                                   node.lineno))
        self.generic_visit(node)

    def visit_BoolOp(self, node):
        other = ast.Or if isinstance(node.op, ast.And) else ast.And
        self.sites.append((node, "boolop", f"{SYMBOL[type(node.op)]} -> {SYMBOL[other]}", node.lineno))
        self.generic_visit(node)

    def visit_UnaryOp(self, node):
        if isinstance(node.op, ast.Not):
            self.sites.append((node, "not", "not x -> x", node.lineno))
        self.generic_visit(node)

    def visit_BinOp(self, node):
        if type(node.op) in SWAP_BIN and not (isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)):
            self.sites.append((node, "binop", f"{SYMBOL[type(node.op)]} -> {SYMBOL[SWAP_BIN[type(node.op)]]}",
                               node.lineno))
        self.generic_visit(node)

    def visit_Constant(self, node):
        if _skip(node, self.parents):
            return
        v = node.value
        if isinstance(v, bool):
            self.sites.append((node, "bool", f"{v} -> {not v}", node.lineno))
        elif isinstance(v, int):
            self.sites.append((node, "number", f"{v} -> {v + 1}", node.lineno))
        elif isinstance(v, float):
            self.sites.append((node, "number", f"{v} -> {v * 1.1:g}", node.lineno))


def _docstring_nodes(tree) -> set[int]:
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                out.add(id(body[0].value))
    return out


def sites(module: str):
    tree = ast.parse((SRC / module).read_text(encoding="utf-8"))
    finder = _Finder()
    finder.visit(tree)
    docs = _docstring_nodes(tree)
    return tree, [s for s in finder.sites if id(s[0]) not in docs]


def mutate(module: str, index: int) -> str:
    tree, found = sites(module)
    node, kind, _, _ = found[index]
    if kind.startswith("cmp"):
        i = int(kind[3:])
        node.ops[i] = SWAP_CMP[type(node.ops[i])]()
    elif kind == "boolop":
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif kind == "not":
        # replace `not x` by `x`: find the parent and swap the child in place
        for parent in ast.walk(tree):
            for field, value in ast.iter_fields(parent):
                if value is node:
                    setattr(parent, field, node.operand)
                elif isinstance(value, list) and node in value:
                    value[value.index(node)] = node.operand
    elif kind == "binop":
        node.op = SWAP_BIN[type(node.op)]()
    elif kind == "bool":
        node.value = not node.value
    elif kind == "number":
        node.value = node.value + 1 if isinstance(node.value, int) else node.value * 1.1
    return ast.unparse(ast.fix_missing_locations(tree))


def _run_one(m: Mutant) -> Mutant:
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "src"
        shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("*.egg-info", "__pycache__"))
        (dst / m.module).write_text(mutate(m.module, m.index), encoding="utf-8")
        env = {**os.environ, "PYTHONPATH": str(dst), "PYTHONDONTWRITEBYTECODE": "1"}
        t0 = time.time()
        try:
            proc = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider",
                                   "--no-header", str(ROOT / "tests")], cwd=ROOT, env=env,
                                  capture_output=True, text=True, timeout=120)
            m.status = "survived" if proc.returncode == 0 else "killed"
        except subprocess.TimeoutExpired:
            m.status = "killed"                        # an infinite loop is a failure the tests caught
        m.seconds = round(time.time() - t0, 2)
    return m


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--module", action="append", help="only these modules (path under src/)")
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    a = ap.parse_args(argv)
    mutants = []
    for module in a.module or TARGETS:
        for i, (_, kind, change, line) in enumerate(sites(module)[1]):
            mutants.append(Mutant(module, i, line, kind.rstrip("0123456789"), change))
    if a.list:
        for m in mutants:
            print(f"{m.module}:{m.line:<4} {m.operator:<7} {m.change}")
        print(f"{len(mutants)} mutants")
        return
    # sanity check: the unmutated code must pass, otherwise every mutant would look killed
    base = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(ROOT / "tests")],
                          cwd=ROOT, capture_output=True, text=True)
    if base.returncode != 0:
        sys.exit("the test suite fails without mutations; fix that first")
    t0 = time.time()
    done = []
    with ProcessPoolExecutor(a.workers) as pool:
        for k, m in enumerate(pool.map(_run_one, mutants), 1):
            done.append(m)
            if k % 25 == 0 or k == len(mutants):
                print(f"  {k}/{len(mutants)} mutants, {sum(x.status == 'killed' for x in done)} killed", flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "mutation.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(asdict(done[0])))
        w.writeheader()
        w.writerows(asdict(m) for m in done)
    per = {}
    for m in done:
        d = per.setdefault(m.module, {"mutants": 0, "killed": 0})
        d["mutants"] += 1
        d["killed"] += m.status == "killed"
    for d in per.values():
        d["score"] = round(d["killed"] / d["mutants"], 4)
    total = {"mutants": len(done), "killed": sum(m.status == "killed" for m in done)}
    total["score"] = round(total["killed"] / total["mutants"], 4)
    summary = {"total": total, "per_module": per, "minutes": round((time.time() - t0) / 60, 1),
               "survivors": [asdict(m) for m in done if m.status == "survived"]}
    (a.out / "mutation_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"mutation score {total['score']:.1%} ({total['killed']}/{total['mutants']} killed) "
          f"in {summary['minutes']} min")
    for m in summary["survivors"]:
        print(f"  survived  {m['module']}:{m['line']}  {m['change']}")


if __name__ == "__main__":
    main()
