#!/usr/bin/env python3

"""Check documents_dir(), the default folder of the file dialogs.

On every platform it returns an existing directory.

On Windows it comes from SHGetKnownFolderPath(FOLDERID_Documents), so it:
- matches the Documents folder recorded for the user in the registry
  (HKCU ...\\Explorer\\User Shell Folders\\Personal, which also follows a
  OneDrive redirection).
The shell allocates the returned string, so there is no MAX_PATH (260)
limit; that is not exercised here, as it would mean redirecting the user's
real Documents folder to a long path.

Elsewhere it is the XDG documents directory or the home directory.

Run directly: python3 tests/test_documents_dir.py (exit 0 = pass).
"""

import os
import sys

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from manatools.aui import yui_common  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def same_dir(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def registry_documents():
    import winreg
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                         r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
    value, _type = winreg.QueryValueEx(key, "Personal")
    return os.path.expandvars(value)


def windows_checks(path):
    known = yui_common._windows_documents_dir()
    check("known folder lookup succeeds", bool(known), known)
    check("documents_dir() is the known folder", known and same_dir(path, known), (path, known))
    reg = registry_documents()
    check("matches the registry Documents folder", same_dir(path, reg), (path, reg))
    print(f"     Documents: {path}")


def other_checks(path):
    home = os.path.expanduser("~")
    check("is the home directory or below it", same_dir(path, home)
          or os.path.realpath(path).startswith(os.path.realpath(home) + os.sep), (path, home))
    check("no Windows lookup off Windows", yui_common._windows_documents_dir() is None)


def main():
    path = yui_common.documents_dir()
    check("returns an existing directory", isinstance(path, str) and os.path.isdir(path), path)
    if sys.platform == "win32":
        windows_checks(path)
    else:
        other_checks(path)

    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
