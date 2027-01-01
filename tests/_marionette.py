"""Minimal Firefox Marionette client for the browser tests (stdlib only).

Starts a headless Firefox on a throw-away profile and drives it over the
Marionette socket: navigate, run a script in the page, take a screenshot.
"""
import base64
import json
import shutil
import socket
import subprocess
import tempfile
import time


def find_firefox():
    for name in ("firefox", "firefox-esr"):
        path = shutil.which(name)
        if path:
            return path
    return None


class Marionette:
    def __init__(self, firefox=None, startup_timeout=60):
        self._firefox = firefox or find_firefox()
        if not self._firefox:
            raise RuntimeError("firefox not found")
        self._profile = tempfile.mkdtemp(prefix="mana-marionette-")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self._port = s.getsockname()[1]
        with open(f"{self._profile}/user.js", "w") as fh:
            fh.write(f'user_pref("marionette.port", {self._port});\n'
                     'user_pref("browser.shell.checkDefaultBrowser", false);\n'
                     'user_pref("datareporting.policy.dataSubmissionEnabled", false);\n'
                     'user_pref("toolkit.telemetry.reportingpolicy.firstRun", false);\n'
                     'user_pref("browser.aboutwelcome.enabled", false);\n')
        self._proc = subprocess.Popen(
            [self._firefox, "--headless", "--no-remote", "--marionette",
             "--profile", self._profile, "--width", "1000", "--height", "700"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._sock = None
        self._buf = b""
        self._id = 0
        end = time.time() + startup_timeout
        while True:
            try:
                self._sock = socket.create_connection(("127.0.0.1", self._port), timeout=30)
                break
            except OSError:
                if time.time() > end or self._proc.poll() is not None:
                    self.close()
                    raise RuntimeError("firefox did not open the Marionette port")
                time.sleep(0.2)
        self._recv()  # hello
        self.command("WebDriver:NewSession", {})

    def _recv(self):
        while b":" not in self._buf:
            self._more()
        size, _, self._buf = self._buf.partition(b":")
        size = int(size)
        while len(self._buf) < size:
            self._more()
        body, self._buf = self._buf[:size], self._buf[size:]
        return json.loads(body)

    def _more(self):
        chunk = self._sock.recv(65536)
        if not chunk:
            raise RuntimeError("Marionette connection closed")
        self._buf += chunk

    def command(self, name, params=None):
        self._id += 1
        body = json.dumps([0, self._id, name, params or {}]).encode()
        self._sock.sendall(str(len(body)).encode() + b":" + body)
        while True:
            msg = self._recv()
            if msg[0] == 1 and msg[1] == self._id:
                break
        if msg[2]:
            raise RuntimeError(f"{name}: {msg[2].get('error')}: {msg[2].get('message')}")
        result = msg[3]
        return result.get("value") if isinstance(result, dict) and "value" in result else result

    def navigate(self, url):
        self.command("WebDriver:Navigate", {"url": url})

    def js(self, script, *args):
        """Run *script* (a function body, use ``return``) in the page."""
        return self.command("WebDriver:ExecuteScript", {"script": script, "args": list(args)})

    def wait_js(self, script, timeout=10.0):
        """Poll *script* until it returns a truthy value; return it (or the last one)."""
        end = time.time() + timeout
        while True:
            value = self.js(script)
            if value or time.time() > end:
                return value
            time.sleep(0.1)

    def screenshot(self, path):
        data = self.command("WebDriver:TakeScreenshot", {"full": True})
        with open(path, "wb") as fh:
            fh.write(base64.b64decode(data))

    def close(self):
        try:
            if self._sock is not None:
                self._sock.settimeout(5)
                self.command("Marionette:Quit", {"flags": ["eForceQuit"]})
        except Exception:
            pass
        try:
            if self._sock is not None:
                self._sock.close()
        except Exception:
            pass
        try:
            self._proc.wait(timeout=10)
        except Exception:
            self._proc.kill()
        shutil.rmtree(self._profile, ignore_errors=True)
