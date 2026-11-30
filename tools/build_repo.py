#!/usr/bin/env python3
"""Impacchetta ogni estensione in ``extensions/`` e genera ``index.json``.

Il risultato (cartella ``dist/``) e' un "Remote Repository" statico per
Blender 4.2+: basta pubblicarlo (GitHub Pages) e aggiungerne l'URL in
Preferenze > Get Extensions > Repositories.

Uso:  python tools/build_repo.py [--out dist]
"""

import argparse
import hashlib
import json
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = ROOT / "extensions"
SKIP = {"__pycache__", ".DS_Store"}
COPY_KEYS = (
    "id", "schema_version", "name", "version", "tagline", "maintainer", "type",
    "tags", "blender_version_min", "blender_version_max", "license", "website",
    "permissions", "platforms",
)


def build_one(ext: Path, out: Path) -> dict:
    manifest = tomllib.loads((ext / "blender_manifest.toml").read_text(encoding="utf-8"))
    for key in ("id", "version", "name", "tagline", "maintainer", "type", "blender_version_min", "license"):
        if key not in manifest:
            sys.exit(f"{ext.name}: manca '{key}' in blender_manifest.toml")
    if manifest["id"] != ext.name:
        sys.exit(f"{ext.name}: l'id del manifest ({manifest['id']}) deve coincidere con il nome della cartella")

    archive = out / f"{manifest['id']}-{manifest['version']}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(ext.rglob("*")):
            if f.is_file() and not (set(f.relative_to(ext).parts) & SKIP) and f.suffix != ".pyc":
                zf.write(f, f.relative_to(ext).as_posix())

    data = archive.read_bytes()
    entry = {k: manifest[k] for k in COPY_KEYS if k in manifest}
    entry.update({
        "archive_url": f"./{archive.name}",
        "archive_size": len(data),
        "archive_hash": "sha256:" + hashlib.sha256(data).hexdigest(),
    })
    return entry


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "dist"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    entries = []
    for ext in sorted(p for p in EXT_DIR.iterdir() if (p / "blender_manifest.toml").exists()):
        entries.append(build_one(ext, out))
        print(f"  {entries[-1]['id']} {entries[-1]['version']}")

    index = {"version": "v1", "blocklist": [], "data": entries}
    (out / "index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8")

    rows = "\n".join(
        f"<li><b>{e['name']}</b> {e['version']} &mdash; {e['tagline']} "
        f"(<a href='{e['archive_url']}'>zip</a>)</li>" for e in entries
    )
    (out / "index.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>Studio Reclame - estensioni Blender</title>"
        "<h1>Estensioni Blender</h1>"
        "<p>In Blender: Preferenze &gt; Get Extensions &gt; Repositories &gt; + &gt; Add Remote Repository, "
        "URL: <code>index.json</code> di questa pagina.</p>"
        f"<ul>{rows}</ul>",
        encoding="utf-8",
    )
    print(f"index.json con {len(entries)} estensioni in {out}")


if __name__ == "__main__":
    main()
