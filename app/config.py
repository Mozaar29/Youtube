import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("VM_AUTOINSTALL_DATA_DIR", BASE_DIR / "data"))
ISO_DIR = DATA_DIR / "isos"
VM_DIR = DATA_DIR / "vms"
ANSWERS_DIR = DATA_DIR / "answers"

for directory in (ISO_DIR, VM_DIR, ANSWERS_DIR):
    directory.mkdir(parents=True, exist_ok=True)

HTTP_HOST = os.environ.get("VM_AUTOINSTALL_HTTP_HOST", "0.0.0.0")
HTTP_PORT = int(os.environ.get("VM_AUTOINSTALL_HTTP_PORT", "8000"))

# Must be reachable from the guest VM during boot (e.g. the host's LAN IP),
# not "localhost" — the installer kernel fetches the answer file over HTTP
# from this address.
PUBLIC_BASE_URL = os.environ.get("VM_AUTOINSTALL_PUBLIC_URL", f"http://localhost:{HTTP_PORT}")

LIBVIRT_URI = os.environ.get("VM_AUTOINSTALL_LIBVIRT_URI", "qemu:///system")
DEFAULT_LIBVIRT_NETWORK = os.environ.get("VM_AUTOINSTALL_LIBVIRT_NETWORK", "default")
