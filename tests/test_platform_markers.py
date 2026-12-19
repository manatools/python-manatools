#!/usr/bin/env python3

"""Check the platform markers of the package dependencies and its classifiers.

Evaluates every dependency's environment marker for a Linux and a Windows
install, the way pip does when it reads the wheel's Requires-Dist lines:
- dbus-python is installed on Linux only, windows-curses on Windows only;
- the other required dependencies are installed on both;
- the classifiers name both Linux and Windows.

With poetry-core available the Requires-Dist lines are the ones the wheel
build writes; otherwise they are derived from pyproject.toml directly.
On the current platform it also checks that the matching dependency is
importable when installed (dbus on Linux, curses on Windows).

Run directly: python3 tests/test_platform_markers.py (exit 0 = pass).
"""

import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')

try:
    import tomllib
except ImportError:            # Python < 3.11
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

try:
    from packaging.markers import Marker
    from packaging.requirements import Requirement
except ImportError:            # pip always vendors packaging
    from pip._vendor.packaging.markers import Marker
    from pip._vendor.packaging.requirements import Requirement

FAILURES = []

# The marker variables pip evaluates, for each target platform.
ENVIRONMENTS = {
    "linux": {"sys_platform": "linux", "platform_system": "Linux", "os_name": "posix"},
    "win32": {"sys_platform": "win32", "platform_system": "Windows", "os_name": "nt"},
}


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def _pep508(name, spec):
    """PEP 508 string for a [tool.poetry.dependencies] entry, None if optional."""
    if isinstance(spec, str):
        return name
    if spec.get("optional"):
        return None
    marker = spec.get("markers")
    return f"{name} ; {marker}" if marker else name


def requires_dist():
    """Required (non-extra) dependencies as PEP 508 strings, and their source."""
    try:
        from poetry.core.factory import Factory
        package = Factory().create_poetry(ROOT).package
        return [d.to_pep_508() for d in package.requires if not d.is_optional()], "poetry-core"
    except ImportError:
        pass
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        deps = tomllib.load(f)["tool"]["poetry"]["dependencies"]
    reqs = [_pep508(n, s) for n, s in deps.items() if n.lower() != "python"]
    return [r for r in reqs if r], "pyproject.toml"


def installed_on(requirements, platform):
    """Normalised names of the requirements pip installs on *platform*."""
    env = dict(ENVIRONMENTS[platform])
    names = set()
    for text in requirements:
        req = Requirement(text)
        if req.marker is None or Marker(str(req.marker)).evaluate(env):
            names.add(re.sub(r"[-_.]+", "-", req.name).lower())
    return names


def main():
    if tomllib is None:
        print("SKIP: no TOML parser (Python < 3.11 without tomli)")
        return 0
    reqs, source = requires_dist()
    print(f"Requires-Dist from {source}:")
    for r in reqs:
        print("     " + r)

    linux = installed_on(reqs, "linux")
    win = installed_on(reqs, "win32")
    check("linux: dbus-python installed", "dbus-python" in linux, sorted(linux))
    check("linux: windows-curses not installed", "windows-curses" not in linux, sorted(linux))
    check("windows: windows-curses installed", "windows-curses" in win, sorted(win))
    check("windows: dbus-python not installed", "dbus-python" not in win, sorted(win))
    common = {"python-gettext", "pyyaml"}
    check("both: python-gettext and PyYAML installed", common <= linux and common <= win,
          f"linux={sorted(linux)} windows={sorted(win)}")
    check("only those two dependencies differ", linux ^ win == {"dbus-python", "windows-curses"},
          sorted(linux ^ win))

    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        classifiers = tomllib.load(f)["tool"]["poetry"].get("classifiers", [])
    check("classifier: POSIX :: Linux", "Operating System :: POSIX :: Linux" in classifiers, classifiers)
    check("classifier: Microsoft :: Windows", "Operating System :: Microsoft :: Windows" in classifiers,
          classifiers)

    # The dependency installed here must provide its module.
    if sys.platform == "win32":
        try:
            import curses  # noqa: F401  (windows-curses)
            ok = True
        except ImportError:
            ok = False
        check("this Windows install: curses importable (windows-curses)", ok)
    elif sys.platform.startswith("linux"):
        try:
            import dbus  # noqa: F401
            print("ok   this Linux install: dbus importable")
        except ImportError:
            print("note this Linux install has no dbus-python (not installed from the wheel)")

    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
