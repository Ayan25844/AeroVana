from __future__ import annotations

"""CLI for Phase 2A background classification, mask validation, and human review."""

import argparse
import json
from pathlib import Path
import sys
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.datasets.background_metadata import (
    BackgroundMetadataCatalog,
    apply_human_review_patch,
)
from app.datasets.classifier import generate_background_catalog


def _default_catalog_path() -> Path:
    return get_settings().datasets_dir / "curated" / "background_metadata.json"


def _default_manifest_path() -> Path:
    return get_settings().datasets_dir / "curated" / "manifest.json"


def _cmd_generate(args: argparse.Namespace) -> int:
    catalog = generate_background_catalog(
        manifest_path=args.manifest,
        output_path=args.output,
        resume=not args.no_resume,
    )
    print(f"Metadata catalog saved: {args.output}")
    print(
        f"Total: {catalog.total_backgrounds} | "
        f"Missing images: {catalog.missing_images_count} | "
        f"Invalid/missing masks: {catalog.invalid_masks_count}"
    )
    print(
        f"Review status -> approved: {catalog.approved_count}, "
        f"unreviewed: {catalog.unreviewed_count}, flagged: {catalog.flagged_count}"
    )
    if catalog.missing_images_count or catalog.invalid_masks_count:
        for entry in catalog.entries:
            if not entry.image_exists:
                print(f"  [MISSING IMAGE] {entry.background_id}: {entry.local_path}")
            if entry.mask_metrics.validation_status != "valid":
                print(
                    f"  [MASK {entry.mask_metrics.validation_status.upper()}] "
                    f"{entry.background_id}: {entry.mask_metrics.validation_error}"
                )
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    catalog = BackgroundMetadataCatalog.load(args.catalog)
    catalog.recompute_counts()
    print(f"Catalog: {args.catalog}")
    print(f"Total backgrounds: {catalog.total_backgrounds}")
    print(f"Missing images: {catalog.missing_images_count}")
    print(f"Invalid/missing masks: {catalog.invalid_masks_count}")
    print(
        f"Review status -> approved: {catalog.approved_count}, "
        f"unreviewed: {catalog.unreviewed_count}, flagged: {catalog.flagged_count}"
    )
    compositing_ready = sum(1 for e in catalog.entries if e.compositing_approved)
    print(f"Compositing approved: {compositing_ready}")
    return 0


def _cmd_update(args: argparse.Namespace) -> int:
    catalog = BackgroundMetadataCatalog.load(args.catalog)
    patch: dict[str, Any] = {}
    if args.environment:
        patch["environment_type"] = args.environment
    if args.camera_view:
        patch["camera_view"] = args.camera_view
    if args.flood_severity:
        patch["flood_severity"] = args.flood_severity
    if args.review_status:
        patch["human_review_status"] = args.review_status
    if args.approve_compositing is not None:
        patch["compositing_approved"] = args.approve_compositing
    if args.notes is not None:
        patch["review_notes"] = args.notes

    if not patch:
        print("No update fields specified.", file=sys.stderr)
        return 1

    updated = False
    for idx, entry in enumerate(catalog.entries):
        if entry.background_id == args.background_id:
            catalog.entries[idx] = apply_human_review_patch(entry, patch)
            updated = True
            break

    if not updated:
        print(f"Background ID not found: {args.background_id}", file=sys.stderr)
        return 1

    catalog.save(args.catalog)
    print(f"Updated {args.background_id} in {args.catalog}")
    return 0


def _cmd_apply_patch(args: argparse.Namespace) -> int:
    catalog = BackgroundMetadataCatalog.load(args.catalog)
    raw = json.loads(args.patch.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        patches = [{"background_id": k, **v} for k, v in raw.items()]
    elif isinstance(raw, list):
        patches = raw
    else:
        raise ValueError("Patch file must be a JSON object keyed by background_id or a list of objects.")

    index = {entry.background_id: idx for idx, entry in enumerate(catalog.entries)}
    applied = 0
    for item in patches:
        bg_id = item.get("background_id")
        if not bg_id or bg_id not in index:
            raise ValueError(f"Unknown background_id in patch: {bg_id}")
        idx = index[bg_id]
        catalog.entries[idx] = apply_human_review_patch(catalog.entries[idx], item)
        applied += 1

    catalog.save(args.catalog)
    print(f"Applied {applied} review patch(es) to {args.catalog}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate, inspect, and review AeroVana background metadata."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_gen = sub.add_parser("generate", help="Generate or resume background_metadata.json")
    p_gen.add_argument("--manifest", type=Path, default=_default_manifest_path())
    p_gen.add_argument("--output", type=Path, default=_default_catalog_path())
    p_gen.add_argument(
        "--no-resume",
        action="store_true",
        help="Overwrite existing metadata instead of preserving human corrections.",
    )
    p_gen.set_defaults(func=_cmd_generate)

    p_stat = sub.add_parser("status", help="Show summary counts for background_metadata.json")
    p_stat.add_argument("--catalog", type=Path, default=_default_catalog_path())
    p_stat.set_defaults(func=_cmd_status)

    p_upd = sub.add_parser("update", help="Update classification/review fields for one background")
    p_upd.add_argument("--catalog", type=Path, default=_default_catalog_path())
    p_upd.add_argument("--background-id", required=True)
    p_upd.add_argument("--environment")
    p_upd.add_argument("--camera-view")
    p_upd.add_argument("--flood-severity")
    p_upd.add_argument("--review-status", choices=["unreviewed", "approved", "flagged"])
    p_upd.add_argument(
        "--approve-compositing",
        action=argparse.BooleanOptionalAction,
        default=None,
    )
    p_upd.add_argument("--notes")
    p_upd.set_defaults(func=_cmd_update)

    p_patch = sub.add_parser("apply-patch", help="Apply a JSON review patch file")
    p_patch.add_argument("--catalog", type=Path, default=_default_catalog_path())
    p_patch.add_argument("--patch", type=Path, required=True)
    p_patch.set_defaults(func=_cmd_apply_patch)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
