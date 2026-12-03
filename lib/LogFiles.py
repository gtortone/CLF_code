"""
Log files written by main.py and by the run processes it forks.

RunManager starts every run in a multiprocessing.Process (fork): the child gets a copy of
the log handlers of main.py, with their open file and their next rotation time (18:00).
When a child rotates a file (run.log -> run.log.YYYY-MM-DD, new run.log), main.py and the
next children, forked from main.py, still have the old file open and the old rotation time:
- Python >= 3.12: doRollover() sees that the dated file exists ("already rolled over") and
  returns, the process keeps writing into the old file, now the dated one: the rows of the
  new night end up in the file of the night before, the new file stays almost empty;
- Python < 3.12: doRollover() deletes the dated file and renames the current one to it:
  the rows of the night before are lost.
(logs/shots.csv is written only by the runs, so it was hit at every run.)

TimedRotatingFileHandler here checks, before each record, that its open file is still the
one at its path; if another process rotated it, it opens the new file and takes the
rotation time from it (same rule as at start: from the time the file was last modified).
"""

import logging.handlers
import os


class ProcessSafeRollover:
    """Mixin for logging.handlers.TimedRotatingFileHandler (see the module docstring)."""

    def shouldRollover(self, record):
        if self._rotated_elsewhere():
            self._reopen()
        return super().shouldRollover(record)

    def _rotated_elsewhere(self):
        if self.stream is None:                     # delay=True and nothing written yet
            return False
        try:
            on_disk = os.stat(self.baseFilename)
        except FileNotFoundError:                   # renamed, new file not created yet
            return True
        mine = os.fstat(self.stream.fileno())
        return (on_disk.st_dev, on_disk.st_ino) != (mine.st_dev, mine.st_ino)

    def _reopen(self):
        self.stream.close()
        self.stream = self._open()
        self.rolloverAt = self.computeRollover(int(os.stat(self.baseFilename).st_mtime))


class TimedRotatingFileHandler(ProcessSafeRollover, logging.handlers.TimedRotatingFileHandler):
    pass
