#!/usr/bin/env python3
"""Build md5sums.txt and manifest.json for a ttf-index sample.

Streams file bytes in chunks and reads only the .fai (never the FASTA) so
large catalogues such as IGC (~9.9M sequences) stay out of memory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Iterable


CHUNK = 1024 * 1024


def md5_file(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def parse_fai(path: Path) -> tuple[int, int]:
    count = 0
    total = 0
    if not path.exists() or path.stat().st_size == 0:
        return 0, 0
    with path.open() as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            count += 1
            total += int(parts[1])
    return count, total


def parse_versions(paths: Iterable[Path]) -> dict[str, str]:
    tools: dict[str, str] = {}
    for path in paths:
        if not path or not path.exists() or not path.is_file():
            continue
        current_tool = None
        for raw in path.read_text().splitlines():
            line = raw.rstrip()
            if not line or line.startswith("#"):
                continue
            if line.endswith(":") and not line.startswith(" "):
                current_tool = None
                continue
            if ":" in line:
                key, value = line.split(":", 1)
                key = key.strip().strip('"').strip("'")
                value = value.strip().strip('"').strip("'")
                if value:
                    tools[key] = value
                    current_tool = key
                else:
                    current_tool = key
    return tools


def collect_index_files(directory: Path | None, suffixes: tuple[str, ...]) -> list[Path]:
    if directory is None or not directory.exists() or not directory.is_dir():
        return []
    files: list[Path] = []
    for child in sorted(directory.iterdir()):
        if child.is_file() and child.name.endswith(suffixes):
            files.append(child)
    return files


def rel_path(kind: str, path: Path) -> str:
    return f"{kind}/{path.name}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", required=True)
    parser.add_argument("--source-fasta", required=True)
    parser.add_argument("--aligners", default="")
    parser.add_argument("--fasta", required=True, type=Path)
    parser.add_argument("--fai", required=True, type=Path)
    parser.add_argument("--bowtie2-dir", type=Path, default=None)
    parser.add_argument("--bwa-dir", type=Path, default=None)
    parser.add_argument("--versions", type=Path, nargs="*", default=[])
    parser.add_argument("--pipeline-version", default="0.1.0")
    parser.add_argument("--md5sums", type=Path, default=Path("md5sums.txt"))
    parser.add_argument("--manifest", type=Path, default=Path("manifest.json"))
    args = parser.parse_args()

    aligners = [item.strip() for item in args.aligners.split(",") if item.strip()]

    entries: list[tuple[str, Path]] = []
    entries.append((rel_path("fasta", args.fasta), args.fasta))
    entries.append((rel_path("fasta", args.fai), args.fai))

    bt2_files = collect_index_files(args.bowtie2_dir, (".bt2", ".bt2l"))
    for path in bt2_files:
        entries.append((rel_path("bowtie2", path), path))

    bwa_files = collect_index_files(args.bwa_dir, (".amb", ".ann", ".bwt", ".pac", ".sa"))
    for path in bwa_files:
        entries.append((rel_path("bwa", path), path))

    hashed: list[dict[str, object]] = []
    md5_lines: list[str] = []
    for rel, path in entries:
        checksum = md5_file(path)
        hashed.append(
            {
                "path": rel,
                "size": path.stat().st_size,
                "md5": checksum,
            }
        )
        md5_lines.append(f"{checksum}  {rel}")

    args.md5sums.write_text("\n".join(md5_lines) + ("\n" if md5_lines else ""))

    sequence_count, total_length = parse_fai(args.fai)

    bt2_type = None
    if bt2_files:
        if any(path.name.endswith(".bt2l") for path in bt2_files):
            bt2_type = "large"
        elif any(path.name.endswith(".bt2") for path in bt2_files):
            bt2_type = "small"

    version_files = list(args.versions)
    tools = parse_versions(version_files)
    tools["ttf-index"] = args.pipeline_version

    manifest = {
        "sample": args.sample,
        "source_fasta": args.source_fasta,
        "aligners": aligners,
        "tool_versions": tools,
        "bowtie2_index_type": bt2_type,
        "sequence_count": sequence_count,
        "total_length": total_length,
        "files": hashed,
    }
    args.manifest.write_text(json.dumps(manifest, indent=2, sort_keys=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
