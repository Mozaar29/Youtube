import asyncio
from typing import Any, Callable, Optional

import httpx


class ProxmoxAPIError(RuntimeError):
    pass


class ProxmoxClient:
    """Thin async wrapper around the Proxmox VE REST API, authenticated via API token."""

    def __init__(self, host: str, token_id: str, token_secret: str, port: int = 8006, verify_ssl: bool = True):
        self._client = httpx.AsyncClient(
            base_url=f"https://{host}:{port}/api2/json",
            headers={"Authorization": f"PVEAPIToken={token_id}={token_secret}"},
            verify=verify_ssl,
            timeout=120.0,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs) -> Any:
        response = await self._client.request(method, path, **kwargs)
        if response.status_code >= 400:
            raise ProxmoxAPIError(f"{method} {path} -> HTTP {response.status_code}: {response.text}")
        return response.json().get("data")

    async def next_vmid(self) -> int:
        return int(await self._request("GET", "/cluster/nextid"))

    async def download_url(self, node: str, storage: str, url: str, filename: str, content: str = "iso") -> str:
        """Ask the Proxmox node itself to fetch `url` into `storage`. Returns a task UPID."""
        return await self._request(
            "POST",
            f"/nodes/{node}/storage/{storage}/download-url",
            data={"content": content, "filename": filename, "url": url},
        )

    async def upload_file(self, node: str, storage: str, filename: str, data: bytes, content: str = "iso") -> None:
        files = {"filename": (filename, data)}
        await self._request(
            "POST",
            f"/nodes/{node}/storage/{storage}/upload",
            data={"content": content},
            files=files,
        )

    async def create_vm(self, node: str, vmid: int, params: dict) -> str:
        return await self._request("POST", f"/nodes/{node}/qemu", data={"vmid": vmid, **params})

    async def set_config(self, node: str, vmid: int, params: dict) -> Optional[str]:
        return await self._request("PUT", f"/nodes/{node}/qemu/{vmid}/config", data=params)

    async def resize_disk(self, node: str, vmid: int, disk: str, size: str) -> str:
        return await self._request("PUT", f"/nodes/{node}/qemu/{vmid}/resize", data={"disk": disk, "size": size})

    async def start_vm(self, node: str, vmid: int) -> str:
        return await self._request("POST", f"/nodes/{node}/qemu/{vmid}/status/start")

    async def wait_task(
        self,
        node: str,
        upid: str,
        progress_cb: Optional[Callable[[str], None]] = None,
        timeout: float = 1800.0,
        poll_interval: float = 2.0,
    ) -> None:
        elapsed = 0.0
        while elapsed < timeout:
            status = await self._request("GET", f"/nodes/{node}/tasks/{upid}/status")
            if status.get("status") == "stopped":
                if status.get("exitstatus") != "OK":
                    raise ProxmoxAPIError(f"Tâche Proxmox échouée ({upid}): {status}")
                return
            if progress_cb:
                progress_cb(f"Tâche Proxmox en cours ({upid})...")
            await asyncio.sleep(poll_interval)
            elapsed += poll_interval
        raise ProxmoxAPIError(f"Timeout en attendant la tâche Proxmox {upid}")
