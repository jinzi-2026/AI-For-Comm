from pathlib import Path
import lzma
import shutil

root = Path(r"D:\github-upload\ai-for-comm-custom")
out = root / "deployment" / "modelscope_private"
if out.exists():
    raise SystemExit(f"Deployment directory already exists: {out}")
out.mkdir(parents=True)

for name in ("agents", "core", "knowledge", "prompts", "skills", "tools", "web"):
    shutil.copytree(root / name, out / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
for name in ("requirements.txt", "config.example.json", "main.py"):
    shutil.copy2(root / name, out / name)

assets = out / "platform_assets" / "bailian"
assets.mkdir(parents=True)
source_assets = root / "platform_assets" / "bailian"
shutil.copytree(source_assets / "skills", assets / "skills")
for name in ("catalog-export.json", "manifest.json"):
    shutil.copy2(source_assets / name, assets / name)
archive = assets / "search.sqlite3.xz"
with (source_assets / "search.sqlite3").open("rb") as src, lzma.open(archive, "wb", preset=0) as dst:
    shutil.copyfileobj(src, dst, length=16 * 1024 * 1024)
compressed_size = archive.stat().st_size
with archive.open("rb") as src:
    for index in range(100):
        chunk = src.read(40 * 1024 * 1024)
        if not chunk:
            break
        (assets / f"search.sqlite3.xz.part-{index:02d}").write_bytes(chunk)
archive.unlink()

for forbidden in ("config.json", "outputs", "logs", ".git", ".env"):
    assert not (out / forbidden).exists(), forbidden
print(out)
print("compressed_index_bytes=", compressed_size)
print("package_bytes=", sum(p.stat().st_size for p in out.rglob("*") if p.is_file()))
