"""Find the line a dotted path sits on in the original JSON text, so issues can point at a line number
(terminal output, GitHub pull-request annotations). A small scanner, not a full parser: it only needs to
track strings, nesting and which key opened each object."""
from __future__ import annotations


def key_lines(text: str) -> dict[str, int]:
    found: dict[str, int] = {}
    stack: list[str | None] = []
    pending: str | None = None
    line, i, n = 1, 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "\n":
            line += 1
        elif ch == '"':
            j, buf = i + 1, []
            while j < n and text[j] != '"':
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                    continue
                buf.append(text[j])
                j += 1
            s = "".join(buf)
            k = j + 1
            while k < n and text[k] in " \t\r\n":
                k += 1
            if k < n and text[k] == ":":
                path = ".".join([key for key in stack[1:] if key is not None] + [s])
                found.setdefault(path, line)
                pending = s
            line += text.count("\n", i, j)
            i = j
        elif ch in "{[":
            stack.append(pending)
            pending = None
        elif ch in "}]":
            if stack:
                stack.pop()
        elif ch == ",":
            pending = None
        i += 1
    return found


def locate(text: str, path: str, _cache: dict | None = None) -> int:
    lines = key_lines(text) if _cache is None else _cache
    parts = path.split(".") if path else []
    while parts:
        p = ".".join(parts)
        if p in lines:
            return lines[p]
        parts.pop()
    return 1
