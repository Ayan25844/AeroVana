from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Optional

from app.core.config import get_settings
from app.services.agnes_annotation_proposer import (
    DEFAULT_AGNES_VISION_MODEL,
    AgnesAnnotationProposer,
    AgnesProposalError,
    build_proposal_report,
    render_annotated_preview,
)


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Propose unverified bounding-box annotations on an existing Agnes-generated image."
    )
    parser.add_argument(
        "image_path",
        type=Path,
        help="Path to an existing Agnes-generated flood-rescue image.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory for JSON, preview PNG, and Markdown report.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=DEFAULT_AGNES_VISION_MODEL,
        help=f"Agnes vision model ID (default: {DEFAULT_AGNES_VISION_MODEL}).",
    )
    parser.add_argument(
        "--context",
        type=str,
        default=None,
        help="Optional scene description to help flag missing or hallucinated objects.",
    )
    return parser.parse_args(argv)


def main(
    argv: Optional[list[str]] = None,
    proposer: Optional[AgnesAnnotationProposer] = None,
) -> int:
    args = parse_args(argv)
    image_path = args.image_path.resolve()
    settings = get_settings()
    output_dir = (
        args.output_dir.resolve()
        if args.output_dir
        else (settings.data_dir / "annotation_proposals" / image_path.stem)
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    active_proposer = proposer or AgnesAnnotationProposer(model_id=args.model)
    try:
        proposal = active_proposer.propose(image_path, context=args.context)
    except (FileNotFoundError, AgnesProposalError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    json_path = output_dir / f"{image_path.stem}_proposals.json"
    preview_path = output_dir / f"{image_path.stem}_preview.png"
    report_path = output_dir / f"{image_path.stem}_report.md"

    json_path.write_text(proposal.model_dump_json(indent=2), encoding="utf-8")
    render_annotated_preview(image_path, proposal, preview_path)
    report_path.write_text(
        build_proposal_report(proposal, json_path=json_path, preview_path=preview_path),
        encoding="utf-8",
    )

    print(f"Proposed {len(proposal.detections)} detection(s) using {proposal.model_id}.")
    print(f"Uncertain/flagged: {len(proposal.uncertain_detections)}")
    print(f"JSON:    {json_path}")
    print(f"Preview: {preview_path}")
    print(f"Report:  {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
