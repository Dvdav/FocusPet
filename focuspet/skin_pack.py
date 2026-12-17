"""Offline preflight for version 1 character art packs."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import struct
import zlib

from .animation import PetState


def _read(folder: Path, name: str, limit: int) -> bytes:
    path = folder / name
    if path.is_symlink() or not path.is_file() or path.resolve().parent != folder:
        raise ValueError(f"Expected a local regular file: {name}")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Skin pack exceeds its file size budget.")
    return data


def _check_png(data: bytes) -> tuple[int, int]:
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected a PNG frame.")
    pos = 8
    compressed = bytearray()
    width = height = 0
    while pos + 12 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + size
        if end + 4 > len(data):
            raise ValueError("Truncated PNG chunk.")
        payload = data[pos + 8:end]
        if zlib.crc32(data[pos + 4:end]) != int.from_bytes(data[end:end + 4], "big"):
            raise ValueError("Invalid PNG checksum.")
        if pos == 8 and kind == b"IHDR" and size == 13:
            width, height, *format_fields = struct.unpack(">IIBBBBB", payload)
            if not (1 <= width <= 256 and 1 <= height <= 256 and format_fields == [8, 6, 0, 0, 0]):
                raise ValueError("Use 8-bit non-interlaced RGBA frames up to 256 × 256.")
        elif width and kind == b"IDAT":
            compressed.extend(payload)
        elif width and kind == b"IEND" and not size and end + 4 == len(data):
            stride = 1 + width * 4
            expected = stride * height
            decoder = zlib.decompressobj()
            try:
                pixels = decoder.decompress(compressed, expected + 1)
            except zlib.error as exc:
                raise ValueError("Invalid PNG pixel stream.") from exc
            if (len(pixels) != expected or not decoder.eof or decoder.unused_data
                    or any(f > 4 for f in pixels[::stride])):
                raise ValueError("Invalid PNG scanlines.")
            return width, height
        else:
            raise ValueError("Use only IHDR, IDAT and IEND chunks.")
        pos = end + 4
    raise ValueError("Incomplete PNG frame.")


@dataclass(frozen=True)
class SkinPack:
    name: str
    frames: dict[str, list[str]]
    images: dict[str, bytes]


def load_pack(folder: Path) -> SkinPack:
    folder = folder.resolve(strict=True)
    manifest = json.loads(_read(folder, "skin.json", 16384).decode("utf-8"))
    if not isinstance(manifest, dict) or set(manifest) != {"version", "name", "frames"}:
        raise ValueError("Expected version, name and frames.")
    name = manifest["name"]
    if (type(manifest["version"]) is not int or manifest["version"] != 1
            or not isinstance(name, str) or not name.strip() or len(name) > 64 or not name.isprintable()):
        raise ValueError("Invalid skin name or version.")
    frames = manifest["frames"]
    allowed = {state.value for state in PetState if state is not PetState.MENU_ONLY}
    if not isinstance(frames, dict) or "idle" not in frames or not frames.keys() <= allowed:
        raise ValueError("Include idle frames and use supported state names.")
    files = set()
    for sequence in frames.values():
        if not isinstance(sequence, list) or not 1 <= len(sequence) <= 16:
            raise ValueError("Use 1–16 frames per state.")
        for filename in sequence:
            if not isinstance(filename, str) or not re.fullmatch(r"[a-z0-9_-]{1,48}\.png", filename):
                raise ValueError("Use a plain lowercase PNG filename.")
            if filename.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL",
                    *(f"COM{i}" for i in range(10)), *(f"LPT{i}" for i in range(10))}:
                raise ValueError("Reserved Windows filename.")
            files.add(filename)
    if len(files) > 32:
        raise ValueError("Use at most 32 distinct frames.")
    remaining = 2 * 1024 * 1024
    dimensions = set()
    images = {}
    for filename in files:
        data = _read(folder, filename, min(remaining, 300 * 1024))
        remaining -= len(data)
        dimensions.add(_check_png(data))
        images[filename] = data
    if len(dimensions) != 1:
        raise ValueError("All frames must have the same dimensions.")
    return SkinPack(name, frames, images)


def validate_pack(folder: Path) -> str:
    return load_pack(folder).name


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    try:
        print("Validated:", validate_pack(parser.parse_args().folder))
    except (ValueError, OSError, RecursionError) as error:
        parser.exit(1, f"Invalid pack: {error}\n")
