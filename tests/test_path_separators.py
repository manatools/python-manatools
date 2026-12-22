#!/usr/bin/env python3

"""Separator handling of looks_like_file_path, independent of the platform.

Windows paths cannot be opened on Linux, so the separators are patched
instead: with os.sep='\\' and os.altsep='/' (the Windows values) both
spellings must count as paths, while a bare icon name never does.

Run directly or via pytest.  Exit code 0 = pass.
"""

import os
import sys
from unittest import mock

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import manatools.aui.yui_common as yui_common  # noqa: E402
from manatools.aui.yui_common import looks_like_file_path  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def windows_seps():
    return mock.patch.multiple(yui_common.os, sep="\\", altsep="/")


def posix_seps():
    return mock.patch.multiple(yui_common.os, sep="/", altsep=None)


def test_windows_separators():
    with windows_seps():
        check("win: backslash path", looks_like_file_path(r"C:\icons\logo.png"))
        check("win: relative backslash path", looks_like_file_path(r"icons\logo.png"))
        check("win: forward-slash path (altsep)", looks_like_file_path("icons/logo.png"))
        check("win: bare icon name is no path", not looks_like_file_path("manafirewall"))
        check("win: name with extension is no path", not looks_like_file_path("manafirewall.png"))
        check("win: empty is no path", not looks_like_file_path(""))
    assert not FAILURES, FAILURES


def test_posix_separators():
    with posix_seps():
        check("posix: absolute path", looks_like_file_path("/usr/share/x.png"))
        check("posix: relative path", looks_like_file_path("icons/logo.png"))
        check("posix: bare icon name is no path", not looks_like_file_path("manafirewall"))
        # a backslash is an ordinary character in a POSIX file name
        check("posix: backslash name is no path", not looks_like_file_path(r"icons\logo.png"))
    assert not FAILURES, FAILURES


def test_separators_restored():
    sep, altsep = os.sep, os.altsep
    with windows_seps():
        pass
    check("patch restored", (os.sep, os.altsep) == (sep, altsep))
    assert not FAILURES


def main():
    test_windows_separators()
    test_posix_separators()
    test_separators_restored()
    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED: {FAILURES}")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
