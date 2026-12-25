"""Asks the engine that reads ICs and faces (identity/engine.py). It runs in a process of its own, starts when somebody is checked and ends by itself after
five quiet minutes. Without it nothing stops: whatever it would have looked at goes to a person.
"""
import base64
import contextlib
import json
import logging
import os
import select
import subprocess
import sys
import threading
import time

_logger = logging.getLogger(__name__)

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "identity", "engine.py")
PATIENCE = 90  # seconds for one question, the first start included
_lock, _box = threading.Lock(), {}


class NotHere(Exception):
    """The engine can't be used on this server right now."""


def _command():
    python = os.environ.get("IDENTITY_PYTHON") or ("/usr/bin/python3.12" if os.path.exists("/usr/bin/python3.12") else sys.executable)
    lib = os.environ.get("IDENTITY_LIB", "/opt/identity")
    return [python, "-I", HERE, *(["--lib", lib] if os.path.isdir(lib) else [])]


def _start():
    """A new process. It gets no key, no password and no address of ours: only where programs are."""
    return subprocess.Popen(_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8"},
                            cwd="/", start_new_session=True, bufsize=0)


def stop():
    process = _box.pop("process", None)
    if process:
        with contextlib.suppress(Exception):
            process.kill()
            process.wait(5)


def _line(process, until):
    """One line of the answer, or nothing when it takes too long or the process is gone."""
    parts = []
    while time.monotonic() < until:
        if not select.select([process.stdout], [], [], max(0.0, until - time.monotonic()))[0]:
            return b""
        part = os.read(process.stdout.fileno(), 1 << 20)
        if not part:
            return b""
        parts.append(part)
        if part.endswith(b"\n"):
            return b"".join(parts)
    return b""


def ask(do, images=(), **more):
    """One question, one answer. `images` are bytes. Raises NotHere when there is no engine."""
    question = {"do": do, **more}
    if images:
        question["images"] = [base64.b64encode(i).decode() for i in images]
    line = json.dumps(question).encode() + b"\n"
    with _lock:
        for turn in (1, 2):  # it may have gone to sleep just now
            process = _box.get("process")
            if not process or process.poll() is not None:
                stop()
                try:
                    process = _box["process"] = _start()
                except OSError as exc:
                    raise NotHere(str(exc)) from exc
            until = time.monotonic() + PATIENCE
            try:
                sent = 0
                while sent < len(line):
                    sent += process.stdin.write(line[sent:sent + (1 << 16)])
                said = _line(process, until)
            except (BrokenPipeError, OSError, ValueError):
                said = b""
            if said:
                answer = json.loads(said)
                if answer.get("why") == "error":
                    _logger.warning("Identity engine: %s failed, %s", do, answer.get("what"))
                return answer
            code = process.poll()
            stop()
            _logger.info("Identity engine gave no answer to %s (try %s, code %s)", do, turn, code)
    raise NotHere("The identity engine doesn't answer.")


def picture(text):
    return base64.b64decode(text) if text else b""


def ready():
    """Whether it can be used here, and what it says about itself."""
    try:
        return ask("hello")
    except NotHere as exc:
        return {"ok": False, "why": str(exc)}
