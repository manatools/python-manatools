#!/usr/bin/env python3

"""Two-process check of how the web server claims its listening port.

A child process starts the web server and holds its port; this process then
tries to use the same port.

While the port is held (every platform):
- a socket with SO_REUSEADDR cannot bind it.  On Windows SO_REUSEADDR would
  let a second process share a port in use: the holder prevents that with
  SO_EXCLUSIVEADDRUSE.  On Linux/macOS a listening port is never shared;
- a second ThreadedHTTPServer on it raises OSError;
- a second WebServer asked for it through MUI_WEB_PORT falls back to a free
  port, and the first process keeps answering on the held one.

Socket options of the listening socket:
- Windows: SO_EXCLUSIVEADDRUSE set, allow_reuse_address off;
- Linux/macOS: SO_REUSEADDR set (allow_reuse_address on), as before.

After the holder exits:
- Linux/macOS: the port is taken again at once, although a connection of
  the old server is still in TIME_WAIT (a socket without SO_REUSEADDR is
  refused at that point): the reusable-address behaviour is retained;
- Windows: the port can be claimed again.

Run directly: python3 tests/test_web_port_two_process.py (exit 0 = pass).
"""

import errno
import http.server
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
# allow running from repo root
sys.path.insert(0, ROOT)

os.environ.pop("MUI_WEB_PORT", None)

from manatools.aui.backends.web.server import ThreadedHTTPServer, WebServer  # noqa: E402

WINDOWS = sys.platform == "win32"
HOST = "127.0.0.1"
PROBE = "/static/css/manatools.css"
FAILURES = []

HOLDER = r"""
import sys
sys.path.insert(0, sys.argv[1])
from manatools.aui.backends.web.server import WebServer
server = WebServer(port=0)
server.start()
print(server.port, flush=True)
sys.stdin.read()          # hold the port until the parent closes our stdin
server.stop()
"""


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def start_holder():
    proc = subprocess.Popen([sys.executable, "-c", HOLDER, ROOT], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    line = proc.stdout.readline().strip()
    if not line.isdigit():
        proc.kill()
        raise RuntimeError(f"holder process did not report a port: {line!r}")
    return proc, int(line)


def stop_holder(proc):
    try:
        proc.stdin.close()
        proc.wait(timeout=15)
    except Exception:
        proc.kill()
        proc.wait()
    proc.stdout.close()


def status(port):
    """HTTP status of the probe file on *port*, or the error raised."""
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}{PROBE}", timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        return e


def bind_error(port, reuse):
    """errno of binding a plain socket to *port*, None when it succeeds."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if reuse:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((HOST, port))
        return None
    except OSError as e:
        return e.errno or getattr(e, "winerror", None) or -1
    finally:
        s.close()


def server_closes_first(port):
    """Make one request and read until the server closes the connection, so
    that the server's end of it is the one left in TIME_WAIT."""
    with socket.create_connection((HOST, port), timeout=5) as c:
        c.sendall(f"GET {PROBE} HTTP/1.1\r\nHost: {HOST}:{port}\r\nConnection: close\r\n\r\n".encode())
        while c.recv(65536):
            pass


def main():
    # -- socket options of the listening socket --------------------------------
    srv = ThreadedHTTPServer((HOST, 0), http.server.BaseHTTPRequestHandler)
    try:
        reuse = srv.socket.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR)
        if WINDOWS:
            exclusive = srv.socket.getsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE)
            check("windows: SO_EXCLUSIVEADDRUSE set", exclusive != 0, exclusive)
            check("windows: allow_reuse_address off, SO_REUSEADDR not set",
                  ThreadedHTTPServer.allow_reuse_address is False and reuse == 0,
                  (ThreadedHTTPServer.allow_reuse_address, reuse))
        else:
            check("posix: allow_reuse_address on, SO_REUSEADDR set",
                  ThreadedHTTPServer.allow_reuse_address is True and reuse != 0,
                  (ThreadedHTTPServer.allow_reuse_address, reuse))
            check("posix: no SO_EXCLUSIVEADDRUSE on this platform",
                  not hasattr(socket, "SO_EXCLUSIVEADDRUSE"))
    finally:
        srv.server_close()

    # -- while another process holds the port ------------------------------------
    holder, port = start_holder()
    second = None
    try:
        check("holder process answers on its port", status(port) == 200, status(port))

        err = bind_error(port, reuse=True)
        check("held port: a SO_REUSEADDR socket cannot bind it", err is not None, err)

        try:
            other = ThreadedHTTPServer((HOST, port), http.server.BaseHTTPRequestHandler)
            other.server_close()
            raised = None
        except OSError as e:
            raised = e
        check("held port: second ThreadedHTTPServer raises OSError", raised is not None)

        os.environ["MUI_WEB_PORT"] = str(port)
        try:
            second = WebServer()
            check("MUI_WEB_PORT read", second.port == port, second.port)
            second.start()
        finally:
            os.environ.pop("MUI_WEB_PORT", None)
        check("held port: second WebServer falls back to another port",
              second.port not in (0, port), (second.port, port))
        check("second server answers on its own port", status(second.port) == 200, status(second.port))
        check("holder process still answers on the held port", status(port) == 200, status(port))
        check("holder process still running", holder.poll() is None, holder.poll())
        second.stop()
        second = None

        if not WINDOWS:
            server_closes_first(port)
    finally:
        if second is not None:
            second.stop()
        stop_holder(holder)

    # -- after the holder exits -----------------------------------------------------
    if WINDOWS:
        again = None
        deadline = time.time() + 10
        while time.time() < deadline:
            again = WebServer(port=port)
            again.start()
            if again.port == port:
                break
            again.stop()
            time.sleep(0.25)
        check("windows: port can be claimed again after the holder exits", again.port == port,
              (again.port, port))
        check("windows: new server answers on it", status(port) == 200, status(port))
        again.stop()
    else:
        err = bind_error(port, reuse=False)
        if err == errno.EADDRINUSE:
            print("ok   posix: old connection in TIME_WAIT (a socket without SO_REUSEADDR is refused)")
        else:
            print(f"note posix: no TIME_WAIT connection left on the port (bind gave {err}); "
                  "the next check is then weaker")
        again = WebServer(port=port)
        again.start()
        check("posix: port taken again at once after the holder exits (reusable address)",
              again.port == port, (again.port, port))
        check("posix: new server answers on it", status(port) == 200, status(port))
        again.stop()

    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
