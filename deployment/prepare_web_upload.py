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
PART_SIZE = 9 * 1024 * 1024

if TARGET.exists():
    shutil.rmtree(TARGET)
TARGET.mkdir(parents=True)

archive = TARGET / "app.tar.xz"
with tarfile.open(archive, "w:xz", preset=6) as bundle:
    for path in sorted(SOURCE.rglob("*")):
        if path.is_file():
            bundle.add(path, arcname=path.relative_to(SOURCE).as_posix())

parts = []
with archive.open("rb") as stream:
    index = 0
    while chunk := stream.read(PART_SIZE):
        part = TARGET / f"app-small.tar.xz.part-{index:02d}"
        part.write_bytes(chunk)
        parts.append(part)
        index += 1
archive.unlink()

(TARGET / "docker-assemble.py").write_text(
    '''from pathlib import Path
import io
import lzma
import tarfile

source = Path("/tmp")
target = Path("/app")
target.mkdir(parents=True, exist_ok=True)
parts = sorted(source.glob("app-small.tar.xz.part-*"))
if not parts:
    raise RuntimeError("Missing application archive parts")
with lzma.LZMAFile(io.BytesIO(b"".join(p.read_bytes() for p in parts))) as stream:
    with tarfile.open(fileobj=stream, mode="r|") as bundle:
        bundle.extractall(target, filter="data")
print(f"Restored application from {len(parts)} archive parts")
''',
    encoding="utf-8",
)

(TARGET / "Dockerfile").write_text(
    '''FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \\
    PYTHONDONTWRITEBYTECODE=1 \\
    MPLBACKEND=Agg \\
    PORT=7860 \\
    AI_COMM_DATA_DIR=/mnt/workspace \\
    AI_COMM_CONFIG_PATH=/mnt/workspace/config.json

WORKDIR /app
COPY docker-assemble.py /tmp/docker-assemble.py
COPY app-small.tar.xz.part-* /tmp/
RUN python /tmp/docker-assemble.py \\
    && pip install --no-cache-dir -r /app/requirements.txt \\
    && apt-get update \\
    && apt-get install -y --no-install-recommends fonts-noto-cjk iverilog yosys \\
    && rm -rf /var/lib/apt/lists/* /tmp/docker-assemble.py /tmp/app-small.tar.xz.part-* \\
    && chmod +x /app/docker-entrypoint.sh

EXPOSE 7860
ENTRYPOINT ["/app/docker-entrypoint.sh"]
''',
    encoding="utf-8",
)

(TARGET / "README.md").write_text(
    "# AI for Comm 私有创空间\n\n本仓库使用归档分卷承载完整独立版项目。Docker 构建时自动还原目录；运行需要密文变量 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`。\n",
    encoding="utf-8",
)

print(f"Created {len(parts)} archive parts")
for part in parts:
    digest = hashlib.sha256(part.read_bytes()).hexdigest()
    print(f"{part.name}: {part.stat().st_size} bytes, sha256={digest}")
