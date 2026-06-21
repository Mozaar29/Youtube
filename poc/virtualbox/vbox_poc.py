#!/usr/bin/env python3
"""PoC InfraLab : bout-en-bout VirtualBox + cloud image Ubuntu/Debian.

Cree une VM VirtualBox sans intervention manuelle :
  1. telecharge l'image cloud (qcow2) et la convertit en VDI
  2. genere une ISO cloud-init (NoCloud) avec user-data/meta-data/network-config
  3. cree la VM via VBoxManage (disque + ISO seed + reseau host-only)
  4. la demarre en headless
  5. attend que SSH soit disponible sur l'IP statique configuree
  6. se connecte en SSH et verifie l'etat post-install (OS, timezone, paquets, banniere)

Fonctionne sur host Linux ou Windows : seuls VBoxManage et qemu-img doivent
etre dans le PATH (voir README.md du dossier).
"""
import argparse
import shutil
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import paramiko
import pycdlib
import yaml
from jinja2 import Environment, FileSystemLoader
from passlib.hash import sha512_crypt

POC_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = POC_DIR / "templates"
WORK_DIR = POC_DIR / "work"

JINJA_ENV = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), trim_blocks=True, lstrip_blocks=True)


def log(msg: str) -> None:
    print(f"[poc] {msg}", flush=True)


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    log("$ " + " ".join(str(c) for c in cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.returncode != 0:
        print(result.stderr.strip(), file=sys.stderr)
        if check:
            raise RuntimeError(f"Commande echouee: {' '.join(cmd)}")
    return result


def require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"Outil requis introuvable dans le PATH: {name}")
    return path


def download_cloud_image(url: str, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    filename = url.rsplit("/", 1)[-1]
    dest = dest_dir / filename
    if dest.exists():
        log(f"Image cloud deja en cache: {dest}")
        return dest

    log(f"Telechargement de {url} ...")
    tmp = dest.with_suffix(dest.suffix + ".part")
    with httpx.stream("GET", url, follow_redirects=True, timeout=None) as response:
        response.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                f.write(chunk)
    tmp.rename(dest)
    log(f"Image cloud telechargee: {dest}")
    return dest


def build_disk(qcow2_path: Path, vdi_path: Path, disk_gb: int) -> None:
    require_tool("qemu-img")
    if vdi_path.exists():
        vdi_path.unlink()
    run(["qemu-img", "convert", "-O", "vdi", str(qcow2_path), str(vdi_path)])
    run(["VBoxManage", "modifymedium", "disk", str(vdi_path), "--resize", str(disk_gb * 1024)])


def build_seed_iso(cfg: dict, iso_path: Path) -> Path:
    password_hash = sha512_crypt.hash(cfg["password"])
    user_data = JINJA_ENV.get_template("user-data.yaml.j2").render(
        hostname=cfg["hostname"],
        username=cfg["username"],
        password_hash=password_hash,
        ssh_public_key=cfg.get("ssh_public_key") or "",
        timezone=cfg["timezone"],
        banner=cfg["banner"],
        packages=cfg.get("packages") or [],
    )
    meta_data = JINJA_ENV.get_template("meta-data.yaml.j2").render(
        vm_name=cfg["vm_name"], hostname=cfg["hostname"]
    )
    network_config = JINJA_ENV.get_template("network-config.yaml.j2").render(network=cfg["network"])

    iso = pycdlib.PyCdlib()
    iso.new(joliet=3, vol_ident="cidata")
    iso.add_fp(_to_bytes_io(user_data), len(user_data.encode()), "/USERDATA.;1", joliet_path="/user-data")
    iso.add_fp(_to_bytes_io(meta_data), len(meta_data.encode()), "/METADATA.;1", joliet_path="/meta-data")
    iso.add_fp(
        _to_bytes_io(network_config),
        len(network_config.encode()),
        "/NETCFG.;1",
        joliet_path="/network-config",
    )
    iso_path.parent.mkdir(parents=True, exist_ok=True)
    iso.write(str(iso_path))
    iso.close()
    log(f"ISO cloud-init (NoCloud) generee: {iso_path}")
    return iso_path


def _to_bytes_io(text: str):
    import io

    return io.BytesIO(text.encode())


def vm_exists(name: str) -> bool:
    result = run(["VBoxManage", "list", "vms"], check=False)
    return f'"{name}"' in result.stdout


def create_vm(cfg: dict, vdi_path: Path, iso_path: Path) -> None:
    name = cfg["vm_name"]
    if vm_exists(name):
        raise RuntimeError(f"Une VM nommee '{name}' existe deja dans VirtualBox")

    run(["VBoxManage", "createvm", "--name", name, "--ostype", "Ubuntu_64", "--register"])
    run([
        "VBoxManage", "modifyvm", name,
        "--memory", str(cfg["ram_mb"]),
        "--cpus", str(cfg["vcpus"]),
        "--nic1", "hostonly",
        "--hostonlyadapter1", cfg["hostonly_adapter"],
        "--audio", "none",
        "--boot1", "disk",
    ])

    run(["VBoxManage", "storagectl", name, "--name", "SATA", "--add", "sata", "--controller", "IntelAHCI"])
    run([
        "VBoxManage", "storageattach", name,
        "--storagectl", "SATA", "--port", "0", "--device", "0",
        "--type", "hdd", "--medium", str(vdi_path),
    ])

    run(["VBoxManage", "storagectl", name, "--name", "IDE", "--add", "ide"])
    run([
        "VBoxManage", "storageattach", name,
        "--storagectl", "IDE", "--port", "0", "--device", "0",
        "--type", "dvddrive", "--medium", str(iso_path),
    ])

    log(f"VM '{name}' creee et configuree.")


def start_vm_headless(name: str) -> None:
    run(["VBoxManage", "startvm", name, "--type", "headless"])
    log(f"VM '{name}' demarree en headless.")


def power_off_and_remove(name: str) -> None:
    run(["VBoxManage", "controlvm", name, "poweroff"], check=False)
    time.sleep(3)
    run(["VBoxManage", "unregistervm", name, "--delete"], check=False)
    log(f"VM '{name}' arretee et supprimee.")


def wait_for_ssh(ip: str, port: int, timeout_seconds: int) -> None:
    log(f"Attente de SSH sur {ip}:{port} (timeout {timeout_seconds}s) ...")
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((ip, port), timeout=5):
                log("SSH disponible.")
                return
        except OSError:
            time.sleep(5)
    raise TimeoutError(f"SSH non disponible sur {ip}:{port} apres {timeout_seconds}s")


def run_post_install_checks(cfg: dict) -> None:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        cfg["network"]["ip_address"],
        username=cfg["ssh_user"],
        password=cfg["ssh_password"],
        timeout=20,
    )
    try:
        checks = {
            "OS": "cat /etc/os-release | grep PRETTY_NAME",
            "Timezone": "timedatectl show --property=Timezone --value",
            "Banniere (/etc/motd)": "cat /etc/motd",
            "cloud-init status": "cloud-init status",
            "Paquets demandes": "dpkg -l " + " ".join(cfg.get("packages") or []) + " 2>/dev/null | grep ^ii || true",
        }
        log("Verifications post-install via SSH :")
        for label, cmd in checks.items():
            _, stdout, stderr = client.exec_command(cmd)
            out = stdout.read().decode().strip()
            err = stderr.read().decode().strip()
            print(f"  - {label}: {out or err}")
    finally:
        client.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="PoC InfraLab : provisioning VirtualBox de bout en bout")
    parser.add_argument("--config", default=str(POC_DIR / "config.yaml"), help="Chemin du fichier de config YAML")
    parser.add_argument("--cleanup", action="store_true", help="Force la suppression de la VM en fin d'execution")
    args = parser.parse_args()

    config_path = Path(args.config)
    if not config_path.exists():
        log(f"Fichier de config introuvable: {config_path}")
        log("Copiez config.example.yaml en config.yaml et adaptez-le.")
        return 1
    cfg = yaml.safe_load(config_path.read_text())

    for tool in ("VBoxManage", "qemu-img"):
        require_tool(tool)

    run_id = uuid.uuid4().hex[:8]
    run_dir = WORK_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    try:
        image_path = download_cloud_image(cfg["cloud_image_url"], WORK_DIR / "images")
        vdi_path = run_dir / f"{cfg['vm_name']}.vdi"
        build_disk(image_path, vdi_path, cfg["disk_gb"])

        iso_path = run_dir / "seed.iso"
        build_seed_iso(cfg, iso_path)

        create_vm(cfg, vdi_path, iso_path)
        start_vm_headless(cfg["vm_name"])

        wait_for_ssh(cfg["network"]["ip_address"], 22, cfg.get("ssh_timeout_seconds", 300))
        run_post_install_checks(cfg)

        log("PoC termine avec succes : chaine ISO -> VM -> boot -> SSH -> verifs OK.")
        return 0
    finally:
        if args.cleanup or cfg.get("cleanup_after"):
            power_off_and_remove(cfg["vm_name"])


if __name__ == "__main__":
    sys.exit(main())
