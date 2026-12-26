"""What takes a while and goes on while its owner does something else: fetching a model, installing Air. The window asks how far it is."""
from __future__ import annotations

import threading
import time

from .here import Trouble

KEEPS = 20              # seconds that a finished job stays in the list, so that every window has seen its end


class Job:
    def __init__(self, id_, kind, work):
        self.id, self.kind, self.done, self.all, self.say, self.state, self.trouble = id_, kind, 0, 0, "", "runs", ""
        self.stopped, self.ended, self._cut = False, 0.0, lambda: None
        self.live = None                        # what can be watched meanwhile, for a job that has something to see
        self.thread = threading.Thread(target=self._run, args=(work,), daemon=True, name=f"job {id_}")

    def at_stop(self, cut):
        """`cut` ends what the job waits for, so that a stop works at once and not only at the next step."""
        self._cut = cut
        if self.stopped:                        # it came first
            cut()

    def stop(self):
        self.stopped = True
        self._cut()

    def _run(self, work):
        """`work(job)` yields (done, all, what happens). What it says after a stop is only an echo of the stop."""
        state, trouble = "done", ""
        try:
            for told in work(self):
                self.done, self.all, self.say = told
                if self.stopped:
                    break
        except Trouble as error:
            state, trouble = "failed", str(error)
        except Exception as error:              # a flaw of ours: the window must not wait for ever
            state, trouble = "failed", f"Something went wrong: {type(error).__name__}: {error}"
        if self.stopped:
            state, trouble = "stopped", ""
        self.trouble, self.ended = trouble, time.monotonic()
        self.state = state                      # the last one, because everybody looks at it first

    def told(self):
        return {"id": self.id, "kind": self.kind, "done": self.done, "all": self.all, "say": self.say, "state": self.state, "trouble": self.trouble,
                "live": self.live}


class Jobs:
    def __init__(self):
        self.all, self.lock = {}, threading.Lock()

    def start(self, id_, kind, work):
        with self.lock:
            if id_ in self.all and self.all[id_].state == "runs" and not self.all[id_].stopped:
                return self.all[id_]
            job = self.all[id_] = Job(id_, kind, work)
            job.thread.start()
            return job

    def stop(self, id_):
        if job := self.all.get(id_):
            job.stop()

    def busy(self):
        return any(job.state == "runs" for job in list(self.all.values()))

    def told(self):
        with self.lock:
            now = time.monotonic()
            self.all = {id_: job for id_, job in self.all.items() if job.state == "runs" or now - job.ended < KEEPS}
            return [job.told() for job in self.all.values()]


JOBS = Jobs()
