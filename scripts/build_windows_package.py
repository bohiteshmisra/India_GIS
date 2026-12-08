"""Build the Windows deployable: a self-contained zip with code, an offline wheelhouse
(Windows 64-bit wheels for Python 3.11, 3.12 and 3.13) and a ready-to-use .env.

  python scripts/build_windows_package.py --datagov-key <KEY> [--admin-key <KEY>] [--version 1.0.0]

Keys can also come from env vars DATAGOV_API_KEY / ADMIN_API_KEY. If no admin key is
given a strong random one is generated and printed. The zip contains secrets in .env:
distribute it privately and never commit it (dist/ is git-ignored).
"""
import argparse
import os
import secrets
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INCLUDE = ["app", "static", "scripts", "windows", "docs", "tests", "data/datagov_datasets.json",
           "run.py", "requirements.txt", "requirements-windows.txt", ".env.example", "README.md"]
PY_VERSIONS = ["3.11", "3.12", "3.13"]
CRLF_SUFFIXES = {".bat", ".ps1", ".config", ".txt"}


def download_wheels(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for v in PY_VERSIONS:
        print(f"-- wheels for Python {v} win_amd64")
        subprocess.check_call([sys.executable, "-m", "pip", "download", "-q", "--dest", str(dest),
                               "--only-binary=:all:", "--platform", "win_amd64", "--python-version", v,
                               "--implementation", "cp", "-r", str(ROOT / "requirements-windows.txt")])
    # pip/setuptools so the venv can be upgraded offline too
    subprocess.check_call([sys.executable, "-m", "pip", "download", "-q", "--dest", str(dest),
                           "--only-binary=:all:", "pip", "setuptools", "wheel"])


def write_env(path: Path, datagov_key: str, admin_key: str) -> None:
    lines = []
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.startswith("ADMIN_API_KEY="):
            line = f"ADMIN_API_KEY={admin_key}"
        elif line.startswith("DATAGOV_API_KEY="):
            line = f"DATAGOV_API_KEY={datagov_key}"
        lines.append(line)
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")


INSTALL_TXT = """India GIS Data Portal {version} - Windows deployable
=====================================================

Contents
  app\\, static\\, scripts\\   portal code and map client
  wheelhouse\\              all Python packages (offline install, no internet needed)
  windows\\                 install / run / service / IIS / backup scripts
  docs\\                    approach document and integration API specification
  .env                     configuration - contains your API keys, keep private

Requirements
  Windows 10/11 or Windows Server 2019/2022 (64-bit)
  Python 3.11, 3.12 or 3.13 (64-bit) from https://www.python.org/downloads/windows/
    - tick "Add python.exe to PATH" during setup

Install
  1. Unzip to a permanent folder, e.g. C:\\IndiaGIS
  2. Double-click windows\\install.bat   (or: windows\\install.bat --demo  to load sample data)
     Packages install from wheelhouse\\ - no internet required for setup.
  3. Start:  windows\\run.bat   then open http://localhost:8080   (API docs: /docs)
  4. Run as a Windows service (PowerShell as Administrator):
       Set-ExecutionPolicy -Scope Process Bypass
       .\\windows\\install_service.ps1 -OpenFirewall
     (needs tools\\nssm.exe - downloaded automatically, or copy it there manually)

Configuration (.env, already filled in)
  DATAGOV_API_KEY  data.gov.in key - set
  ADMIN_API_KEY    key for POST /api/v1/ingest/* and /api/v1/refresh/* - set (header X-API-Key)
  HTTP_PROXY       set if the server reaches the internet through a proxy
  Live data hosts to allow outbound HTTPS: api.open-meteo.com, power.larc.nasa.gov, api.data.gov.in

Next
  - Load LGD hierarchy, boundaries and Census data: see README.md "Loading real data"
  - Map data.gov.in datasets in data\\datagov_datasets.json (set resource_id, enabled=true),
    then: curl -X POST -H "X-API-Key: <ADMIN_API_KEY>" http://localhost:8080/api/v1/refresh/datagov
  - Verify: windows\\verify.bat
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--datagov-key", default=os.environ.get("DATAGOV_API_KEY", ""))
    ap.add_argument("--admin-key", default=os.environ.get("ADMIN_API_KEY", ""))
    ap.add_argument("--version", default="1.0.0")
    ap.add_argument("--skip-wheels", action="store_true")
    a = ap.parse_args()
    admin_key = a.admin_key or secrets.token_urlsafe(32)

    name = f"IndiaGIS_Portal_Windows_v{a.version}"
    stage = ROOT / "dist" / name
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    for item in INCLUDE:
        src = ROOT / item
        dst = stage / item
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.db*"))
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    for d in ("logs", "backups", "tools"):
        (stage / d).mkdir(exist_ok=True)
    write_env(stage / ".env", a.datagov_key, admin_key)
    (stage / "INSTALL.txt").write_text(INSTALL_TXT.format(version=a.version), encoding="utf-8")
    if not a.skip_wheels:
        download_wheels(stage / "wheelhouse")

    for f in stage.rglob("*"):  # Windows line endings for scripts and text
        if f.is_file() and f.suffix.lower() in CRLF_SUFFIXES and "wheelhouse" not in f.parts:
            data = f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            f.write_bytes(data)

    zpath = ROOT / "dist" / f"{name}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(stage.rglob("*")):
            arc = Path(name) / f.relative_to(stage)
            if f.is_dir():
                continue
            z.write(f, arc)
    print(f"built {zpath} ({zpath.stat().st_size / 1e6:.1f} MB)")
    if not a.admin_key:
        print(f"generated ADMIN_API_KEY = {admin_key}")


if __name__ == "__main__":
    main()
