from __future__ import annotations

from pathlib import Path
from PIL import Image

from app.core.config import get_settings


class ImageStorage:
    """Manages local persistence and URL resolution for generated scene images."""

    def __init__(self, generated_dir: Path | None = None, public_base_url: str | None = None):
        settings = get_settings()
        self.generated_dir = generated_dir or settings.generated_dir
        self.public_base_url = (public_base_url or settings.aerovana_public_base_url).rstrip("/")
        self.generated_dir.mkdir(parents=True, exist_ok=True)

    def image_path_for_task(self, task_id: str) -> Path:
        return self.generated_dir / f"{task_id}.png"

    def save_image(self, task_id: str, image: Image.Image) -> tuple[Path, str]:
        path = self.image_path_for_task(task_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, format="PNG")
        url = f"{self.public_base_url}/generated/{task_id}.png"
        return path, url
