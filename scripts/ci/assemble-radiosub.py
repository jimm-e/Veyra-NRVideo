# SPDX-License-Identifier: GPL-3.0-only
"""Build a complete 2.2.5 RadioSub portable copy from verified official volumes."""
import argparse
from copy import copy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
VERSION = "2.2.5"
BASE = f"https://github.com/Likely7/Veyra-NRVideo/releases/download/v{VERSION}/"
PATCHES = {
    "GameSub/ui/PoliceChannelOverlay.qml": "qml/Veyra/overlay/PoliceChannelOverlay.qml",
    "GameSub/app/gamesub/police_metadata.py": "scripts/gamesub/python/gamesub/police_metadata.py",
    "GameSub/app/gamesub/police_ui_metadata.py": "scripts/gamesub/python/gamesub/police_ui_metadata.py",
}
CHUNK = 1024 * 1024
VOLUME = 1800 * 1024 * 1024


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sums(text):
    result = {}
    for line in text.splitlines():
        match = re.fullmatch(r"\s*([a-fA-F0-9]{64})\s+\*?(.+?)\s*", line)
        if match:
            name = match[2].removeprefix("./")
            if name in result:
                raise ValueError(f"Duplicate checksum: {name}")
            result[name] = match[1].lower()
    return result


def download(name, target):
    request = Request(BASE + name, headers={"User-Agent": "Veyra-RadioSub-localization-CI"})
    with urlopen(request, timeout=120) as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst, CHUNK)


def verified_donor(flavor, work, source_dir=None):
    stem = f"Veyra-{VERSION}-{flavor}-win64-portable-RadioSub.zip"
    if source_dir is None:
        checks = work / "SHA256SUMS.txt"
        download(checks.name, checks)
    else:
        checks = source_dir / "SHA256SUMS.txt"
    expected = sums(checks.read_text(encoding="utf-8-sig"))
    if stem not in expected:
        raise ValueError("Missing official checksum for the combined RadioSub ZIP")
    combined = work / stem
    with combined.open("xb") as dst:
        for suffix in (".001", ".002"):
            name = stem + suffix
            if name not in expected:
                raise ValueError(f"Missing official checksum: {name}")
            part = (source_dir or work) / name
            if source_dir is None:
                download(name, part)
            if digest(part) != expected[name]:
                raise ValueError(f"Official SHA256 mismatch: {name}")
            with part.open("rb") as src:
                shutil.copyfileobj(src, dst, CHUNK)
            if source_dir is None:
                part.unlink()
    if digest(combined) != expected[stem]:
        raise ValueError("Joined official RadioSub ZIP SHA256 mismatch")
    return combined, expected[stem]


def portable_prefix(archive, flavor):
    names = set()
    for info in archive.infolist():
        name = info.filename
        path = PurePosixPath(name)
        if (not path.parts or path.is_absolute() or "\\" in name
                or any(part in ("..", ".") or ":" in part for part in path.parts)
                or (info.external_attr >> 16) & 0o170000 == 0o120000):
            raise ValueError(f"Unexpected archive path: {name}")
        folded = name.rstrip("/").casefold()
        if folded in names:
            raise ValueError(f"Duplicate archive path: {name}")
        names.add(folded)
    candidates = [n.removesuffix("portable-package.txt") for n in archive.namelist()
                  if n.endswith("portable-package.txt")]
    if len(candidates) != 1:
        raise ValueError("Expected one portable root")
    prefix = candidates[0]
    if archive.read(prefix + "portable-package.txt") != f"VEYRA_PORTABLE_V1\n{flavor}\n".encode():
        raise ValueError("Incorrect portable GPU variant")
    if archive.read(prefix + "current-version.txt").splitlines()[0] != VERSION.encode():
        raise ValueError("Incorrect portable version")
    required = ["Veyra.exe", "app/veyra_qml_ui.exe", "app/package-manifest.json",
                "GameSub/runtime/python.exe", *PATCHES]
    for path in required:
        archive.getinfo(prefix + path)
    if not any(n.startswith(prefix + "GameSub/.distribution/") for n in archive.namelist()) \
            and prefix + "GameSub/resources.json" not in archive.namelist():
        raise ValueError("Full four-channel subtitle resources missing")
    return prefix


def assemble(donor, output, flavor, source=ROOT):
    replacements = {path: (source / src).read_bytes() for path, src in PATCHES.items()}
    with ZipFile(donor) as src, ZipFile(output, "x", allowZip64=True) as dst:
        prefix = portable_prefix(src, flavor)
        for original in src.infolist():
            info = copy(original)
            relative = info.filename.removeprefix(prefix)
            if relative in replacements:
                dst.writestr(info, replacements[relative])
            elif info.is_dir():
                dst.writestr(info, b"")
            else:
                with src.open(original) as reader, dst.open(info, "w", force_zip64=True) as writer:
                    shutil.copyfileobj(reader, writer, CHUNK)
    with ZipFile(donor) as src, ZipFile(output) as dst:
        if src.namelist() != dst.namelist():
            raise ValueError("Archive member list changed")
        for old, new in zip(src.infolist(), dst.infolist()):
            relative = old.filename.removeprefix(prefix)
            if relative in replacements:
                if dst.read(new) != replacements[relative]:
                    raise ValueError(f"Localized file differs: {relative}")
            elif (old.CRC, old.file_size) != (new.CRC, new.file_size):
                raise ValueError(f"Unmodified portable file differs: {relative}")
        bad = dst.testzip()
        if bad:
            raise ValueError(f"Portable ZIP integrity failure: {bad}")
    return {path: hashlib.sha256(data).hexdigest() for path, data in replacements.items()}


def split_archive(archive, out):
    parts = []
    size = archive.stat().st_size
    with archive.open("rb") as source:
        index = 1
        while source.tell() < size:
            target = out / f"{archive.name}.{index:03}"
            remaining = VOLUME
            with target.open("xb") as part:
                while remaining:
                    data = source.read(min(CHUNK, remaining))
                    if not data:
                        break
                    part.write(data)
                    remaining -= len(data)
            parts.append(target)
            index += 1
    return parts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flavor", choices=("NVIDIA", "AMD"), default="NVIDIA")
    parser.add_argument("--source-dir", type=Path,
                        help="Folder with the official .001, .002 and SHA256SUMS.txt; otherwise download")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--commit", default="local")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix=".radiosub-", dir=args.output.parent) as temp:
        work = Path(temp)
        donor, donor_sha = verified_donor(args.flavor, work, args.source_dir)
        name = f"Veyra-{VERSION}-{args.flavor}-win64-portable-RadioSub-English.zip"
        output = work / name
        replacements = assemble(donor, output, args.flavor)
        donor.unlink()
        combined_sha = digest(output)
        parts = split_archive(output, args.output)
        joined = hashlib.sha256()
        for part in parts:
            with part.open("rb") as stream:
                for data in iter(lambda: stream.read(CHUNK), b""):
                    joined.update(data)
        if joined.hexdigest() != combined_sha:
            raise ValueError("Output split archive does not reconstruct correctly")
        (args.output / "SHA256SUMS.txt").write_text(
            "".join(f"{digest(p)}  {p.name}\n" for p in parts) +
            f"{combined_sha}  {name}\n", encoding="ascii")
        (args.output / "BUILD-INFO.json").write_text(json.dumps({
            "upstream": BASE, "upstreamArchiveSha256": donor_sha,
            "localizationCommit": args.commit, "flavor": args.flavor,
            "replacedFiles": replacements,
            "originalExecutableAndRuntimes": True,
            "officialRelease": False,
        }, indent=2) + "\n", encoding="utf-8")
    print("Verified complete RadioSub portable:", args.output)


if __name__ == "__main__":
    main()
