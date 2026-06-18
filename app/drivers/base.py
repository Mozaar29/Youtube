from abc import ABC, abstractmethod

from ..jobs import Job
from ..models import VMCreateRequest
from ..targets import HypervisorTarget


class HypervisorDriver(ABC):
    """Common interface every hypervisor backend must implement.

    A driver receives a fully-resolved target (connection info), the VM
    request, and the OS profile, and is responsible for staging whatever
    it needs (ISO/cloud image, answer file) and creating + starting the VM.
    Progress and errors are reported through `job`.
    """

    @abstractmethod
    async def provision(
        self,
        target: HypervisorTarget,
        req: VMCreateRequest,
        profile: dict,
        job: Job,
    ) -> None:
        raise NotImplementedError
