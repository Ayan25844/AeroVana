from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.datasets.schemas import DatasetManifestEntry


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def generate_paginated_contact_sheets(
    entries: list[DatasetManifestEntry],
    output_dir: Path,
    *,
    columns: int = 4,
    rows_per_page: int = 5,
    thumb_width: int = 320,
    thumb_height: int = 240,
    padding: int = 16,
    caption_height: int = 64,
) -> list[Path]:
    """Generate paginated PNG contact sheets for manual visual review."""
    output_dir.mkdir(parents=True, exist_ok=True)
    if not entries:
        return []

    per_page = max(1, columns * rows_per_page)
    total_pages = math.ceil(len(entries) / per_page)
    font = ImageFont.load_default()
    generated_paths: list[Path] = []

    for page_idx in range(total_pages):
        start = page_idx * per_page
        page_entries = entries[start : start + per_page]
        actual_rows = math.ceil(len(page_entries) / columns)

        header_height = 44
        cell_width = thumb_width
        cell_height = thumb_height + caption_height
        canvas_width = padding + columns * (cell_width + padding)
        canvas_height = header_height + padding + actual_rows * (cell_height + padding)

        sheet = Image.new("RGB", (canvas_width, canvas_height), color=(24, 28, 36))
        draw = ImageDraw.Draw(sheet)
        header_text = (
            f"AeroVana Dataset Contact Sheet — Page {page_idx + 1}/{total_pages} "
            f"(Images {start + 1}-{start + len(page_entries)} of {len(entries)})"
        )
        draw.text((padding, 14), header_text, fill=(235, 240, 248), font=font)

        for idx, entry in enumerate(page_entries):
            row = idx // columns
            col = idx % columns
            x = padding + col * (cell_width + padding)
            y = header_height + padding + row * (cell_height + padding)

            # Cell background
            draw.rectangle(
                [x, y, x + cell_width, y + cell_height],
                fill=(34, 40, 50),
                outline=(68, 78, 96),
                width=1,
            )

            img_path = Path(entry.local_path)
            try:
                with Image.open(img_path) as src:
                    rgb = src.convert("RGB")
                    thumb = ImageOps.contain(rgb, (thumb_width, thumb_height))
            except OSError:
                thumb = Image.new("RGB", (thumb_width, thumb_height), color=(80, 30, 30))

            paste_x = x + (thumb_width - thumb.width) // 2
            paste_y = y + (thumb_height - thumb.height) // 2
            sheet.paste(thumb, (paste_x, paste_y))

            # Status badge
            badge_text = "NEAR-DUP" if entry.near_duplicate_of else "UNREVIEWED"
            badge_color = (210, 130, 30) if entry.near_duplicate_of else (52, 110, 175)
            draw.rectangle([x + 6, y + 6, x + 96, y + 24], fill=badge_color)
            draw.text((x + 12, y + 9), badge_text, fill=(255, 255, 255), font=font)

            # Caption lines
            cap_y = y + thumb_height + 6
            line1 = _truncate(f"{entry.id} | {entry.source_dataset}", 42)
            line2 = _truncate(f"{entry.original_filename}", 42)
            line3 = f"{entry.width}x{entry.height} | {entry.licence_name}"
            draw.text((x + 8, cap_y), line1, fill=(230, 236, 244), font=font)
            draw.text((x + 8, cap_y + 18), line2, fill=(180, 192, 208), font=font)
            draw.text((x + 8, cap_y + 36), _truncate(line3, 42), fill=(150, 165, 185), font=font)

        out_path = output_dir / f"contact_sheet_page_{page_idx + 1:03d}.png"
        sheet.save(out_path, format="PNG")
        generated_paths.append(out_path)

    return generated_paths
