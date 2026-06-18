from .base import HypervisorDriver
from .libvirt_driver import LibvirtDriver
from .proxmox_driver import ProxmoxDriver

# To add a new hypervisor backend (Hyper-V, VMware, VirtualBox...):
#   1. Create app/drivers/<name>_driver.py implementing HypervisorDriver.provision()
#   2. Add the relevant connection fields to HypervisorTarget in app/targets.py
#   3. Register an instance below under a new target.type key
#
# Likely integration points for future backends:
#   - Hyper-V: WinRM/PowerShell remoting (New-VM, Set-VMFirmware, mount an
#     unattend.xml on a virtual floppy/DVD, same idea as the Windows path here)
#   - VMware (ESXi/vCenter): pyvmomi or the vSphere REST API, OVF deploy +
#     guestinfo userdata for cloud-init-capable guests
#   - VirtualBox: VBoxManage CLI or its SOAP API, unattended install support
#     via VBoxManage's built-in --unattended flags
DRIVERS: dict[str, HypervisorDriver] = {
    "libvirt": LibvirtDriver(),
    "proxmox": ProxmoxDriver(),
}


def get_driver(hypervisor_type: str) -> HypervisorDriver:
    driver = DRIVERS.get(hypervisor_type)
    if not driver:
        raise ValueError(f"Type d'hyperviseur non supporté: {hypervisor_type}")
    return driver
