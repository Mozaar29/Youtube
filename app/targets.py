import json
import os
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from .config import DATA_DIR

# Contains credentials (Proxmox API tokens) -> never commit this file.
# Copy data/targets.example.json to data/targets.json and edit it.
TARGETS_FILE = Path(os.environ.get("VM_AUTOINSTALL_TARGETS_FILE", DATA_DIR / "targets.json"))


class HypervisorTarget(BaseModel):
    id: str
    label: str
    type: str  # "libvirt" | "proxmox" (more backends can be added later)

    # --- libvirt ---
    libvirt_uri: Optional[str] = None

    # --- proxmox ---
    proxmox_host: Optional[str] = None
    proxmox_port: int = 8006
    proxmox_node: Optional[str] = None
    proxmox_token_id: Optional[str] = None  # "user@realm!tokenid"
    proxmox_token_secret: Optional[str] = None
    proxmox_verify_ssl: bool = True
    proxmox_iso_storage: Optional[str] = None  # storage with "ISO image" content, e.g. "local"
    proxmox_disk_storage: Optional[str] = None  # storage for VM disks, e.g. "local-lvm"
    proxmox_snippets_storage: Optional[str] = None  # storage with "Snippets" content enabled (optional)
    proxmox_bridge: str = "vmbr0"


def load_targets() -> dict[str, HypervisorTarget]:
    if not TARGETS_FILE.exists():
        return {}
    raw = json.loads(TARGETS_FILE.read_text())
    return {entry["id"]: HypervisorTarget(**entry) for entry in raw}
