"""Locally reviewed attachments for the private Media Making library."""

import hashlib
import re

from src.model import ROOT, read_json

LIBRARY = ROOT / ".local/media-library"
MARKER = "Media library · "
EXTENSIONS = {".ai", ".jpeg", ".jpg", ".pdf", ".png", ".psd", ".webp"}


def load_library(directory=LIBRARY):
    manifest = read_json(directory / "manifest.json")
    if not isinstance(manifest, list) or not manifest:
        raise ValueError("Prepare the reviewed media library manifest before previewing the import.")
    seen = set()
    for item in manifest:
        if (not isinstance(item, dict) or set(item) != {"group", "title", "caption", "file"}
                or any(not isinstance(value, str) or not 1 <= len(value) <= 350 for value in item.values())):
            raise ValueError("Every media item needs a file, title, group, and caption.")
        name = item["file"]
        file = directory / name
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.[a-z]+", name)
                or file.suffix not in EXTENSIONS or item["title"] in seen
                or not file.is_file() or not file.resolve().is_relative_to(directory.resolve())
                or not 0 < file.stat().st_size <= 10 * 1024 * 1024):
            raise ValueError("Check the names, locations and sizes of the reviewed media files.")
        if re.search(r"(?:discord\.gg/|discord(?:app)?\.com/invite/)", item["caption"], re.I):
            raise ValueError("Leave private invite URLs out of media captions.")
        seen.add(item["title"])
    return [dict(item, sha256=hashlib.sha256((directory / item["file"]).read_bytes()).hexdigest(),
                 size=(directory / item["file"]).stat().st_size) for item in manifest]
