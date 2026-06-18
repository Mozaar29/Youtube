from typing import Literal, Optional

from pydantic import BaseModel


class NetworkConfig(BaseModel):
    mode: Literal["dhcp", "static"] = "dhcp"
    ip_address: Optional[str] = None
    netmask: str = "255.255.255.0"
    gateway: Optional[str] = None
    dns: str = "8.8.8.8"


class VMCreateRequest(BaseModel):
    profile: str
    target_id: str
    vm_name: str
    vcpus: int = 2
    ram_mb: int = 2048
    disk_gb: int = 20
    hostname: str
    username: str
    password: str
    timezone: str = "Europe/Paris"
    locale: str = "fr_FR.UTF-8"
    keyboard_layout: str = "fr"
    network: NetworkConfig = NetworkConfig()
    libvirt_network: str = "default"
    windows_iso_path: Optional[str] = None
    virtio_iso_path: Optional[str] = None
