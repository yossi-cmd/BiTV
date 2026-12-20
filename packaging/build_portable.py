#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "packaging" / "cache"
DIST = ROOT / "dist"

PYTHON_RELEASE = "20261215"
PYTHON_VERSION = "3.12.16"
NODE_VERSION = "22.24.0"

COPY_NAMES = [
    ".env.example",
    "README.md",
    "apps/api/app",
    "apps/api/requirements.txt",
    "apps/desktop/bitv_desktop",
    "apps/desktop/requirements.txt",
    "apps/web/package.json",
    "apps/web/package-lock.json",
    "apps/web/next.config.ts",
    "apps/web/tsconfig.json",
    "apps/web/src",
    "apps/web/public",
    "apps/web/.env.local",
    "poc/bitv_poc",
    "poc/requirements.txt",
]


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    print(f"Downloading {url}")
    urllib.request.urlretrieve(url, dest)
    return dest


def extract_tar(archive: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(dest)


def extract_zip(archive: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(dest)


def copy_item(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
    else:
        shutil.copy2(src, dst)


def copy_payload(payload: Path) -> None:
    if payload.exists():
        shutil.rmtree(payload)
    payload.mkdir(parents=True)
    for name in COPY_NAMES:
        src = ROOT / name
        if src.exists():
            copy_item(src, payload / name)
    env = ROOT / ".env"
    if env.exists():
        shutil.copy2(env, payload / ".env")
    poc_env = ROOT / "poc" / ".env"
    if poc_env.exists():
        copy_item(poc_env, payload / "poc" / ".env")
    session = ROOT / "poc" / "data" / "bitv.session"
    if session.exists():
        copy_item(session, payload / "poc" / "data" / "bitv.session")
    db = ROOT / "data" / "bitv.db"
    if db.exists():
        copy_item(db, payload / "data" / "bitv.db")
    apk_src = ROOT / "apps" / "google-tv" / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
    if apk_src.exists():
        copy_item(apk_src, payload / "releases" / "BiTV-TV.apk")
    elif (ROOT / "releases" / "BiTV-TV.apk").exists():
        copy_item(ROOT / "releases" / "BiTV-TV.apk", payload / "releases" / "BiTV-TV.apk")


def slim_web(
    web: Path,
    npm: str | None,
    env: dict[str, str] | None = None,
    npm_platform: tuple[str, str] | None = None,
) -> None:
    if npm and (web / "node_modules").exists():
        npm_path = str(Path(npm).resolve())
        command = [npm_path, "prune", "--omit=dev", "--ignore-scripts"]
        if npm_platform:
            command.extend([f"--os={npm_platform[0]}", f"--cpu={npm_platform[1]}"])
        subprocess.check_call(command, cwd=web, env=env)
    cache = web / ".next" / "cache"
    if cache.exists():
        shutil.rmtree(cache)
    for folder in (web / "node_modules", web / ".next"):
        if not folder.exists():
            continue
        for mapped in folder.rglob("*.map"):
            mapped.unlink(missing_ok=True)


def slim_payload(
    payload: Path,
    npm: str | None,
    env: dict[str, str] | None = None,
    npm_platform: tuple[str, str] | None = None,
) -> None:
    slim_web(payload / "apps" / "web", npm, env, npm_platform)
    node_include = payload / "runtime" / "node" / "include"
    if node_include.exists():
        shutil.rmtree(node_include)


def install_python_packages(python_bin: Path, payload: Path) -> None:
    subprocess.check_call([str(python_bin), "-m", "pip", "install", "--upgrade", "pip"])
    subprocess.check_call(
        [
            str(python_bin),
            "-m",
            "pip",
            "install",
            "-r",
            str(payload / "apps" / "api" / "requirements.txt"),
            "-r",
            str(payload / "apps" / "desktop" / "requirements.txt"),
        ]
    )


def write_mac_app(app_dir: Path, payload: Path) -> None:
    contents = app_dir / "Contents"
    macos = contents / "MacOS"
    resources = contents / "Resources"
    if app_dir.exists():
        shutil.rmtree(app_dir)
    macos.mkdir(parents=True)
    resources.mkdir(parents=True)
    shutil.move(str(payload), str(resources / "payload"))
    launcher = macos / "BiTV"
    source = ROOT / "packaging" / "mac_launcher.c"
    compiled = subprocess.run(
        ["clang", "-arch", "arm64", "-O2", "-o", str(launcher), str(source)],
        capture_output=True,
        text=True,
        check=False,
    )
    if compiled.returncode != 0:
        launcher.write_text(
            """#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../Resources/payload" && pwd)"
export BITV_ROOT="$ROOT"
export PATH="$ROOT/runtime/python/bin:$ROOT/runtime/node/bin:$PATH"
cd "$ROOT/apps/desktop"
exec "$ROOT/runtime/python/bin/python3" -m bitv_desktop
""",
            encoding="utf-8",
        )
        launcher.chmod(launcher.stat().st_mode | stat.S_IEXEC)
    subprocess.run(["xattr", "-cr", str(app_dir)], check=False)
    subprocess.run(["codesign", "--force", "--deep", "-s", "-", str(app_dir)], check=False)
    (contents / "Info.plist").write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>BiTV</string>
  <key>CFBundleDisplayName</key><string>BiTV</string>
  <key>CFBundleIdentifier</key><string>tv.bitv.desktop</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleExecutable</key><string>BiTV</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
""",
        encoding="utf-8",
    )


def build_mac() -> Path:
    work = DIST / "mac-work"
    payload = work / "payload"
    copy_payload(payload)

    py_archive = download(
        f"https://github.com/astral-sh/python-build-standalone/releases/download/{PYTHON_RELEASE}/cpython-{PYTHON_VERSION}+{PYTHON_RELEASE}-aarch64-apple-darwin-install_only.tar.gz",
        CACHE / "python-mac-arm64.tar.gz",
    )
    node_archive = download(
        f"https://nodejs.org/dist/v{NODE_VERSION}/node-v{NODE_VERSION}-darwin-arm64.tar.gz",
        CACHE / "node-mac-arm64.tar.gz",
    )
    extract_tar(py_archive, payload / "runtime" / "python-extract")
    extracted_python = payload / "runtime" / "python-extract" / "python"
    shutil.move(str(extracted_python), str(payload / "runtime" / "python"))
    shutil.rmtree(payload / "runtime" / "python-extract")

    extract_tar(node_archive, payload / "runtime" / "node-extract")
    extracted_node = next((payload / "runtime" / "node-extract").glob("node-v*"))
    shutil.move(str(extracted_node), str(payload / "runtime" / "node"))
    shutil.rmtree(payload / "runtime" / "node-extract")

    python_bin = payload / "runtime" / "python" / "bin" / "python3"
    install_python_packages(python_bin, payload)

    npm = payload / "runtime" / "node" / "bin" / "npm"
    env = os.environ.copy()
    env["PATH"] = f"{payload / 'runtime' / 'node' / 'bin'}:{env.get('PATH', '')}"
    subprocess.check_call([str(npm), "ci"], cwd=payload / "apps" / "web", env=env)
    subprocess.check_call([str(npm), "run", "build"], cwd=payload / "apps" / "web", env=env)
    slim_payload(payload, str(npm), env)

    app_dir = DIST / "BiTV.app"
    write_mac_app(app_dir, payload)
    shutil.rmtree(work, ignore_errors=True)
    print(f"Mac app: {app_dir}")
    return app_dir


def write_windows_launcher(folder: Path) -> None:
    (folder / "BiTV.bat").write_text(
        """@echo off
setlocal
cd /d "%~dp0"
set "BITV_ROOT=%~dp0"
set "PATH=%~dp0runtime\\python;%~dp0runtime\\python\\Scripts;%~dp0runtime\\node;%PATH%"
if not exist "%~dp0runtime\\python\\Lib\\site-packages\\fastapi" (
  if exist "%~dp0runtime\\wheels" (
    "%~dp0runtime\\python\\python.exe" -m pip install --find-links "%~dp0runtime\\wheels" -r "%~dp0apps\\api\\requirements.txt" -r "%~dp0apps\\desktop\\requirements.txt"
  ) else (
    "%~dp0runtime\\python\\python.exe" -m pip install -r "%~dp0apps\\api\\requirements.txt" -r "%~dp0apps\\desktop\\requirements.txt"
  )
)
if not exist "%~dp0apps\\web\\node_modules\\next" (
  pushd "%~dp0apps\\web"
  "%~dp0runtime\\node\\npm.cmd" ci
  popd
)
if not exist "%~dp0apps\\web\\.next\\BUILD_ID" (
  pushd "%~dp0apps\\web"
  "%~dp0runtime\\node\\npm.cmd" run build
  popd
)
cd /d "%~dp0apps\\desktop"
"%~dp0runtime\\python\\python.exe" -m bitv_desktop
""",
        encoding="utf-8",
    )


def build_windows() -> Path:
    folder = DIST / "BiTV-Windows"
    copy_payload(folder)
    py_archive = download(
        f"https://github.com/astral-sh/python-build-standalone/releases/download/{PYTHON_RELEASE}/cpython-{PYTHON_VERSION}+{PYTHON_RELEASE}-x86_64-pc-windows-msvc-install_only.tar.gz",
        CACHE / "python-win-x64.tar.gz",
    )
    node_archive = download(
        f"https://nodejs.org/dist/v{NODE_VERSION}/node-v{NODE_VERSION}-win-x64.zip",
        CACHE / "node-win-x64.zip",
    )
    extract_tar(py_archive, folder / "runtime" / "python-extract")
    extracted_python = folder / "runtime" / "python-extract" / "python"
    shutil.move(str(extracted_python), str(folder / "runtime" / "python"))
    shutil.rmtree(folder / "runtime" / "python-extract")

    extract_zip(node_archive, folder / "runtime" / "node-extract")
    extracted_node = next((folder / "runtime" / "node-extract").glob("node-v*"))
    shutil.move(str(extracted_node), str(folder / "runtime" / "node"))
    shutil.rmtree(folder / "runtime" / "node-extract")
    _prepare_windows_web(folder)
    _download_windows_wheels(folder)
    write_windows_launcher(folder)
    print(f"Windows folder: {folder}")
    return folder


def _host_npm() -> str | None:
    for candidate in (
        DIST / "BiTV.app" / "Contents" / "Resources" / "payload" / "runtime" / "node" / "bin" / "npm",
        Path("/opt/homebrew/bin/npm"),
        Path("/usr/local/bin/npm"),
    ):
        if candidate.exists():
            return str(candidate)
    return shutil.which("npm")


def _prepare_windows_web(folder: Path) -> None:
    npm = _host_npm()
    web = folder / "apps" / "web"
    env = os.environ.copy()
    if npm:
        env["PATH"] = f"{Path(npm).parent}:{env.get('PATH', '')}"
        subprocess.check_call([npm, "ci", "--os=win32", "--cpu=x64"], cwd=web, env=env)
    mac_build = DIST / "BiTV.app" / "Contents" / "Resources" / "payload" / "apps" / "web" / ".next"
    if mac_build.exists():
        dest = web / ".next"
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(mac_build, dest)
    slim_payload(folder, npm, env if npm else None, ("win32", "x64"))


def _download_windows_wheels(folder: Path) -> None:
    wheels = folder / "runtime" / "wheels"
    wheels.mkdir(parents=True, exist_ok=True)
    python_bin = sys.executable
    mac_python = DIST / "BiTV.app" / "Contents" / "Resources" / "payload" / "runtime" / "python" / "bin" / "python3"
    if mac_python.exists():
        python_bin = str(mac_python)
    command = [
        python_bin,
        "-m",
        "pip",
        "download",
        "-r",
        str(folder / "apps" / "api" / "requirements.txt"),
        "-r",
        str(folder / "apps" / "desktop" / "requirements.txt"),
        "-d",
        str(wheels),
        "--platform",
        "win_amd64",
        "--python-version",
        "3.12",
    ]
    subprocess.check_call(
        [
            python_bin,
            "-m",
            "pip",
            "wheel",
            "pyaes",
            "rsa",
            "pyasn1",
            "-w",
            str(wheels),
        ]
    )
    try:
        subprocess.check_call([*command, "--only-binary=:all:", "--find-links", str(wheels)])
    except subprocess.CalledProcessError:
        print("Windows wheels are partial; first launch can finish packages from the internet.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=["mac", "windows", "all"], default="mac")
    args = parser.parse_args()
    DIST.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    if args.target in {"mac", "all"}:
        if sys.platform != "darwin" or os.uname().machine != "arm64":
            raise SystemExit("Mac portable build currently supports Apple Silicon.")
        build_mac()
    if args.target in {"windows", "all"}:
        build_windows()


if __name__ == "__main__":
    main()
