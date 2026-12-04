from __future__ import annotations

import hashlib
import io
import lzma
from pathlib import Path
import shutil
import tarfile

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "modelscope_private"
TARGET = ROOT / "modelscope_upload"
RESTORED = ROOT / ".verify_web_upload"

if RESTORED.exists():
    shutil.rmtree(RESTORED)
RESTORED.mkdir()
parts = sorted(TARGET.glob("app-small.tar.xz.part-*"))
with lzma.LZMAFile(io.BytesIO(b"".join(p.read_bytes() for p in parts))) as stream:
    with tarfile.open(fileobj=stream, mode="r|") as bundle:
        bundle.extractall(RESTORED, filter="data")


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()

source_files = {p.relative_to(SOURCE).as_posix(): p for p in SOURCE.rglob("*") if p.is_file()}
restored_files = {p.relative_to(RESTORED).as_posix(): p for p in RESTORED.rglob("*") if p.is_file()}
assert source_files.keys() == restored_files.keys(), "Archive file list differs"
for name, source in source_files.items():
    assert digest(source) == digest(restored_files[name]), f"Hash mismatch: {name}"
print(f"Verified {len(source_files)} restored files with identical SHA-256 hashes")
shutil.rmtree(RESTORED)
