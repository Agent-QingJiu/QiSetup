"""Extract icons and basic version metadata from Windows PE files."""

from __future__ import annotations

import io
from pathlib import Path

import pefile
from PIL import Image


def extract_icon_images(executable: str | Path) -> list[Image.Image]:
    """Return decoded icon images from a PE executable or DLL."""
    pe = pefile.PE(str(executable), fast_load=False)
    try:
        pe.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]
        )
        resources = getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None)
        if resources is None:
            return []

        images: list[Image.Image] = []
        icon_groups = [
            entry for entry in resources.entries
            if entry.id == pefile.RESOURCE_TYPE["RT_GROUP_ICON"]
        ]
        for group in icon_groups:
            for name_entry in group.directory.entries:
                for lang_entry in name_entry.directory.entries:
                    data_rva = lang_entry.data.struct.OffsetToData
                    data_size = lang_entry.data.struct.Size
                    group_data = pe.get_memory_mapped_image()[data_rva:data_rva + data_size]
                    if len(group_data) < 6:
                        continue
                    count = int.from_bytes(group_data[4:6], "little")
                    offset = 6
                    for _ in range(count):
                        if offset + 14 > len(group_data):
                            break
                        width = group_data[offset] or 256
                        height = group_data[offset + 1] or 256
                        resource_id = int.from_bytes(group_data[offset + 12:offset + 14], "little")
                        offset += 14
                        icon_data = _find_icon_resource(pe, resources, resource_id)
                        if icon_data:
                            try:
                                image = Image.open(io.BytesIO(icon_data)).convert("RGBA")
                                if image.size == (width, height):
                                    images.append(image)
                            except Exception:
                                continue
        unique: dict[tuple[int, int, bytes], Image.Image] = {}
        for image in images:
            unique[(image.width, image.height, image.tobytes())] = image
        return sorted(unique.values(), key=lambda image: image.width * image.height, reverse=True)
    finally:
        pe.close()


def _find_icon_resource(pe, resources, resource_id: int) -> bytes | None:
    for entry in resources.entries:
        if entry.id != pefile.RESOURCE_TYPE["RT_ICON"]:
            continue
        for name_entry in entry.directory.entries:
            if name_entry.id != resource_id:
                continue
            for lang_entry in name_entry.directory.entries:
                data = lang_entry.data.struct
                return pe.get_data(data.OffsetToData, data.Size)
    return None


def save_best_icon(executable: str | Path, destination: str | Path) -> Path | None:
    images = extract_icon_images(executable)
    if not images:
        return None
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    images[0].save(path, format="ICO", sizes=[(image.width, image.height) for image in images])
    return path
