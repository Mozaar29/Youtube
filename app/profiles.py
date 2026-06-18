# OS install profiles. "family" selects which unattended-install mechanism
# the libvirt driver uses (see app/drivers/libvirt_driver.py / provisioner.py):
#   preseed      -> classic Debian/Ubuntu installer, served over HTTP
#   kickstart    -> RHEL/Rocky/Fedora installer, served over HTTP
#   nocloud      -> Ubuntu Server "autoinstall" (subiquity/cloud-init), served over HTTP
#   autounattend -> Windows Setup answer file, injected as a small CD-ROM image
#
# "cloud_image_url" is used by the Proxmox driver instead: rather than
# booting the installer ISO, it imports a ready-made cloud image and
# configures it with Proxmox's native cloud-init support. Not needed for
# Windows, which always goes through the ISO + autounattend.xml route.
#
# URLs point at a specific release and will go stale over time; update
# them here (or pass a local override) when a new release ships.
OS_PROFILES = {
    "debian12": {
        "label": "Debian 12 (Bookworm) - netinst",
        "family": "preseed",
        "iso_url": "https://cdimage.debian.org/cdimage/release/current/amd64/iso-cd/debian-12.8.0-amd64-netinst.iso",
        "cloud_image_url": "https://cloud.debian.org/images/cloud/bookworm/latest/debian-12-generic-amd64.qcow2",
        "os_variant": "debian12",
    },
    "ubuntu24.04": {
        "label": "Ubuntu 24.04 LTS Server",
        "family": "nocloud",
        "iso_url": "https://releases.ubuntu.com/24.04/ubuntu-24.04.1-live-server-amd64.iso",
        "cloud_image_url": "https://cloud-images.ubuntu.com/releases/24.04/release/ubuntu-24.04-server-cloudimg-amd64.img",
        "os_variant": "ubuntu24.04",
    },
    "rocky9": {
        "label": "Rocky Linux 9 (minimal)",
        "family": "kickstart",
        "iso_url": "https://download.rockylinux.org/pub/rocky/9/isos/x86_64/Rocky-9-latest-x86_64-minimal.iso",
        "cloud_image_url": "https://dl.rockylinux.org/pub/rocky/9/images/x86_64/Rocky-9-GenericCloud.latest.x86_64.qcow2",
        "os_variant": "rocky9",
    },
    "windows": {
        "label": "Windows (ISO fournie manuellement)",
        "family": "autounattend",
        "iso_url": None,
        "cloud_image_url": None,
        "os_variant": "win10",
    },
}
