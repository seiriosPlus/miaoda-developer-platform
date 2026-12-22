"""Build the standalone QwenWork Skill, not a connector or a plugin bundle."""

import argparse
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "SKILL.md",
    "scripts/miaoda_api.py",
    "references/commands.md",
    "references/lifecycle.md",
    "references/troubleshooting.md",
    "references/lgui.md",
    "LICENSE",
)


def package(output: Path) -> None:
    """Validate the allowlisted source files and build a new ZIP without overwriting output."""
    if os.path.lexists(output):
        raise FileExistsError(output)
    payload = {}
    for name in FILES:
        path = ROOT / name
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            raise ValueError(f"expected a regular file: {name}")
        data = path.read_bytes()
        if not data or b"\r" in data:
            raise ValueError(f"expected nonempty LF text: {name}")
        if not data.endswith(b"\n") or data.endswith(b"\n\n"):
            raise ValueError(f"expected a single trailing newline: {name}")
        payload[name] = data
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        temp_path = Path(tmp.name)
    try:
        with ZipFile(temp_path, "w") as archive:
            for name, data in payload.items():
                entry = ZipInfo("miaoda-app-builder/" + name)
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
        # Link only a complete archive and never replace a concurrent build.
        os.link(temp_path, output)
    finally:
        temp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        package(args.output)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"package failed: {exc}\n")
