import importlib.util
import tempfile
import unittest
from pathlib import Path

from PIL import Image

SPEC = importlib.util.spec_from_file_location(
    "texture_inventory", Path(__file__).resolve().parents[1] / "modules/packaging/scripts/texture_inventory.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TextureInventoryTests(unittest.TestCase):
    def test_duplicate_pixels_do_not_invent_alpha_or_semantics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            Image.new("RGB", (2, 2), (128, 128, 255)).save(root / "surface_nm.png")
            Image.new("RGBA", (2, 2), (128, 128, 255, 255)).save(root / "surface_pbr.png")
            result = MODULE.inventory([root])
            self.assertEqual(result["identical_pixels"], [[0, 1]])
            self.assertFalse(result["files"][0]["has_native_alpha"])
            self.assertTrue(result["files"][1]["has_native_alpha"])
            self.assertNotIn("A", result["files"][0]["native_channel_stats"])
            self.assertEqual({x["decision"] for x in result["files"]}, {"unreviewed"})

    def test_non_image_is_accounted_for(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "notes.txt").write_text("Unspecified channels", encoding="utf8")
            result = MODULE.inventory([root])
            self.assertEqual(result["files"][0]["decision"], "not_readable_as_image")


if __name__ == "__main__":
    unittest.main()
