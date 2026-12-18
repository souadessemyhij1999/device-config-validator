"""Replay the git history: for every commit, how many tests existed and how many passed.

The point is to show the red-green-refactor rhythm from the real history rather than describe it: each
"test: ... (red)" commit adds tests that fail, the "feat"/"fix" commit after it makes them pass.

    python scripts/tdd_history.py            # writes results/tdd_history.csv
"""
from __future__ import annotations

import csv
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(*args, cwd=ROOT) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


def run_tests(tree: Path) -> tuple[int, int, int]:
    """(passed, failed, errors) for the tests at this commit; collection errors count every test file as failed."""
    env = {**os.environ, "PYTHONPATH": str(tree / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--no-header", "-rN",
                           "--continue-on-collection-errors", str(tree / "tests")], cwd=tree, env=env,
                          capture_output=True, text=True, timeout=300)
    tail = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    counts = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|errors?)", tail)}
    return counts.get("passed", 0), counts.get("failed", 0), counts.get("error", 0) + counts.get("errors", 0)


def count_tests(tests: Path, src: Path) -> int:
    """How many tests a tests/ folder defines, collected against the given source tree. Used for red commits whose
    tests cannot even be imported yet (the module they test does not exist): pytest then reports errors per file,
    not per test, so the tests are counted against the next commit's code instead."""
    env = {**os.environ, "PYTHONPATH": str(src), "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-p", "no:cacheprovider",
                           "--no-header", str(tests)], cwd=tests.parent, env=env, capture_output=True, text=True,
                          timeout=300)
    m = re.search(r"(\d+) tests? collected", proc.stdout)
    return int(m.group(1)) if m else 0


def kind(subject: str) -> str:
    s = subject.lower()
    if "(red)" in s:
        return "red"
    if s.startswith("refactor"):
        return "refactor"
    if "(green)" in s or s.startswith(("feat", "fix")):
        return "green"
    return "other"


def main():
    commits = git("log", "--reverse", "--format=%h%x09%s").strip().splitlines()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        trees = []
        for line in commits:
            sha, subject = line.split("\t", 1)
            tree = Path(tmp) / sha
            git("worktree", "add", "--detach", "-q", str(tree), sha)
            trees.append((sha, subject, tree))
        try:
            for k, (sha, subject, tree) in enumerate(trees, 1):
                passed, failed, errors = run_tests(tree) if (tree / "tests").exists() else (0, 0, 0)
                total = passed + failed
                if errors and k < len(trees):
                    total = count_tests(tree / "tests", trees[k][2] / "src")
                rows.append({"n": k, "commit": sha, "kind": kind(subject), "tests": total, "passed": passed,
                             "failing": total - passed, "subject": subject})
                print(f"{k:>2} {sha} {kind(subject):<8} tests {total:>3} passed {passed:>3} failing "
                      f"{total - passed:>3}  {subject[:58]}")
        finally:
            for _, _, tree in trees:
                git("worktree", "remove", "--force", str(tree))
    out = ROOT / "results" / "tdd_history.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
