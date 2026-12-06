from __future__ import annotations

"""Normalize curated background metadata paths and upload curated assets to Supabase Storage.

Normalizes Windows/absolute paths in `data/datasets/curated/background_metadata.json`
to POSIX paths relative to `backend/` (e.g. `data/datasets/curated/images/...`),
then uploads `background_metadata.json` and all referenced background images (and
masks, if present) to Supabase Storage under the `curated/` prefix.
"""

import json
import mimetypes
import sys
from pathlib import Path
from typing import Any

import httpx

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.datasets.background_metadata import BackgroundMetadataCatalog


def _to_relative_posix(raw_path: str | None) -> str | None:
    if not raw_path:
        return raw_path
    normalized = raw_path.replace("\\", "/")
    backend_posix = BACKEND_DIR.resolve().as_posix().rstrip("/") + "/"
    if normalized.lower().startswith(backend_posix.lower()):
        return normalized[len(backend_posix) :]
    marker = "/data/datasets/curated/"
    idx = normalized.lower().find(marker)
    if idx != -1:
        return normalized[idx + 1 :]
    return normalized


def _storage_object_path(rel_path: str) -> str:
    prefix = "data/datasets/curated/"
    if rel_path.startswith(prefix):
        return "curated/" + rel_path[len(prefix) :]
    return f"curated/{rel_path.lstrip('/')}"


def _upload_file(
    client: httpx.Client,
    *,
    supabase_url: str,
    service_role_key: str,
    bucket: str,
    object_path: str,
    file_path: Path,
) -> None:
    content_type, _ = mimetypes.guess_type(file_path.name)
    content_type = content_type or "application/octet-stream"
    url = f"{supabase_url}/storage/v1/object/{bucket}/{object_path}"
    headers = {
        "Authorization": f"Bearer {service_role_key}",
        "apikey": service_role_key,
        "Content-Type": content_type,
        "x-upsert": "true",
    }
    response = client.post(url, headers=headers, content=file_path.read_bytes())
    if response.status_code not in (200, 201):
        raise RuntimeError(
            f"Failed uploading {object_path} ({response.status_code}): {response.text}"
        )


def main() -> None:
    settings = get_settings()
    supabase_url = settings.resolved_supabase_url()
    service_role_key = settings.resolved_supabase_service_role_key()
    bucket = settings.supabase_storage_bucket

    curated_dir = settings.datasets_dir / "curated"
    metadata_path = curated_dir / "background_metadata.json"
    if not metadata_path.is_file():
        raise FileNotFoundError(f"Metadata file not found: {metadata_path}")

    raw: dict[str, Any] = json.loads(metadata_path.read_text(encoding="utf-8"))
    if "manifest_path" in raw:
        raw["manifest_path"] = _to_relative_posix(raw["manifest_path"])

    files_to_upload: dict[str, Path] = {}
    for entry in raw.get("entries", []):
        if "local_path" in entry and entry["local_path"]:
            rel_img = _to_relative_posix(entry["local_path"])
            entry["local_path"] = rel_img
            if rel_img:
                abs_img = (BACKEND_DIR / rel_img).resolve()
                if abs_img.is_file():
                    files_to_upload[_storage_object_path(rel_img)] = abs_img

        if "annotation_paths" in entry and isinstance(entry["annotation_paths"], list):
            entry["annotation_paths"] = [
                _to_relative_posix(p) for p in entry["annotation_paths"]
            ]

        mask_metrics = entry.get("mask_metrics") or {}
        if mask_metrics.get("mask_path"):
            rel_mask = _to_relative_posix(mask_metrics["mask_path"])
            mask_metrics["mask_path"] = rel_mask
            if rel_mask:
                abs_mask = (BACKEND_DIR / rel_mask).resolve()
                if abs_mask.is_file():
                    files_to_upload[_storage_object_path(rel_mask)] = abs_mask

    metadata_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    catalog = BackgroundMetadataCatalog.load(metadata_path)
    print(f"Normalized {len(catalog.entries)} entries in {metadata_path}")

    total = len(files_to_upload)
    print(f"Uploading {total} image/mask files to Supabase bucket '{bucket}'...")

    with httpx.Client(timeout=60.0) as client:
        for idx, (obj_path, local_file) in enumerate(sorted(files_to_upload.items()), start=1):
            _upload_file(
                client,
                supabase_url=supabase_url,
                service_role_key=service_role_key,
                bucket=bucket,
                object_path=obj_path,
                file_path=local_file,
            )
            if idx % 25 == 0 or idx == total:
                print(f"  Uploaded {idx}/{total}")

    print("Done! All curated assets are synced to Supabase Storage.")


if __name__ == "__main__":
    main()
