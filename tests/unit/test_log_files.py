"""lib/LogFiles.py: daily log files rotated correctly when the runs are forked processes
(RunManager), as on the Rocks. Needs os.fork: skipped on Windows."""

import datetime
import logging
import multiprocessing
import os
import time

import pytest

from lib import LogFiles, ShotsCsv
from conftest import REAL_TIMED_ROTATING_FILE_HANDLER as REAL_TRFH          # noqa: E402

pytestmark = pytest.mark.skipif(not hasattr(os, "fork"), reason="needs fork (Linux, as on the Rocks)")


class SafeCsv(ShotsCsv.HeaderMixin, LogFiles.ProcessSafeRollover, REAL_TRFH):
    pass


class PlainCsv(ShotsCsv.HeaderMixin, REAL_TRFH):          # the handler used before
    pass


def night_files(tmp_path, cls):
    """shots.csv of the night before (last written 30 h ago), handler made in the parent
    (as Run.__init__ in RunManager.submit), then three runs, each in a forked process."""
    path = str(tmp_path / "shots.csv")
    with open(path, "w") as f:
        f.write(ShotsCsv.HEADER + "\nnight before\n")
    old = time.time() - 30 * 3600
    os.utime(path, (old, old))
    h = cls(path, ShotsCsv.HEADER, when="midnight", atTime=datetime.time(hour=18))
    h.setFormatter(logging.Formatter("%(message)s"))
    log = logging.getLogger(f"test_log_files_{cls.__name__}")
    log.setLevel(logging.INFO)
    log.propagate = False
    log.handlers = [h]

    def run(n):
        log.info(f"run {n}")

    ctx = multiprocessing.get_context("fork")
    for n in (1, 2, 3):
        p = ctx.Process(target=run, args=(n,))
        p.start()
        p.join()
        assert p.exitcode == 0
    log.info("main.py")                 # the parent writes too, after the children rotated
    h.close()
    return {f: (tmp_path / f).read_text().splitlines()[1:] for f in sorted(os.listdir(tmp_path))}


def test_plain_handler_loses_or_misplaces_rows(tmp_path):
    files = night_files(tmp_path, PlainCsv)
    # the bug: the rows of the new night are not all in shots.csv
    assert files.get("shots.csv") != ["run 1", "run 2", "run 3", "main.py"]


def test_rows_of_each_night_in_their_file(tmp_path):
    files = night_files(tmp_path, SafeCsv)
    dated = [f for f in files if f != "shots.csv"]
    assert len(dated) == 1
    assert files[dated[0]] == ["night before"]
    assert files["shots.csv"] == ["run 1", "run 2", "run 3", "main.py"]
    # header once at the top of each file
    for f in files:
        assert (tmp_path / f).read_text().splitlines()[0] == ShotsCsv.HEADER
