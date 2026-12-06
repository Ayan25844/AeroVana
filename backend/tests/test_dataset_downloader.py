from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import zipfile

import httpx
from PIL import Image, ImageDraw

from app.datasets.pipeline import DatasetCurationPipeline
from app.datasets.schemas import FilterConfig
from app.datasets.sources import AIFloodSenseSource, FloodNetSource


def _make_png_bytes(width: int, height: int, color: tuple[int, int, int], stripe: bool = False) -> bytes:
    img = Image.new("RGB", (width, height), color=color)
    if stripe:
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, height // 3, width, 2 * height // 3], fill=(40, 90, 140))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _build_synthetic_zip() -> tuple[bytes, str]:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # 1. Valid image 1
        img1 = _make_png_bytes(800, 600, (60, 100, 80), stripe=True)
        zf.writestr("train/images/scene_001.png", img1)
        # Matching mask annotation
        zf.writestr("train/masks/scene_001_mask.png", _make_png_bytes(800, 600, (0, 0, 255)))
        # 2. Exact duplicate of scene_001
        zf.writestr("train/images/scene_001_copy.png", img1)
        # 3. Near-duplicate of scene_001 (slightly different color, same structure)
        img_near = _make_png_bytes(800, 600, (62, 102, 82), stripe=True)
        zf.writestr("train/images/scene_002_near.png", img_near)
        # 4. Below minimum resolution (320x240)
        zf.writestr("train/images/too_small.png", _make_png_bytes(320, 240, (90, 90, 90)))
        # 5. Corrupt image
        zf.writestr("train/images/corrupt.png", b"not-a-valid-png")
        # 6. Annotation metadata file
        zf.writestr("annotations.json", json.dumps({"scene_001": {"flooded": True}}))
    raw = buf.getvalue()
    return raw, hashlib.sha256(raw).hexdigest()


def test_aifloodsense_unauthenticated_download_and_curation(tmp_path: Path) -> None:
    zip_bytes, zip_sha256 = _build_synthetic_zip()

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/datasets/4p4rcg8jz4?version=1"):
            return httpx.Response(
                200,
                json={
                    "id": "4p4rcg8jz4",
                    "name": "AIFloodSense",
                    "data_licence": {
                        "short_name": "CC BY 4.0",
                        "full_name": "Creative Commons Attribution 4.0 International",
                        "url": "http://creativecommons.org/licenses/by/4.0",
                    },
                },
            )
        if "/files?folder_id=root&version=1" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "filename": "AIFloodSense.zip",
                        "id": "file-1",
                        "content_details": {
                            "sha256_hash": zip_sha256,
                            "size": len(zip_bytes),
                            "download_url": "https://data.mendeley.com/public-files/mock/AIFloodSense.zip",
                        },
                    }
                ],
            )
        if url == "https://data.mendeley.com/public-files/mock/AIFloodSense.zip":
            return httpx.Response(200, content=zip_bytes)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    pipeline = DatasetCurationPipeline(
        datasets_dir=tmp_path / "datasets",
        filter_config=FilterConfig(min_width=640, min_height=480, limit=100),
        source_factories={"aifloodsense": lambda: AIFloodSenseSource(http_client=client)},
    )

    manifest = pipeline.run(sources=["aifloodsense"], delete_archives_after_validation=False)

    # Archive kept when delete_archives_after_validation=False
    assert (tmp_path / "datasets" / "raw" / "aifloodsense" / "AIFloodSense.zip").is_file()

    # scene_001 and scene_002_near curated; scene_001_copy, too_small, corrupt rejected
    assert manifest.curated_count == 2
    assert manifest.rejected_count == 3
    assert manifest.near_duplicate_flagged_count == 1

    reasons = {r.original_filename: r for r in manifest.rejected}
    assert reasons["scene_001_copy.png"].reason == "exact_duplicate"
    assert reasons["too_small.png"].reason == "below_min_resolution"
    assert (reasons["too_small.png"].width, reasons["too_small.png"].height) == (320, 240)
    assert reasons["corrupt.png"].reason == "corrupt_image"

    # Near-duplicate flagged, not discarded, and never auto-approved for compositing
    near_entry = next(e for e in manifest.entries if e.original_filename == "scene_002_near.png")
    assert near_entry.near_duplicate_of == "aifloodsense_0001"
    for entry in manifest.entries:
        assert entry.human_review_status == "unreviewed"
        assert entry.compositing_approved is False
        assert entry.object_check.status == "pending"
        assert entry.licence_name == "CC BY 4.0"

    # Original annotations preserved
    first_entry = manifest.entries[0]
    assert len(first_entry.annotation_paths) >= 1
    assert all(Path(p).is_file() for p in first_entry.annotation_paths)

    # Paginated contact sheets & manifest created
    assert len(manifest.contact_sheets) == 1
    assert Path(manifest.contact_sheets[0]).is_file()
    assert pipeline.manifest_path.is_file()


def test_paginated_contact_sheets_and_archive_cleanup(tmp_path: Path) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for idx in range(25):
            # Vary RGB enough to avoid exact duplicates
            img = _make_png_bytes(640, 480, (idx * 9 % 255, 120, 80))
            zf.writestr(f"img_{idx:03d}.png", img)
    zip_bytes = buf.getvalue()
    zip_sha = hashlib.sha256(zip_bytes).hexdigest()

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "version=1" in url and "/files" not in url:
            return httpx.Response(200, json={"data_licence": {"short_name": "CC BY 4.0"}})
        if "/files" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "filename": "AIFloodSense.zip",
                        "content_details": {
                            "sha256_hash": zip_sha,
                            "download_url": "https://data.mendeley.com/public-files/mock/AIFloodSense.zip",
                        },
                    }
                ],
            )
        return httpx.Response(200, content=zip_bytes)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    pipeline = DatasetCurationPipeline(
        datasets_dir=tmp_path / "datasets",
        filter_config=FilterConfig(min_width=640, min_height=480, limit=100),
        source_factories={"aifloodsense": lambda: AIFloodSenseSource(http_client=client)},
    )
    manifest = pipeline.run(sources=["aifloodsense"], delete_archives_after_validation=True)

    # 25 images with 20 per page -> 2 contact sheet pages
    assert manifest.curated_count == 25
    assert len(manifest.contact_sheets) == 2
    for sheet in manifest.contact_sheets:
        assert Path(sheet).is_file()

    # Archive deleted only after validation succeeded
    assert not (tmp_path / "datasets" / "raw" / "aifloodsense" / "AIFloodSense.zip").exists()


def test_floodnet_dropbox_link_resolution() -> None:
    readme_text = (
        "Download dataset from [Dropbox](https://www.dropbox.com/s/abc123/FloodNet.zip?dl=0)"
    )
    client = httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, text=readme_text))
    )
    source = FloodNetSource(http_client=client)
    links = source.resolve_dropbox_links(client)
    assert links == ["https://www.dropbox.com/s/abc123/FloodNet.zip?dl=1"]
