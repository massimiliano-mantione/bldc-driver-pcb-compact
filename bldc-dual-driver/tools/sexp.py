"""Minimal KiCad S-expression parser / serializer.

Atoms are returned as plain ``str`` (unquoted tokens) or ``QStr`` (quoted
strings), so that a round trip preserves quoting.  Lists are Python lists.
"""

import re


class QStr(str):
    """A string atom that must be written quoted."""


_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)


def parse(text):
    stack = [[]]
    pos = 0
    n = len(text)
    while pos < n:
        m = _TOKEN.match(text, pos)
        if not m:
            if text[pos:].strip() == "":
                break
            raise ValueError("bad s-expression near: %r" % text[pos:pos + 40])
        pos = m.end()
        if m.group(1):
            stack.append([])
        elif m.group(2):
            done = stack.pop()
            stack[-1].append(done)
        elif m.group(3) is not None:
            s = m.group(3).replace('\\"', '"').replace("\\\\", "\\").replace("\\n", "\n")
            stack[-1].append(QStr(s))
        else:
            stack[-1].append(m.group(4))
    if len(stack) != 1:
        raise ValueError("unbalanced s-expression")
    return stack[0][0] if len(stack[0]) == 1 else stack[0]


def _atom(a):
    if isinstance(a, QStr):
        return '"' + a.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(a, float):
        s = ("%.4f" % a).rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    return str(a)


def dumps(node, indent=0):
    """Serialize with KiCad-like formatting (one list per line, tabs)."""
    if not isinstance(node, list):
        return _atom(node)
    if not any(isinstance(c, list) for c in node):
        return "(" + " ".join(_atom(c) for c in node) + ")"
    # keep short "xy" point lists on a single line
    if node and node[0] == "pts":
        return "(pts " + " ".join(dumps(c) for c in node[1:]) + ")"
    head = []
    rest_start = 0
    for i, c in enumerate(node):
        if isinstance(c, list):
            rest_start = i
            break
        head.append(_atom(c))
    out = "(" + " ".join(head)
    pad = "\t" * (indent + 1)
    for c in node[rest_start:]:
        out += "\n" + pad + dumps(c, indent + 1)
    out += "\n" + "\t" * indent + ")"
    return out


def find(node, key):
    """First direct child list whose head is ``key``."""
    for c in node:
        if isinstance(c, list) and c and c[0] == key:
            return c
    return None


def find_all(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def walk(node):
    """Yield every list in the tree (depth first)."""
    if isinstance(node, list):
        yield node
        for c in node:
            yield from walk(c)
