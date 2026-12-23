#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Cross-backend API parity checker for python-manatools.

Parses the widget modules under manatools/aui/backends/{curses,gtk,qt,web} with
`ast` (no framework import required, so it runs without Qt/GTK installed) and
compares each widget's PUBLIC method surface across the four backends.

Widgets are keyed by the string returned from their widgetClass() method; if that
cannot be resolved statically, the class name is used as a fallback.

Run from the repository root.
"""

import argparse
import ast
import os
import sys

BACKENDS = ("curses", "gtk", "qt", "web")

# Backend-specific internals that are expected to differ; not parity violations.
IGNORED_METHODS = {
    "render",
    "widgetClass",
}


def widget_class_of(node: ast.ClassDef):
    """Return the string that widgetClass() returns, if statically resolvable."""
    for item in node.body:
        if isinstance(item, ast.FunctionDef) and item.name == "widgetClass":
            for stmt in ast.walk(item):
                if isinstance(stmt, ast.Return) and isinstance(
                    stmt.value, ast.Constant
                ) and isinstance(stmt.value.value, str):
                    return stmt.value.value
    return None


def public_methods(node: ast.ClassDef):
    names = set()
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not item.name.startswith("_") and item.name not in IGNORED_METHODS:
                names.add(item.name)
    return names


def scan_backend(base_dir, backend):
    """Return {widget_key: (methods_set, source_path)} for one backend dir."""
    result = {}
    bdir = os.path.join(base_dir, "manatools", "aui", "backends", backend)
    if not os.path.isdir(bdir):
        return result
    for fn in sorted(os.listdir(bdir)):
        if not fn.endswith(".py") or fn == "__init__.py":
            continue
        path = os.path.join(bdir, fn)
        try:
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), filename=path)
        except (SyntaxError, UnicodeDecodeError) as e:
            print(f"  (skip {path}: {e})", file=sys.stderr)
            continue
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                key = widget_class_of(node) or node.name
                result[key] = (public_methods(node), path)
    return result


def build_index(base_dir):
    """Return {widget_key: {backend: methods_set}}."""
    index = {}
    for backend in BACKENDS:
        for key, (methods, _path) in scan_backend(base_dir, backend).items():
            index.setdefault(key, {})[backend] = methods
    return index


def report_widget(widget, per_backend, gaps_only):
    present_backends = [b for b in BACKENDS if b in per_backend]
    all_methods = set()
    for b in present_backends:
        all_methods |= per_backend[b]

    findings = []
    for m in sorted(all_methods):
        havers = [b for b in present_backends if m in per_backend[b]]
        missing = [b for b in present_backends if m not in per_backend[b]]
        if missing:
            if len(havers) == 1:
                findings.append(f"    only on {havers[0]}: {m}()  "
                                f"-> parity violation (promote or make private)")
            else:
                findings.append(f"    missing on {', '.join(missing)}: {m}()")

    missing_backends = [b for b in BACKENDS if b not in per_backend]

    if gaps_only and not findings and not missing_backends:
        return False

    print(f"\n### {widget}")
    if missing_backends:
        print(f"    (no module found for backends: {', '.join(missing_backends)})")

    # Matrix
    header = "    method".ljust(34) + "".join(b.ljust(9) for b in BACKENDS)
    print(header)
    for m in sorted(all_methods):
        row = f"    {m}".ljust(34)
        for b in BACKENDS:
            if b not in per_backend:
                row += "n/a".ljust(9)
            else:
                row += ("*".ljust(9) if m in per_backend[b] else "-".ljust(9))
        print(row)

    if findings:
        print("    findings:")
        for f in findings:
            print(f)
    else:
        print("    findings: none")
    return True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--widget", default=None,
                   help="Check a single widget by its widgetClass (e.g. YTable)")
    p.add_argument("--gaps-only", action="store_true",
                   help="Only show widgets that have gaps or missing backends")
    p.add_argument("--repo-root", default=".",
                   help="Repository root (default: current dir)")
    args = p.parse_args()

    base = os.path.abspath(args.repo_root)
    if not os.path.isdir(os.path.join(base, "manatools", "aui", "backends")):
        print("error: run from the repo root, or pass --repo-root", file=sys.stderr)
        return 2

    index = build_index(base)
    if not index:
        print("no widget classes found", file=sys.stderr)
        return 2

    keys = [args.widget] if args.widget else sorted(index)
    shown = 0
    total_violations = 0
    for key in keys:
        if key not in index:
            print(f"widget not found: {key}", file=sys.stderr)
            continue
        if report_widget(key, index[key], args.gaps_only):
            shown += 1
        # count violations for exit status
        per = index[key]
        present = [b for b in BACKENDS if b in per]
        allm = set().union(*[per[b] for b in present]) if present else set()
        for m in allm:
            havers = [b for b in present if m in per[b]]
            if len(havers) == 1 and len(present) > 1:
                total_violations += 1

    print(f"\nwidgets checked: {len(keys)}; shown: {shown}; "
          f"single-backend public methods: {total_violations}")
    return 1 if total_violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
