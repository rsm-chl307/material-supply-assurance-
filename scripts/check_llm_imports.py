#!/usr/bin/env python3
"""Fail if any Python file outside the LLM gateway imports a paid-model provider SDK.

All paid LLM / embedding calls must go through packages/llm-gateway (AGENTS.md §7, V10).
Usage: uv run --no-project --python 3.12 python scripts/check_llm_imports.py [repo-root]
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

PROVIDER_MODULES = {"openai", "anthropic", "langchain_openai", "tiktoken"}
ALLOWED_PREFIX = Path("packages/llm-gateway/src/llm_gateway/providers")
SKIP_PARTS = {".venv", "venv", "node_modules", ".git", "__pycache__"}


def violations(root: Path) -> list[str]:
    found: list[str] = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root)
        if SKIP_PARTS.intersection(rel.parts) or rel.is_relative_to(ALLOWED_PREFIX):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(rel))
        except SyntaxError as exc:
            found.append(f"{rel}: cannot parse ({exc.msg})")
            continue
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module]
            for name in names:
                if name.split(".")[0] in PROVIDER_MODULES:
                    found.append(f"{rel}:{node.lineno}: imports '{name}' outside the LLM gateway")
    return found


def main(argv: list[str]) -> int:
    if sys.version_info < (3, 12):
        print("check_llm_imports: requires Python 3.12+ (project syntax); run via uv")
        return 2
    root = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parents[1]
    problems = violations(root)
    for line in problems:
        print(line)
    print(f"check_llm_imports: {len(problems)} violation(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
