"""Where the time goes — steps with their seconds, for a person at a terminal.

  start(total, name)  begin a command's steps (cli.py); step(what) anywhere inside: the previous step ends
                      (its seconds printed), "magura [3/6] svitovyd: code names ..." begins; done() ends
                      the last step and prints the total
  total(n)            the number of steps, once known (triangulate: the sources the folder has + the fusion)

Printed to stderr and only when stderr is a terminal (or MAGURA_PROGRESS=1; =0 never): an agent reading
magura's answer (1bcoder's /search_code, pi's bash) must not get these lines in its prompt.
(One copy of this idea per tool: boyan has its own progress.py — the tools share no library.)
"""
from __future__ import annotations

import os
import sys
import time

_active = None


def enabled(flag=None, var="MAGURA_PROGRESS"):
    if flag is not None:
        return bool(flag)
    v = os.environ.get(var)
    if v:
        return v.lower() not in ("0", "no", "off", "false")
    try:
        return sys.stderr.isatty()
    except (AttributeError, ValueError):
        return False


class Steps:
    def __init__(self, total=None, name="magura", on=True, out=None):
        self.total, self.name, self.on = total, name, on
        self.out = out or sys.stderr
        self.i, self.open = 0, False
        self.t0 = self.t = time.time()

    def step(self, what):
        self._close()
        self.i += 1
        self.t = time.time()
        if self.on:
            n = f"{self.i}/{self.total}" if self.total and self.i <= self.total else str(self.i)
            print(f"{self.name} [{n}] {what} ...", end="", file=self.out, flush=True)
            self.open = True

    def _close(self):
        if self.open:
            print(f" {time.time() - self.t:.1f} s", file=self.out, flush=True)
            self.open = False

    def done(self):
        self._close()
        if self.on and self.i > 1:
            print(f"{self.name}: {time.time() - self.t0:.1f} s in all", file=self.out, flush=True)


def start(total=None, name="magura", flag=None):
    global _active
    _active = Steps(total, name, enabled(flag))
    return _active


def total(n):
    if _active is not None:
        _active.total = n


def step(what):
    if _active is not None:
        _active.step(what)


def done():
    global _active
    if _active is not None:
        _active.done()
    _active = None
