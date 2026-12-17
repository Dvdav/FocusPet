import json
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from focuspet.skin_pack import validate_pack


def png(raw=b"\0\0\0\0\xff"):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class PackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.frame = self.folder / "cloud.png"
        self.frame.write_bytes(png())

    def check(self, frames):
        (self.folder / "skin.json").write_text(json.dumps(dict(version=1, name="Cloud", frames=frames)))
        return validate_pack(self.folder)

    def test_idle_only_and_shared_frames(self):
        self.assertEqual(self.check({"idle": ["cloud.png"], "walking": ["cloud.png"]}), "Cloud")

    def test_invalid_references_and_limits(self):
        for frames in ({}, {"idle": []}, {"idle": ["../cloud.png"]}, {"idle": ["con.png"]},
                       {"idle": ["cloud.png"] * 17}, {"idle": ["https://example.org/a.png"]}):
            with self.subTest(frames=frames), self.assertRaises(ValueError):
                self.check(frames)

    def test_installed_selection_and_removal(self):
        from focuspet.characters import CharacterCatalog, SpriteRenderer
        from focuspet.storage import StateCodec, default_state
        from dataclasses import replace
        from unittest.mock import Mock

        root = self.folder
        self.folder = root / "cloud"
        self.folder.mkdir()
        self.frame.rename(self.folder / "cloud.png")
        self.check({"idle": ["cloud.png"]})
        catalog = CharacterCatalog(root)
        state = default_state()
        state = replace(state, settings=replace(state.settings, character="Cloud"))
        selected = StateCodec.decode(StateCodec.encode(state)).settings.character
        self.assertIn(selected, catalog.names)
        self.assertIsInstance(catalog.create(selected, Mock()), SpriteRenderer)
        (self.folder / "skin.json").unlink()
        self.assertEqual(CharacterCatalog(root).resolve(selected), "Fox")

    def test_invalid_frame(self):
        for data in (png()[:-1], png() + b"x", png(b"x" * 10000), png(b"\x05abcd"),
                     bytes(301 * 1024)):
            self.frame.write_bytes(data)
            with self.assertRaises(ValueError):
                self.check({"idle": ["cloud.png"]})
