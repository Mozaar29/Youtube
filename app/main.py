import asyncio

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import ANSWERS_DIR, BASE_DIR
from .drivers.registry import get_driver
from .jobs import JOBS
from .models import NetworkConfig, VMCreateRequest
from .profiles import OS_PROFILES
from .targets import load_targets

app = FastAPI(title="VM Auto-Install")
app.mount("/answers", StaticFiles(directory=str(ANSWERS_DIR)), name="answers")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(
        request,
        "index.html",
        {"profiles": OS_PROFILES, "targets": load_targets(), "jobs": JOBS.all()},
    )


@app.post("/vms")
async def create_vm(
    profile: str = Form(...),
    target_id: str = Form(...),
    vm_name: str = Form(...),
    vcpus: int = Form(2),
    ram_mb: int = Form(2048),
    disk_gb: int = Form(20),
    hostname: str = Form(...),
    username: str = Form(...),
    password: str = Form(...),
    timezone: str = Form("Europe/Paris"),
    locale: str = Form("fr_FR.UTF-8"),
    keyboard_layout: str = Form("fr"),
    network_mode: str = Form("dhcp"),
    ip_address: str = Form(""),
    netmask: str = Form("255.255.255.0"),
    gateway: str = Form(""),
    dns: str = Form("8.8.8.8"),
    libvirt_network: str = Form("default"),
    windows_iso_path: str = Form(""),
    virtio_iso_path: str = Form(""),
):
    if profile not in OS_PROFILES:
        raise HTTPException(400, "Profil OS inconnu")

    targets = load_targets()
    target = targets.get(target_id)
    if not target:
        raise HTTPException(400, "Cible d'hébergement inconnue (vérifiez data/targets.json)")

    req = VMCreateRequest(
        profile=profile,
        target_id=target_id,
        vm_name=vm_name,
        vcpus=vcpus,
        ram_mb=ram_mb,
        disk_gb=disk_gb,
        hostname=hostname,
        username=username,
        password=password,
        timezone=timezone,
        locale=locale,
        keyboard_layout=keyboard_layout,
        network=NetworkConfig(
            mode=network_mode,
            ip_address=ip_address or None,
            netmask=netmask,
            gateway=gateway or None,
            dns=dns,
        ),
        libvirt_network=libvirt_network,
        windows_iso_path=windows_iso_path or None,
        virtio_iso_path=virtio_iso_path or None,
    )

    profile_def = OS_PROFILES[profile]
    driver = get_driver(target.type)
    job = JOBS.create(vm_name=req.vm_name, profile=req.profile)
    asyncio.create_task(driver.provision(target, req, profile_def, job))
    return RedirectResponse(url=f"/jobs/{job.id}", status_code=303)


@app.get("/jobs/{job_id}", response_class=HTMLResponse)
async def job_detail(request: Request, job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Job introuvable")
    return templates.TemplateResponse(request, "job.html", {"job": job})


@app.get("/api/jobs/{job_id}")
async def job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Job introuvable")
    return {"id": job.id, "status": job.status, "log": job.log, "error": job.error}
