from pathlib import Path

from passlib.hash import sha512_crypt

from .. import provisioner
from ..jobs import Job
from ..models import VMCreateRequest
from ..proxmox_client import ProxmoxClient
from ..targets import HypervisorTarget
from .base import HypervisorDriver


class ProxmoxDriver(HypervisorDriver):
    """Provisions VMs on a remote Proxmox VE node via its REST API (token auth).

    Linux profiles are deployed from a ready-made cloud image + Proxmox's
    native cloud-init support (no installer boot/preseed injection needed –
    that requires extracting kernel/initrd from the ISO, which Proxmox's API
    does not support directly). Windows is deployed from the install ISO
    plus a generated autounattend.xml CD-ROM, which Windows Setup picks up
    natively without any kernel command-line trick.

    Requires Proxmox VE >= 8.1 for the disk-image "import" content type used
    to bring in cloud images without shell/SSH access.
    """

    async def provision(self, target: HypervisorTarget, req: VMCreateRequest, profile: dict, job: Job) -> None:
        client = ProxmoxClient(
            host=target.proxmox_host,
            token_id=target.proxmox_token_id,
            token_secret=target.proxmox_token_secret,
            port=target.proxmox_port,
            verify_ssl=target.proxmox_verify_ssl,
        )
        try:
            job.status = "preparing"
            vmid = await client.next_vmid()
            job.append_log(f"VMID Proxmox attribué: {vmid}")

            if profile["family"] == "autounattend":
                await self._provision_windows(client, target, req, profile, job, vmid)
            else:
                await self._provision_linux_cloudinit(client, target, req, profile, job, vmid)

            job.status = "installing"
            await client.start_vm(target.proxmox_node, vmid)
            job.status = "running"
            job.append_log(f"VM {vmid} démarrée sur Proxmox (node {target.proxmox_node}).")
        finally:
            await client.aclose()

    async def _provision_linux_cloudinit(
        self, client: ProxmoxClient, target: HypervisorTarget, req: VMCreateRequest, profile: dict, job: Job, vmid: int
    ) -> None:
        node = target.proxmox_node
        disk_storage = target.proxmox_disk_storage
        cloud_image_url = profile.get("cloud_image_url")
        if not cloud_image_url:
            raise ValueError(f"Le profil '{req.profile}' n'a pas d'image cloud définie pour Proxmox")

        job.status = "downloading_iso"
        filename = cloud_image_url.rsplit("/", 1)[-1]
        job.append_log(f"Demande à Proxmox d'importer l'image cloud dans '{disk_storage}'...")
        upid = await client.download_url(node, disk_storage, cloud_image_url, filename, content="import")
        await client.wait_task(node, upid, progress_cb=job.append_log)
        job.append_log("Image cloud importée.")

        job.status = "creating_disk"
        await client.create_vm(
            node,
            vmid,
            {
                "name": req.vm_name,
                "memory": req.ram_mb,
                "cores": req.vcpus,
                "net0": f"virtio,bridge={target.proxmox_bridge}",
                "ostype": "l26",
                "scsihw": "virtio-scsi-pci",
            },
        )
        await client.set_config(node, vmid, {"scsi0": f"{disk_storage}:0,import-from={disk_storage}:import/{filename}"})
        await client.resize_disk(node, vmid, "scsi0", f"{req.disk_gb}G")
        job.append_log("Disque importé et redimensionné.")

        cloudinit_params: dict = {
            "ide2": f"{disk_storage}:cloudinit",
            "boot": "order=scsi0",
            "hostname": req.hostname,
        }

        if target.proxmox_snippets_storage:
            password_hash = sha512_crypt.hash(req.password)
            content = provisioner.JINJA_ENV.get_template("nocloud_user_data.yaml.j2").render(
                req=req, password_hash=password_hash
            )
            snippet_name = f"{vmid}-user-data.yaml"
            await client.upload_file(node, target.proxmox_snippets_storage, snippet_name, content.encode(), content="snippets")
            cloudinit_params["cicustom"] = f"user={target.proxmox_snippets_storage}:snippets/{snippet_name}"
            job.append_log("Snippet cloud-init personnalisé téléversé (locale/clavier/fuseau horaire inclus).")
        else:
            cloudinit_params["ciuser"] = req.username
            cloudinit_params["cipassword"] = req.password
            cloudinit_params["nameserver"] = req.network.dns
            job.append_log(
                "Aucun stockage 'snippets' configuré pour cette cible: locale/clavier/fuseau horaire ne "
                "seront pas appliqués (seuls utilisateur/mot de passe/réseau le seront). Configurez "
                "'proxmox_snippets_storage' dans targets.json pour lever cette limite."
            )

        cloudinit_params["ipconfig0"] = (
            f"ip={req.network.ip_address}/24,gw={req.network.gateway}"
            if req.network.mode == "static"
            else "ip=dhcp"
        )

        await client.set_config(node, vmid, cloudinit_params)
        job.append_log("Configuration cloud-init appliquée.")

    async def _provision_windows(
        self, client: ProxmoxClient, target: HypervisorTarget, req: VMCreateRequest, profile: dict, job: Job, vmid: int
    ) -> None:
        node = target.proxmox_node
        iso_storage = target.proxmox_iso_storage
        disk_storage = target.proxmox_disk_storage

        if not req.windows_iso_path:
            raise ValueError("Le profil Windows nécessite un chemin local vers l'ISO Windows")
        win_iso = Path(req.windows_iso_path)
        if not win_iso.exists():
            raise FileNotFoundError(f"ISO introuvable: {win_iso}")

        job.status = "preparing"
        answers_dir = provisioner.ANSWERS_DIR / job.id
        answers_dir.mkdir(parents=True, exist_ok=True)
        autounattend_xml = provisioner.JINJA_ENV.get_template("autounattend.xml.j2").render(req=req)
        (answers_dir / "autounattend.xml").write_text(autounattend_xml)
        answer_iso = provisioner.build_iso_from_dir(answers_dir)

        job.status = "downloading_iso"
        job.append_log(f"Upload de l'ISO Windows ({win_iso.name}) vers Proxmox, cela peut prendre du temps...")
        await client.upload_file(node, iso_storage, win_iso.name, win_iso.read_bytes(), content="iso")
        job.append_log("Upload de l'ISO autounattend...")
        await client.upload_file(node, iso_storage, answer_iso.name, answer_iso.read_bytes(), content="iso")

        job.status = "creating_disk"
        await client.create_vm(
            node,
            vmid,
            {
                "name": req.vm_name,
                "memory": req.ram_mb,
                "cores": req.vcpus,
                "net0": f"virtio,bridge={target.proxmox_bridge}",
                "ostype": profile.get("os_variant", "win10"),
                "scsihw": "virtio-scsi-pci",
                "scsi0": f"{disk_storage}:{req.disk_gb}",
                "ide0": f"{iso_storage}:iso/{win_iso.name},media=cdrom",
                "ide1": f"{iso_storage}:iso/{answer_iso.name},media=cdrom",
                "boot": "order=ide0;scsi0",
            },
        )

        if req.virtio_iso_path:
            virtio_iso = Path(req.virtio_iso_path)
            if not virtio_iso.exists():
                raise FileNotFoundError(f"ISO VirtIO introuvable: {virtio_iso}")
            job.append_log("Upload de l'ISO pilotes VirtIO...")
            await client.upload_file(node, iso_storage, virtio_iso.name, virtio_iso.read_bytes(), content="iso")
            await client.set_config(node, vmid, {"ide2": f"{iso_storage}:iso/{virtio_iso.name},media=cdrom"})

        job.append_log("VM Windows créée avec ISO d'installation + autounattend.")
