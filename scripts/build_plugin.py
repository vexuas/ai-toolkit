#!/usr/bin/env python3
"""Zip the personal-workflows plugin into a file claude.ai can take."""

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_DIR = ROOT / "plugins" / "personal-workflows"
OUTPUT = ROOT / "dist" / "personal-workflows.plugin"
SKIPPED_NAMES = {".DS_Store", "__pycache__", "evals"}
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
FIXED_MODE = 0o100644


def is_shipped(path: Path, folder: Path) -> bool:
    return path.is_file() and not SKIPPED_NAMES.intersection(path.relative_to(folder).parts)


def list_plugin_files() -> list:
    return sorted(p.relative_to(PLUGIN_DIR).as_posix() for p in PLUGIN_DIR.rglob("*") if is_shipped(p, PLUGIN_DIR))


def build_plugin(output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w") as archive:
        for name in list_plugin_files():
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = FIXED_MODE << 16
            archive.writestr(info, (PLUGIN_DIR / name).read_bytes())
    return output


if __name__ == "__main__":
    print(build_plugin(OUTPUT))
