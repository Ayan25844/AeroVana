from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

import httpx
from PIL import Image

from app.core.config import get_settings


class ImageStorageError(RuntimeError):
    """Raised when uploading to or downloading from Supabase Storage fails."""


@dataclass(frozen=True)
class StoredImage:
    """Result of rendering and persisting a scene PNG to Supabase Storage."""

    local_path: Path
    public_url: str
    object_path: str


def is_supabase_storage_url(url: str | None) -> bool:
    """Return True when a URL points to a Supabase Storage public or object endpoint."""
    if not url:
        return False
    return "/storage/v1/object/" in url


class ImageStorage:
    """Manages local PNG storage (development) and Supabase Storage persistence (production)."""

    def __init__(
        self,
        generated_dir: Path | None = None,
        supabase_url: str | None = None,
        service_role_key: str | None = None,
        bucket: str | None = None,
        http_client: httpx.Client | None = None,
        mode: Literal["local", "supabase"] | None = None,
        public_base_url: str | None = None,
    ):
        settings = get_settings()
        self.mode: Literal["local", "supabase"] = mode or settings.storage_backend
        self.generated_dir = generated_dir or settings.generated_dir
        self.public_base_url = (
            public_base_url or settings.aerovana_public_base_url or "http://localhost:8000"
        ).strip().rstrip("/")
        if self.mode == "supabase":
            self._supabase_url = (
                supabase_url.rstrip("/") if supabase_url else settings.supabase_url
            )
            self._service_role_key = service_role_key or settings.supabase_service_role_key
        else:
            self._supabase_url = supabase_url.rstrip("/") if supabase_url else None
            self._service_role_key = service_role_key
        self.bucket = (bucket or settings.supabase_storage_bucket or "aerovana-scenes").strip()
        self._http_client = http_client
        self.generated_dir.mkdir(parents=True, exist_ok=True)

    @property
    def supabase_url(self) -> str:
        if not self._supabase_url or not self._supabase_url.strip():
            raise ImageStorageError(
                "SUPABASE_URL is not set. Configure your Supabase project URL in the backend environment."
            )
        url = self._supabase_url.strip().rstrip("/")
        for suffix in ("/rest/v1", "/storage/v1"):
            if url.endswith(suffix):
                url = url[: -len(suffix)]
        return url.rstrip("/")

    @property
    def service_role_key(self) -> str:
        if not self._service_role_key or not self._service_role_key.strip():
            raise ImageStorageError(
                "SUPABASE_SERVICE_ROLE_KEY is not set. Configure it in the backend environment."
            )
        return self._service_role_key.strip()

    def image_path_for_task(self, task_id: str) -> Path:
        return self.generated_dir / f"{task_id}.png"

    def object_path_for_task(self, task_id: str) -> str:
        return f"{task_id}.png"

    def local_public_url_for_task(self, task_id: str) -> str:
        return f"{self.public_base_url}/generated/{self.object_path_for_task(task_id)}"

    def public_url_for_object(self, object_path: str) -> str:
        clean_object = object_path.lstrip("/")
        return f"{self.supabase_url}/storage/v1/object/public/{self.bucket}/{clean_object}"

    def upload_endpoint_for_object(self, object_path: str) -> str:
        clean_object = object_path.lstrip("/")
        return f"{self.supabase_url}/storage/v1/object/{self.bucket}/{clean_object}"

    def _get_client(self) -> tuple[httpx.Client, bool]:
        if self._http_client is not None:
            return self._http_client, False
        return httpx.Client(timeout=30.0), True

    def upload_file(self, task_id: str, local_path: Path, *, upsert: bool = True) -> StoredImage:
        """Upload an existing local PNG file to Supabase Storage."""
        if not local_path.is_file():
            raise ImageStorageError(f"Local PNG not found for upload: {local_path}")

        object_path = self.object_path_for_task(task_id)
        endpoint = self.upload_endpoint_for_object(object_path)
        headers = {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
            "Content-Type": "image/png",
        }
        if upsert:
            headers["x-upsert"] = "true"

        payload = local_path.read_bytes()
        client, should_close = self._get_client()
        try:
            response = client.post(endpoint, content=payload, headers=headers)
            if response.status_code not in (200, 201):
                raise ImageStorageError(
                    f"Supabase Storage upload failed for '{object_path}' "
                    f"(HTTP {response.status_code}): {response.text}"
                )
        except httpx.HTTPError as exc:
            raise ImageStorageError(
                f"Supabase Storage upload error for '{object_path}': {exc}"
            ) from exc
        finally:
            if should_close:
                client.close()

        return StoredImage(
            local_path=local_path,
            public_url=self.public_url_for_object(object_path),
            object_path=object_path,
        )

    def save_image(self, task_id: str, image: Image.Image) -> StoredImage:
        """Write PNG locally, and upload to Supabase Storage when running in supabase mode."""
        local_path = self.image_path_for_task(task_id)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(local_path, format="PNG")
        if self.mode == "local":
            object_path = self.object_path_for_task(task_id)
            return StoredImage(
                local_path=local_path,
                public_url=self.local_public_url_for_task(task_id),
                object_path=object_path,
            )
        return self.upload_file(task_id, local_path, upsert=True)

    def object_exists(self, object_path: str) -> bool:
        """Check whether the public object URL responds with HTTP 200."""
        url = self.public_url_for_object(object_path)
        client, should_close = self._get_client()
        try:
            response = client.head(url, follow_redirects=True)
            if response.status_code == 405:
                response = client.get(url, follow_redirects=True)
            return response.status_code == 200
        except httpx.HTTPError:
            return False
        finally:
            if should_close:
                client.close()

    def download_to_cache(self, task_id: str, image_url: str) -> Path:
        """Download a remote PNG into AEROVANA_GENERATED_DIR if not already cached."""
        target = self.image_path_for_task(task_id)
        if target.is_file():
            return target

        target.parent.mkdir(parents=True, exist_ok=True)
        client, should_close = self._get_client()
        try:
            response = client.get(image_url, follow_redirects=True)
            if response.status_code != 200:
                raise ImageStorageError(
                    f"Failed to download image for '{task_id}' from '{image_url}' "
                    f"(HTTP {response.status_code})."
                )
            tmp_target = target.with_suffix(".png.tmp")
            tmp_target.write_bytes(response.content)
            tmp_target.replace(target)
        except httpx.HTTPError as exc:
            raise ImageStorageError(
                f"HTTP error downloading image for '{task_id}' from '{image_url}': {exc}"
            ) from exc
        finally:
            if should_close:
                client.close()

        return target
