"""Test the archive patch without downloading multi-GB official assets."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

SPEC = importlib.util.spec_from_file_location(
    "radiosub", Path(__file__).with_name("assemble-radiosub.py"))
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class RadioSubAssemblyTest(unittest.TestCase):
    def test_full_archive_preserves_original_executable_and_data(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            old, new = root / "stock.zip", root / "localized.zip"
            prefix = "Veyra-2.2.5-NVIDIA-win64-portable/"
            stock = {
                "portable-package.txt": b"VEYRA_PORTABLE_V1\nNVIDIA\n",
                "current-version.txt": b"2.2.5\n\n",
                "Veyra.exe": b"original launcher",
                "app/veyra_qml_ui.exe": b"original executable",
                "app/package-manifest.json": b"original manifest",
                "app/runtime/nvidia-vfg/vendor.dll": b"original GPU runtime",
                "GameSub/runtime/python.exe": b"original Python",
                "GameSub/.distribution/resources.json": b"all four channel resources",
                "GameSub/runtime/gamesub_compat.dll": b"original native recognition",
            }
            with ZipFile(old, "w") as archive:
                for name, data in stock.items():
                    archive.writestr(prefix + name, data)
                for dest, source in module.PATCHES.items():
                    archive.writestr(prefix + dest, b"original source")
                    target = root / source
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(b"localized source")
            changed = module.assemble(old, new, "NVIDIA", root)
            self.assertEqual(set(changed), set(module.PATCHES))
            with ZipFile(new) as archive:
                for name, data in stock.items():
                    self.assertEqual(archive.read(prefix + name), data)
                for name in module.PATCHES:
                    self.assertEqual(archive.read(prefix + name), b"localized source")
            with self.assertRaises(ValueError):
                module.assemble(old, root / "incorrect.zip", "AMD", root)
            parts_dir = root / "parts"
            parts_dir.mkdir()
            with patch.object(module, "VOLUME", 256):
                parts = module.split_archive(new, parts_dir)
            self.assertEqual(b"".join(p.read_bytes() for p in parts), new.read_bytes())

    def test_checksum_parser(self):
        checksum = "a" * 64
        self.assertEqual(module.sums(checksum + " *file.zip\n"), {"file.zip": checksum})
        with self.assertRaises(ValueError):
            module.sums((checksum + "  file.zip\n") * 2)


if __name__ == "__main__":
    unittest.main()
