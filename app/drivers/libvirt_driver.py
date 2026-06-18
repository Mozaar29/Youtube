from .. import provisioner
from ..jobs import Job
from ..models import VMCreateRequest
from ..targets import HypervisorTarget
from .base import HypervisorDriver


class LibvirtDriver(HypervisorDriver):
    """Provisions VMs on a local/SSH-reachable KVM host via virt-install."""

    async def provision(self, target: HypervisorTarget, req: VMCreateRequest, profile: dict, job: Job) -> None:
        await provisioner.run(job, req, profile, libvirt_uri=target.libvirt_uri)
