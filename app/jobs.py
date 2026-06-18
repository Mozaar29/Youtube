import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Job:
    id: str
    vm_name: str
    profile: str
    status: str = "queued"
    log: list = field(default_factory=list)
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)

    def append_log(self, message: str) -> None:
        if message:
            self.log.append(message)


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, vm_name: str, profile: str) -> Job:
        job = Job(id=str(uuid.uuid4()), vm_name=vm_name, profile=profile)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Optional[Job]:
        return self._jobs.get(job_id)

    def all(self) -> list[Job]:
        return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)


JOBS = JobStore()
