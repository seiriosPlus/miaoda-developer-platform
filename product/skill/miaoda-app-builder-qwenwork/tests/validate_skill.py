"""Check the reviewed build and, separately, the original QwenWork 1.1.5 submission."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "miaoda-app-builder/"
ORIGINAL_FILES = ("SKILL.md", "requirements.txt", "scripts/miaoda_api.py", "references/lgui.md", "LICENSE")
FILES = (
    "SKILL.md",
    "scripts/miaoda_api.py",
    "references/commands.md",
    "references/lifecycle.md",
    "references/troubleshooting.md",
    "references/lgui.md",
    "LICENSE",
)


def check_archive(path, expected):
    """Check the file list and CRC. Compare current payloads with source separately."""
    with ZipFile(path) as z:
        if sorted(z.namelist()) != sorted(PREFIX + name for name in expected) or z.testzip():
            raise ValueError("Unexpected ZIP structure or CRC")


def validate(original):
    """Validate the optional reference package and test a clean, reproducible build."""
    if original:
        check_archive(original, ORIGINAL_FILES)
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        source = directory / ROOT.name
        for name in [*FILES, "build.sh", "scripts/package_plugin.py"]:
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, source / name, follow_symlinks=False)
        (source / ".env").write_text("excluded fixture\n")
        cmd = ["sh", str(source / "build.sh")]
        subprocess.run(cmd, cwd=directory, check=True, stdout=subprocess.PIPE)
        archive = directory / "miaoda-qwenwork.zip"
        check_archive(archive, FILES)
        with ZipFile(archive) as z:
            for name in FILES:
                data = z.read(PREFIX + name)
                if data != (ROOT / name).read_bytes() or not data.endswith(b"\n") or data.endswith(b"\n\n"):
                    raise ValueError(f"Unexpected payload or line ending: {name}")
        first = archive.read_bytes()
        other = directory / "output file.zip"
        subprocess.run(cmd + [other.name], cwd=directory, check=True, stdout=subprocess.PIPE)
        if other.read_bytes() != first:
            raise ValueError("Non-reproducible build")
        if subprocess.run(cmd, cwd=directory, capture_output=True).returncode == 0 or archive.read_bytes() != first:
            raise ValueError("Existing ZIP not protected")
        missing = source / "references/lgui.md"
        missing.unlink()
        rejected = directory / "rejected.zip"
        for case in ("missing", "symlink"):
            if case == "symlink":
                missing.symlink_to(source / ".env")
            result = subprocess.run([sys.executable, str(source / "scripts/package_plugin.py"),
                                     str(rejected)], capture_output=True)
            if result.returncode == 0 or rejected.exists():
                raise ValueError(f"Invalid input accepted: {case}")
        print("PASS: seven source files, reproducible ZIP, exclusions, overwrite and input guards")
        print("ZIP SHA-256:", sha256(first).hexdigest())
        if original:
            print("PASS: original 1.1.5 file list and CRC verified separately")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path, nargs="?")
    validate(parser.parse_args().original)
