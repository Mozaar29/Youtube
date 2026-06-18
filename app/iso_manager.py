from pathlib import Path
from typing import Callable, Optional

import httpx

from .config import ISO_DIR
from .profiles import OS_PROFILES


async def ensure_iso(
    profile_key: str,
    progress_cb: Optional[Callable[[str], None]] = None,
    manual_path: Optional[str] = None,
) -> Path:
    """Return a local path to the install ISO, downloading and caching it if needed."""
    if manual_path:
        path = Path(manual_path)
        if not path.exists():
            raise FileNotFoundError(f"ISO introuvable: {manual_path}")
        return path

    profile = OS_PROFILES[profile_key]
    iso_url = profile.get("iso_url")
    if not iso_url:
        raise ValueError(
            f"Le profil '{profile_key}' nécessite un chemin ISO fourni manuellement"
        )

    filename = iso_url.rsplit("/", 1)[-1]
    dest = ISO_DIR / filename
    if dest.exists():
        if progress_cb:
            progress_cb(f"ISO déjà en cache: {dest.name}")
        return dest

    tmp_dest = dest.with_suffix(dest.suffix + ".part")
    if progress_cb:
        progress_cb(f"Téléchargement de {iso_url} ...")

    async with httpx.AsyncClient(follow_redirects=True, timeout=None) as client:
        async with client.stream("GET", iso_url) as response:
            response.raise_for_status()
            total = int(response.headers.get("content-length", 0))
            downloaded = 0
            last_reported_pct = -1
            with open(tmp_dest, "wb") as f:
                async for chunk in response.aiter_bytes(chunk_size=1024 * 1024):
                    f.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb and total:
                        pct = downloaded * 100 // total
                        if pct != last_reported_pct:
                            progress_cb(f"Téléchargement ISO: {pct}%")
                            last_reported_pct = pct

    tmp_dest.rename(dest)
    if progress_cb:
        progress_cb(f"ISO téléchargée: {dest.name}")
    return dest
