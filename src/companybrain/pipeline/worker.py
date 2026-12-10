"""The background worker that runs pipeline jobs.

A single daemon thread takes job ids from a queue and runs their stages. Jobs are rows in ``processing_jobs``, so a
restart resumes whatever was queued or interrupted. With ``inline_pipeline`` (tests, the CLI, the seeder) a job runs
in the calling thread instead, which makes processing synchronous and deterministic.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import TYPE_CHECKING

from .stages import run_job

if TYPE_CHECKING:
    from ..runtime import Brain

log = logging.getLogger(__name__)


class PipelineWorker:
    def __init__(self, brain: Brain) -> None:
        self.brain = brain
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._active = 0
        self._lock = threading.Lock()

    @property
    def inline(self) -> bool:
        return self.brain.settings.inline_pipeline

    def start(self) -> None:
        """Start the thread and re-queue jobs a previous process left unfinished."""
        if self.inline or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, name="companybrain-pipeline", daemon=True)
        self._thread.start()
        self.resume()

    def resume(self) -> int:
        """Queue every job that is still ``queued`` or was ``running`` when the process stopped."""
        store = self.brain.store
        store.run("UPDATE processing_jobs SET status = 'queued' WHERE status = 'running'")
        store.run("UPDATE processing_stages SET status = 'pending', started_at = NULL WHERE status = 'running'")
        jobs = store.all("SELECT id FROM processing_jobs WHERE status = 'queued' ORDER BY created_at")
        for job in jobs:
            self.submit(job["id"])
        return len(jobs)

    def submit(self, job_id: str) -> None:
        if self.inline:
            run_job(self.brain, job_id)
            return
        with self._lock:
            self._active += 1
        self._queue.put(job_id)

    def _loop(self) -> None:
        while True:
            job_id = self._queue.get()
            if job_id is None:
                return
            try:
                run_job(self.brain, job_id)
            except Exception:  # run_job records stage errors itself; this guards the thread
                log.exception("pipeline job %s crashed", job_id)
            finally:
                with self._lock:
                    self._active -= 1

    def pending(self) -> int:
        with self._lock:
            return self._active

    def wait_idle(self, timeout: float = 60.0) -> bool:
        """Block until every submitted job has finished (True) or the timeout passes (False)."""
        deadline = time.monotonic() + timeout
        while self.pending() > 0:
            if time.monotonic() > deadline:
                return False
            time.sleep(0.02)
        return True

    def stop(self) -> None:
        if self._thread is None:
            return
        self._queue.put(None)
        self._thread.join(timeout=10.0)
        self._thread = None
