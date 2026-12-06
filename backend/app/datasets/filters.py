from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional

from PIL import Image, UnidentifiedImageError

from app.datasets.schemas import (
    DatasetSourceName,
    FilterConfig,
    RejectedImageRecord,
    SuitabilityStatus,
)


def compute_sha256(path: Path) -> str:
    """Return the hex SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compute_dhash(image: Image.Image, hash_size: int = 8) -> str:
    """Compute a 64-bit difference hash (dhash) hex string using Pillow."""
    grayscale = image.convert("L").resize(
        (hash_size + 1, hash_size), Image.Resampling.LANCZOS
    )
    get_pixels = getattr(grayscale, "get_flattened_data", grayscale.getdata)
    pixels = list(get_pixels())
    bits = 0
    bit_index = 0
    stride = hash_size + 1
    for row in range(hash_size):
        row_offset = row * stride
        for col in range(hash_size):
            left = pixels[row_offset + col]
            right = pixels[row_offset + col + 1]
            if left > right:
                bits |= 1 << bit_index
            bit_index += 1
    return f"{bits:0{hash_size * hash_size // 4}x}"


def hamming_distance_hex(hash_a: str, hash_b: str) -> int:
    """Compute Hamming distance between two equal-length hex hashes."""
    return (int(hash_a, 16) ^ int(hash_b, 16)).bit_count()


def inspect_image_file(
    path: Path,
    source_dataset: DatasetSourceName,
    relative_path: str,
    config: FilterConfig,
) -> tuple[Optional[tuple[int, int, str, str, str]], Optional[RejectedImageRecord]]:
    """Validate format, integrity, and minimum resolution for a candidate image.

    Returns ((width, height, fmt, sha256, dhash), None) on success,
    or (None, RejectedImageRecord) on rejection.
    """
    ext = path.suffix.lower()
    if ext not in config.supported_extensions:
        return None, RejectedImageRecord(
            source_dataset=source_dataset,
            original_filename=path.name,
            relative_path=relative_path,
            reason="unsupported_format",
            detail=f"Unsupported extension '{ext}'.",
        )

    try:
        with Image.open(path) as img:
            img.verify()
        with Image.open(path) as img:
            img.load()
            width, height = img.size
            fmt = (img.format or ext.lstrip(".")).upper()
            dhash = compute_dhash(img)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        return None, RejectedImageRecord(
            source_dataset=source_dataset,
            original_filename=path.name,
            relative_path=relative_path,
            reason="corrupt_image",
            detail=str(exc),
        )

    if width < config.min_width or height < config.min_height:
        return None, RejectedImageRecord(
            source_dataset=source_dataset,
            original_filename=path.name,
            relative_path=relative_path,
            reason="below_min_resolution",
            width=width,
            height=height,
            detail=(
                f"Resolution {width}x{height} is below minimum "
                f"{config.min_width}x{config.min_height}."
            ),
        )

    sha256 = compute_sha256(path)
    return (width, height, fmt, sha256, dhash), None


def assess_suitability(
    *,
    has_annotations: bool,
    original_labels: dict[str, object],
) -> tuple[SuitabilityStatus, str]:
    """Assess aerial flood suitability without relying solely on variance or aspect ratio.

    Always requires manual human visual review before compositing approval.
    """
    if has_annotations or original_labels:
        return (
            "annotation_backed_review_required",
            "Original dataset annotations/labels preserved; manual visual review still "
            "required before object compositing.",
        )
    return (
        "unverified_manual_review_required",
        "No image-level annotation matched; manual visual review required to confirm "
        "aerial flood background suitability.",
    )
