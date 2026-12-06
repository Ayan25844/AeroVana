from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import shutil
from typing import Any, Callable, Optional

from app.core.config import get_settings
from app.datasets.contact_sheet import generate_paginated_contact_sheets
from app.datasets.filters import (
    assess_suitability,
    hamming_distance_hex,
    inspect_image_file,
)
from app.datasets.schemas import (
    DatasetManifest,
    DatasetManifestEntry,
    DatasetSourceName,
    FilterConfig,
    RejectedImageRecord,
)
from app.datasets.sources import (
    AIFloodSenseSource,
    DownloadedArchive,
    FloodNetSource,
    safe_extract_zip,
)


ANNOTATION_EXTENSIONS = {".json", ".csv", ".txt", ".xml", ".geojson"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}


def _is_mask_or_annotation_image(path: Path) -> bool:
    parts_lower = [part.lower() for part in path.parts]
    stem_lower = path.stem.lower()
    if any(
        token in part
        for part in parts_lower
        for token in ("mask", "label", "annot", "groundtruth", "gt", "segmentation")
    ):
        return True
    return any(token in stem_lower for token in ("_lab", "_mask", "colormask"))


def _collect_extracted_files(
    extracted_root: Path,
) -> tuple[list[Path], list[Path]]:
    """Separate candidate source images from annotation/mask/metadata files."""
    candidate_images: list[Path] = []
    annotation_files: list[Path] = []

    for path in sorted(extracted_root.rglob("*")):
        if not path.is_file():
            continue
        ext = path.suffix.lower()
        if ext in ANNOTATION_EXTENSIONS:
            annotation_files.append(path)
        elif ext in IMAGE_EXTENSIONS:
            if _is_mask_or_annotation_image(path):
                annotation_files.append(path)
            else:
                candidate_images.append(path)
        else:
            # Keep other metadata files (e.g. LICENSE, README) in annotation list if relevant
            if any(k in path.name.lower() for k in ("license", "licence", "readme", "citation")):
                annotation_files.append(path)

    return candidate_images, annotation_files


def _match_annotations_for_image(
    image_path: Path,
    annotation_files: list[Path],
    curated_annotations_map: dict[Path, Path],
) -> list[str]:
    """Find matching mask/annotation files by stem or dataset-level metadata."""
    stem = image_path.stem.lower()
    matched: list[str] = []
    for ann_src in annotation_files:
        ann_stem = ann_src.stem.lower()
        if (
            ann_stem == stem
            or ann_stem.startswith(f"{stem}_")
            or ann_stem.startswith(f"{stem}-")
            or ann_src.suffix.lower() in {".json", ".csv"}
        ):
            dest = curated_annotations_map.get(ann_src)
            if dest is not None:
                matched.append(str(dest))
    return matched


class DatasetCurationPipeline:
    """Downloads, extracts, filters, and curates local flood-image datasets."""

    def __init__(
        self,
        datasets_dir: Optional[Path] = None,
        filter_config: Optional[FilterConfig] = None,
        source_factories: Optional[dict[DatasetSourceName, Callable[[], Any]]] = None,
    ):
        settings = get_settings()
        self.datasets_dir = (datasets_dir or settings.datasets_dir).resolve()
        self.filter_config = filter_config or FilterConfig()
        self.source_factories = source_factories or {
            "aifloodsense": AIFloodSenseSource,
            "floodnet": FloodNetSource,
        }

        self.raw_dir = self.datasets_dir / "raw"
        self.extracted_dir = self.datasets_dir / "extracted"
        self.curated_dir = self.datasets_dir / "curated"
        self.curated_images_dir = self.curated_dir / "images"
        self.curated_annotations_dir = self.curated_dir / "annotations"
        self.contact_sheets_dir = self.curated_dir / "contact_sheets"
        self.manifest_path = self.curated_dir / "manifest.json"

    def run(
        self,
        sources: Optional[list[DatasetSourceName]] = None,
        *,
        delete_archives_after_validation: bool = False,
    ) -> DatasetManifest:
        selected_sources: list[DatasetSourceName] = sources or ["aifloodsense"]
        for dir_path in (
            self.raw_dir,
            self.extracted_dir,
            self.curated_images_dir,
            self.curated_annotations_dir,
            self.contact_sheets_dir,
        ):
            dir_path.mkdir(parents=True, exist_ok=True)

        downloaded_archives: list[DownloadedArchive] = []
        extracted_roots: dict[DatasetSourceName, tuple[Path, DownloadedArchive]] = {}

        for source_name in selected_sources:
            factory = self.source_factories.get(source_name)
            if factory is None:
                raise ValueError(f"Unsupported dataset source: {source_name}")
            downloader = factory()
            archives = downloader.download(self.raw_dir)
            downloaded_archives.extend(archives)

            source_extract_dir = self.extracted_dir / source_name
            for archive in archives:
                if archive.archive_path.suffix.lower() == ".zip":
                    safe_extract_zip(archive.archive_path, source_extract_dir)
                else:
                    source_extract_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(
                        archive.archive_path,
                        source_extract_dir / archive.archive_path.name,
                    )
                extracted_roots[source_name] = (source_extract_dir, archive)

        seen_sha256: dict[str, str] = {}
        accepted_dhashes: list[tuple[str, str]] = []
        entries: list[DatasetManifestEntry] = []
        rejected: list[RejectedImageRecord] = []
        licences: dict[str, dict[str, Any]] = {}
        total_scanned = 0
        near_dup_flagged = 0

        for source_name, (extract_root, archive) in extracted_roots.items():
            licences[source_name] = {
                "licence_name": archive.licence_name,
                "licence_url": archive.licence_url,
                "archive_path": str(archive.archive_path),
            }
            candidate_images, annotation_files = _collect_extracted_files(extract_root)

            # Preserve all original annotation / licence files under curated/annotations/<source>/
            curated_annotations_map: dict[Path, Path] = {}
            for ann_path in annotation_files:
                rel_ann = ann_path.relative_to(extract_root)
                dest_ann = self.curated_annotations_dir / source_name / rel_ann
                dest_ann.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ann_path, dest_ann)
                curated_annotations_map[ann_path] = dest_ann

            for img_path in candidate_images:
                if len(entries) >= self.filter_config.limit:
                    break

                total_scanned += 1
                rel_path = str(img_path.relative_to(extract_root)).replace("\\", "/")

                # Also check non-image files that slipped into candidate_images? Already filtered by ext,
                # but inspect_image_file validates format, integrity, and min resolution.
                result, rejection = inspect_image_file(
                    img_path, source_name, rel_path, self.filter_config
                )
                if rejection is not None:
                    rejected.append(rejection)
                    continue

                assert result is not None
                width, height, fmt, sha256, dhash = result

                if sha256 in seen_sha256:
                    rejected.append(
                        RejectedImageRecord(
                            source_dataset=source_name,
                            original_filename=img_path.name,
                            relative_path=rel_path,
                            reason="exact_duplicate",
                            width=width,
                            height=height,
                            sha256=sha256,
                            detail=f"Exact SHA-256 duplicate of {seen_sha256[sha256]}.",
                        )
                    )
                    continue

                near_dup_of: Optional[str] = None
                near_dup_dist: Optional[int] = None
                for prev_id, prev_dhash in accepted_dhashes:
                    dist = hamming_distance_hex(dhash, prev_dhash)
                    if dist <= self.filter_config.perceptual_hash_threshold:
                        near_dup_of = prev_id
                        near_dup_dist = dist
                        near_dup_flagged += 1
                        break

                candidate_id = f"{source_name}_{len(entries) + 1:04d}"
                seen_sha256[sha256] = candidate_id
                accepted_dhashes.append((candidate_id, dhash))

                dest_img = self.curated_images_dir / source_name / rel_path
                dest_img.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(img_path, dest_img)

                matched_annotations = _match_annotations_for_image(
                    img_path, annotation_files, curated_annotations_map
                )
                original_labels: dict[str, Any] = {
                    "source_relative_path": rel_path,
                    "split": rel_path.split("/")[0] if "/" in rel_path else None,
                }
                suitability_status, suitability_notes = assess_suitability(
                    has_annotations=bool(matched_annotations),
                    original_labels=original_labels,
                )

                entries.append(
                    DatasetManifestEntry(
                        id=candidate_id,
                        source_dataset=source_name,
                        original_filename=img_path.name,
                        original_relative_path=rel_path,
                        local_path=str(dest_img),
                        width=width,
                        height=height,
                        format=fmt,
                        sha256=sha256,
                        perceptual_hash=dhash,
                        near_duplicate_of=near_dup_of,
                        near_duplicate_distance=near_dup_dist,
                        suitability_status=suitability_status,
                        suitability_notes=suitability_notes,
                        licence_name=archive.licence_name,
                        licence_url=archive.licence_url,
                        annotation_paths=matched_annotations,
                        original_labels=original_labels,
                        human_review_status="unreviewed",
                        compositing_approved=False,
                    )
                )

        contact_sheet_paths = generate_paginated_contact_sheets(
            entries, self.contact_sheets_dir
        )

        manifest = DatasetManifest(
            generated_at=datetime.now(timezone.utc).isoformat(),
            sources_requested=selected_sources,
            limit=self.filter_config.limit,
            min_width=self.filter_config.min_width,
            min_height=self.filter_config.min_height,
            total_scanned=total_scanned,
            curated_count=len(entries),
            rejected_count=len(rejected),
            near_duplicate_flagged_count=near_dup_flagged,
            contact_sheets=[str(p) for p in contact_sheet_paths],
            licences=licences,
            entries=entries,
            rejected=rejected,
        )

        self.manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

        # Only delete source archives AFTER extraction, validation, contact sheets, and manifest succeed.
        if delete_archives_after_validation and self.manifest_path.is_file():
            for archive in downloaded_archives:
                archive.archive_path.unlink(missing_ok=True)

        return manifest
