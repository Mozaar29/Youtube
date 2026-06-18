# OS install profiles. "family" selects which unattended-install mechanism
# is used (see provisioner.py):
#   preseed      -> classic Debian/Ubuntu installer, served over HTTP
#   kickstart    -> RHEL/Rocky/Fedora installer, served over HTTP
#   nocloud      -> Ubuntu Server "autoinstall" (subiquity/cloud-init), served over HTTP
#   autounattend -> Windows Setup answer file, injected as a small CD-ROM image
#
# ISO URLs point at a specific release and will go stale over time; update
# them here (or pass a local --location override) when a new release ships.
OS_PROFILES = {
    "debian12": {
        "label": "Debian 12 (Bookworm) - netinst",
        "family": "preseed",
        "iso_url": "https://cdimage.debian.org/cdimage/release/current/amd64/iso-cd/debian-12.8.0-amd64-netinst.iso",
        "os_variant": "debian12",
    },
    "ubuntu24.04": {
        "label": "Ubuntu 24.04 LTS Server",
        "family": "nocloud",
        "iso_url": "https://releases.ubuntu.com/24.04/ubuntu-24.04.1-live-server-amd64.iso",
        "os_variant": "ubuntu24.04",
    },
    "rocky9": {
        "label": "Rocky Linux 9 (minimal)",
        "family": "kickstart",
        "iso_url": "https://download.rockylinux.org/pub/rocky/9/isos/x86_64/Rocky-9-latest-x86_64-minimal.iso",
        "os_variant": "rocky9",
    },
    "windows": {
        "label": "Windows (ISO fournie manuellement)",
        "family": "autounattend",
        "iso_url": None,
        "os_variant": "win10",
    },
}
