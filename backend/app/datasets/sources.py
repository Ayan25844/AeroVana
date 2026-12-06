from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
from typing import Any, Optional
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
import zipfile

import httpx

from app.datasets.schemas import DatasetSourceName


MENDELEY_PUBLIC_API_BASE = "https://data.mendeley.com/public-api"
AIFLOODSENSE_DATASET_ID = "4p4rcg8jz4"
AIFLOODSENSE_VERSION = 1

FLOODNET_README_RAW_URL = (
    "https://raw.githubusercontent.com/BinaLab/FloodNet-Supervised_v1.0/main/README.md"
)


class DatasetDownloadError(RuntimeError):
    """Raised when an official dataset source cannot be queried or downloaded."""


@dataclass(frozen=True)
class DownloadedArchive:
    """Represents a downloaded dataset archive and its source metadata."""

    source: DatasetSourceName
    archive_path: Path
    licence_name: str
    licence_url: Optional[str]
    expected_sha256: Optional[str] = None
    metadata: dict[str, Any] | None = None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_extract_zip(archive_path: Path, destination_dir: Path) -> list[Path]:
    """Safely extract a zip archive into destination_dir, preventing zip-slip."""
    destination_dir.mkdir(parents=True, exist_ok=True)
    root = destination_dir.resolve()
    extracted_files: list[Path] = []

    with zipfile.ZipFile(archive_path, "r") as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            target = (root / member.filename).resolve()
            if root not in target.parents and target != root:
                raise DatasetDownloadError(
                    f"Unsafe path in archive '{archive_path.name}': {member.filename}"
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member, "r") as src, target.open("wb") as dst:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    dst.write(chunk)
            extracted_files.append(target)

    return extracted_files


def _stream_download(
    client: httpx.Client,
    url: str,
    destination: Path,
    expected_sha256: Optional[str] = None,
) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destination.with_suffix(destination.suffix + ".part")

    with client.stream("GET", url, follow_redirects=True) as response:
        if response.status_code != 200:
            raise DatasetDownloadError(
                f"Download failed from '{url}' (HTTP {response.status_code})."
            )
        with tmp_path.open("wb") as handle:
            for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)

    if expected_sha256:
        actual = _sha256_file(tmp_path)
        if actual.lower() != expected_sha256.lower():
            tmp_path.unlink(missing_ok=True)
            raise DatasetDownloadError(
                f"SHA-256 mismatch for '{destination.name}': "
                f"expected {expected_sha256}, got {actual}."
            )

    tmp_path.replace(destination)
    return destination


class AIFloodSenseSource:
    """Official Mendeley Data public-API downloader for AIFloodSense."""

    name: DatasetSourceName = "aifloodsense"

    def __init__(
        self,
        dataset_id: str = AIFLOODSENSE_DATASET_ID,
        version: int = AIFLOODSENSE_VERSION,
        http_client: httpx.Client | None = None,
    ):
        self.dataset_id = dataset_id
        self.version = version
        self._http_client = http_client

    def _get_client(self) -> tuple[httpx.Client, bool]:
        if self._http_client is not None:
            return self._http_client, False
        return httpx.Client(timeout=120.0), True

    def fetch_metadata(self, client: httpx.Client) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        meta_url = f"{MENDELEY_PUBLIC_API_BASE}/datasets/{self.dataset_id}?version={self.version}"
        meta_resp = client.get(meta_url, headers={"Accept": "application/json"}, follow_redirects=True)
        if meta_resp.status_code != 200:
            raise DatasetDownloadError(
                f"Failed to fetch AIFloodSense metadata from '{meta_url}' "
                f"(HTTP {meta_resp.status_code})."
            )
        metadata = meta_resp.json()

        files_url = (
            f"{MENDELEY_PUBLIC_API_BASE}/datasets/{self.dataset_id}/files"
            f"?folder_id=root&version={self.version}"
        )
        files_resp = client.get(
            files_url, headers={"Accept": "application/json"}, follow_redirects=True
        )
        if files_resp.status_code != 200:
            raise DatasetDownloadError(
                f"Failed to list AIFloodSense files from '{files_url}' "
                f"(HTTP {files_resp.status_code})."
            )
        files = files_resp.json()
        if not isinstance(files, list) or not files:
            raise DatasetDownloadError("No files returned by Mendeley Data public API.")
        return metadata, files

    def download(self, raw_dir: Path) -> list[DownloadedArchive]:
        client, should_close = self._get_client()
        try:
            metadata, files = self.fetch_metadata(client)
            licence = metadata.get("data_licence") or {}
            licence_name = (
                licence.get("short_name")
                or licence.get("full_name")
                or "Creative Commons Attribution 4.0 International"
            )
            licence_url = licence.get("url")

            archives: list[DownloadedArchive] = []
            for file_entry in files:
                filename = file_entry.get("filename") or f"{file_entry.get('id', 'aifloodsense')}.zip"
                content_details = file_entry.get("content_details") or {}
                download_url = content_details.get("download_url")
                if not download_url:
                    raise DatasetDownloadError(
                        f"Missing download_url for Mendeley file '{filename}'."
                    )
                expected_sha256 = content_details.get("sha256_hash")
                target_path = raw_dir / self.name / filename

                if target_path.is_file() and expected_sha256:
                    if _sha256_file(target_path).lower() == expected_sha256.lower():
                        archives.append(
                            DownloadedArchive(
                                source=self.name,
                                archive_path=target_path,
                                licence_name=licence_name,
                                licence_url=licence_url,
                                expected_sha256=expected_sha256,
                                metadata=metadata,
                            )
                        )
                        continue

                _stream_download(client, download_url, target_path, expected_sha256=expected_sha256)
                archives.append(
                    DownloadedArchive(
                        source=self.name,
                        archive_path=target_path,
                        licence_name=licence_name,
                        licence_url=licence_url,
                        expected_sha256=expected_sha256,
                        metadata=metadata,
                    )
                )
            return archives
        finally:
            if should_close:
                client.close()


def _to_dropbox_direct_url(share_url: str) -> str:
    parsed = urlparse(share_url)
    query = parse_qs(parsed.query)
    query["dl"] = ["1"]
    new_query = urlencode(query, doseq=True)
    return urlunparse(parsed._replace(query=new_query))


class FloodNetSource:
    """Optional second source: official FloodNet-Supervised_v1.0 GitHub/Dropbox downloader."""

    name: DatasetSourceName = "floodnet"
    licence_name = "CDLA-Permissive-1.0"
    licence_url = "https://cdla.dev/permissive-1-0/"

    def __init__(
        self,
        readme_url: str = FLOODNET_README_RAW_URL,
        http_client: httpx.Client | None = None,
    ):
        self.readme_url = readme_url
        self._http_client = http_client

    def _get_client(self) -> tuple[httpx.Client, bool]:
        if self._http_client is not None:
            return self._http_client, False
        return httpx.Client(timeout=300.0), True

    def resolve_dropbox_links(self, client: httpx.Client) -> list[str]:
        resp = client.get(self.readme_url, follow_redirects=True)
        if resp.status_code != 200:
            raise DatasetDownloadError(
                f"Failed to fetch FloodNet README from '{self.readme_url}' (HTTP {resp.status_code})."
            )
        links = re.findall(r"https://www\.dropbox\.com/[^\s\)\"'>]+", resp.text)
        if not links:
            raise DatasetDownloadError(
                "No official Dropbox download links found in FloodNet README."
            )
        # Preserve order while deduplicating
        seen: set[str] = set()
        direct_urls: list[str] = []
        for link in links:
            direct = _to_dropbox_direct_url(link)
            if direct not in seen:
                seen.add(direct)
                direct_urls.append(direct)
        return direct_urls

    def download(self, raw_dir: Path) -> list[DownloadedArchive]:
        client, should_close = self._get_client()
        try:
            urls = self.resolve_dropbox_links(client)
            archives: list[DownloadedArchive] = []
            for idx, url in enumerate(urls, start=1):
                filename = f"floodnet_archive_{idx}.zip"
                target_path = raw_dir / self.name / filename
                if not target_path.is_file():
                    _stream_download(client, url, target_path)
                archives.append(
                    DownloadedArchive(
                        source=self.name,
                        archive_path=target_path,
                        licence_name=self.licence_name,
                        licence_url=self.licence_url,
                        expected_sha256=None,
                        metadata={"readme_url": self.readme_url, "download_url": url},
                    )
                )
            return archives
        finally:
            if should_close:
                client.close()
