from __future__ import annotations

"""CLI to download, filter, and locally curate official flood-image datasets."""

import argparse
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.datasets.pipeline import DatasetCurationPipeline
from app.datasets.schemas import DatasetSourceName, FilterConfig


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download and locally curate official aerial flood datasets."
    )
    parser.add_argument(
        "--sources",
        nargs="+",
        choices=["aifloodsense", "floodnet"],
        default=["aifloodsense"],
        help="Official dataset sources to download (default: aifloodsense).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=100,
        help="Maximum number of curated images to retain (default: 100).",
    )
    parser.add_argument(
        "--min-width",
        type=int,
        default=640,
        help="Minimum image width in pixels (default: 640).",
    )
    parser.add_argument(
        "--min-height",
        type=int,
        default=480,
        help="Minimum image height in pixels (default: 480).",
    )
    parser.add_argument(
        "--perceptual-threshold",
        type=int,
        default=6,
        help="Hamming distance threshold for flagging perceptual near-duplicates (default: 6).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Override local datasets directory (defaults to Settings.datasets_dir).",
    )
    parser.add_argument(
        "--delete-archives-after-validation",
        action="store_true",
        help="Delete downloaded source archives only after extraction and validation succeed.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = FilterConfig(
        min_width=args.min_width,
        min_height=args.min_height,
        limit=args.limit,
        perceptual_hash_threshold=args.perceptual_threshold,
    )
    pipeline = DatasetCurationPipeline(
        datasets_dir=args.output_dir,
        filter_config=config,
    )
    sources: list[DatasetSourceName] = args.sources
    manifest = pipeline.run(
        sources=sources,
        delete_archives_after_validation=args.delete_archives_after_validation,
    )

    print(f"Sources: {', '.join(manifest.sources_requested)}")
    print(f"Scanned: {manifest.total_scanned} | Curated: {manifest.curated_count} | Rejected: {manifest.rejected_count}")
    print(f"Near-duplicates flagged for review: {manifest.near_duplicate_flagged_count}")
    print(f"Manifest: {pipeline.manifest_path}")
    print(f"Contact sheets ({len(manifest.contact_sheets)}):")
    for sheet in manifest.contact_sheets:
        print(f"  - {sheet}")

    if manifest.rejected:
        print(f"Rejected images ({len(manifest.rejected)}):")
        for rej in manifest.rejected:
            dims = f"{rej.width}x{rej.height}" if rej.width and rej.height else "unknown"
            print(f"  - {rej.relative_path} [{rej.reason}] dims={dims} ({rej.detail or ''})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
