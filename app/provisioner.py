import shutil
import subprocess
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from passlib.hash import sha512_crypt

from . import iso_manager
from .config import ANSWERS_DIR, BASE_DIR, LIBVIRT_URI as DEFAULT_LIBVIRT_URI, PUBLIC_BASE_URL, VM_DIR
from .jobs import Job
from .models import VMCreateRequest

JINJA_ENV = Environment(
    loader=FileSystemLoader(str(BASE_DIR / "app" / "templates" / "answers")),
    autoescape=select_autoescape(disabled_extensions=("j2",)),
    trim_blocks=True,
    lstrip_blocks=True,
)


async def run(job: Job, req: VMCreateRequest, profile: dict, libvirt_uri: str | None = None) -> None:
    """Provision a VM on a local KVM/libvirt host via virt-install."""
    uri = libvirt_uri or DEFAULT_LIBVIRT_URI
    try:
        job.status = "downloading_iso"
        manual_path = req.windows_iso_path if profile["family"] == "autounattend" else None
        iso_path = await iso_manager.ensure_iso(req.profile, job.append_log, manual_path=manual_path)
        job.append_log(f"ISO prête: {iso_path}")

        job.status = "preparing"
        answers_dir = ANSWERS_DIR / job.id
        answers_dir.mkdir(parents=True, exist_ok=True)
        extra_args, extra_cdroms = render_answer_files(profile, req, answers_dir, job)

        job.status = "creating_disk"
        disk_path = VM_DIR / f"{req.vm_name}.qcow2"
        if disk_path.exists():
            raise RuntimeError(f"Le disque existe déjà: {disk_path}")
        _run(["qemu-img", "create", "-f", "qcow2", str(disk_path), f"{req.disk_gb}G"])
        job.append_log(f"Disque créé: {disk_path}")

        job.status = "installing"
        cmd = build_virt_install_cmd(req, profile, iso_path, disk_path, extra_args, extra_cdroms, uri)
        job.append_log("Commande: " + " ".join(cmd))
        _run(cmd, job)

        job.status = "running"
        job.append_log(
            "VM créée, installation automatique lancée. "
            f"Suivez sa progression avec: virsh --connect {uri} console {req.vm_name}"
        )
    except Exception as exc:  # noqa: BLE001 - surface any failure to the job log
        job.status = "error"
        job.error = str(exc)
        job.append_log(f"ERREUR: {exc}")


def _run(cmd: list, job: Job | None = None) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if job:
        job.append_log(result.stdout)
        if result.stderr:
            job.append_log(result.stderr)
    if result.returncode != 0:
        raise RuntimeError(f"Commande échouée ({' '.join(cmd)}): {result.stderr or result.stdout}")


def render_answer_files(profile: dict, req: VMCreateRequest, answers_dir: Path, job: Job):
    """Write the answer file(s) for this install family and return
    (extra kernel args, extra cdrom paths) needed by virt-install."""
    family = profile["family"]
    password_hash = sha512_crypt.hash(req.password)
    base_url = f"{PUBLIC_BASE_URL}/answers/{job.id}"

    if family == "preseed":
        content = JINJA_ENV.get_template("preseed.cfg.j2").render(req=req, password_hash=password_hash)
        (answers_dir / "preseed.cfg").write_text(content)
        extra_args = [
            "auto=true",
            "priority=critical",
            f"preseed/url={base_url}/preseed.cfg",
            f"hostname={req.hostname}",
            "domain=",
        ]
        return extra_args, []

    if family == "kickstart":
        content = JINJA_ENV.get_template("kickstart.cfg.j2").render(req=req, password_hash=password_hash)
        (answers_dir / "ks.cfg").write_text(content)
        return [f"inst.ks={base_url}/ks.cfg"], []

    if family == "nocloud":
        user_data = JINJA_ENV.get_template("nocloud_user_data.yaml.j2").render(req=req, password_hash=password_hash)
        meta_data = JINJA_ENV.get_template("nocloud_meta_data.yaml.j2").render(req=req)
        (answers_dir / "user-data").write_text(user_data)
        (answers_dir / "meta-data").write_text(meta_data)
        return [f"autoinstall ds=nocloud-net;s={base_url}/"], []

    if family == "autounattend":
        content = JINJA_ENV.get_template("autounattend.xml.j2").render(req=req)
        (answers_dir / "autounattend.xml").write_text(content)
        iso_path = build_iso_from_dir(answers_dir)
        job.append_log(f"ISO autounattend générée: {iso_path}")
        return [], [str(iso_path)]

    raise ValueError(f"Famille d'installation inconnue: {family}")


def build_iso_from_dir(source_dir: Path) -> Path:
    iso_path = source_dir / "autounattend.iso"
    tool = shutil.which("genisoimage") or shutil.which("mkisofs") or shutil.which("xorrisofs")
    if not tool:
        raise RuntimeError(
            "genisoimage/mkisofs/xorrisofs introuvable: installez le paquet "
            "'genisoimage' pour générer l'ISO autounattend"
        )
    cmd = [tool, "-o", str(iso_path), "-J", "-R", str(source_dir)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Échec de génération de l'ISO autounattend: {result.stderr}")
    return iso_path


def build_virt_install_cmd(
    req: VMCreateRequest,
    profile: dict,
    iso_path: Path,
    disk_path: Path,
    extra_args: list,
    extra_cdroms: list,
    libvirt_uri: str,
) -> list:
    cmd = [
        "virt-install",
        "--connect", libvirt_uri,
        "--name", req.vm_name,
        "--memory", str(req.ram_mb),
        "--vcpus", str(req.vcpus),
        "--disk", f"path={disk_path},format=qcow2,bus=virtio",
        "--network", f"network={req.libvirt_network},model=virtio",
        "--graphics", "vnc",
        "--noautoconsole",
        "--os-variant", profile.get("os_variant", "generic"),
    ]

    if profile["family"] == "autounattend":
        cmd += ["--cdrom", str(iso_path)]
        for cdrom in extra_cdroms:
            cmd += ["--disk", f"path={cdrom},device=cdrom"]
        if req.virtio_iso_path:
            cmd += ["--disk", f"path={req.virtio_iso_path},device=cdrom"]
    else:
        cmd += ["--location", str(iso_path)]
        if extra_args:
            cmd += ["--extra-args", " ".join(extra_args)]

    return cmd
