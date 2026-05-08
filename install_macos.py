#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

APP = "mplay"
HOME = Path.home()
BIN_DIR = HOME / ".local" / "bin"
CONFIG_DIR = HOME / ".config" / APP
DATA_DIR = HOME / ".local" / "share" / APP
STATE_DIR = HOME / ".local" / "state" / APP
LOG_DIR = STATE_DIR / "logs"
MUSIC_DIR = HOME / "Music" / APP
TRACKS_DIR = MUSIC_DIR / "tracks"
CACHE_DIR = MUSIC_DIR / "cache"
VENV_DIR = DATA_DIR / "venv"
MARKER_BEGIN = "# >>> mplay PATH >>>"
MARKER_END = "# <<< mplay PATH <<<"


def run(cmd: list[str], *, check: bool = True, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(cmd))
    proc = subprocess.run(cmd, text=True, cwd=cwd, check=False)
    if check and proc.returncode != 0:
        raise SystemExit(proc.returncode)
    return proc


def capture(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, text=True, capture_output=True, check=False)
    return (proc.stdout or proc.stderr).strip()


def require_macos() -> None:
    if platform.system() != "Darwin":
        print("mplay targets macOS playback. Build and commit from Windows is fine, but install_macos.py must run on the Mac.")
        raise SystemExit(2)


def brew_path() -> Path | None:
    preferred = Path("/opt/homebrew/bin/brew") if platform.machine() == "arm64" else Path("/usr/local/bin/brew")
    if preferred.exists():
        return preferred
    found = shutil.which("brew")
    return Path(found) if found else None


def install_homebrew() -> None:
    command = '/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
    print("Installing Homebrew with the official command from https://brew.sh/")
    run(["/bin/bash", "-c", command])


def ensure_brew(args: argparse.Namespace) -> Path:
    brew = brew_path()
    if brew:
        return brew
    print("Homebrew is required for mpv and yt-dlp.")
    print('Official install command:')
    print('/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"')
    if not args.install_homebrew:
        raise SystemExit("Re-run with --install-homebrew to let this installer run that command.")
    install_homebrew()
    brew = brew_path()
    if not brew:
        raise SystemExit("Homebrew installation finished, but brew was not found on PATH.")
    return brew


def brew_installed(brew: Path, package: str) -> bool:
    return subprocess.run([str(brew), "list", package], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def ensure_system_deps(brew: Path, upgrade: bool) -> None:
    packages = ["mpv", "yt-dlp", "python@3.12", "switchaudio-osx"]
    missing = [pkg for pkg in packages if not brew_installed(brew, pkg)]
    if missing:
        run([str(brew), "install", *missing])
    if upgrade:
        run([str(brew), "upgrade", *packages], check=False)


def python_bin(brew: Path) -> str:
    candidates = [
        str(brew.parent / "python3.12"),
        shutil.which("python3.12"),
        shutil.which("python3.11"),
        shutil.which("python3"),
    ]
    for candidate in candidates:
        if candidate:
            version = capture([candidate, "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"])
            try:
                major, minor = [int(part) for part in version.split(".")[:2]]
                if (major, minor) >= (3, 11):
                    return candidate
            except ValueError:
                continue
    raise SystemExit("Python 3.11+ not found after dependency installation.")


def ensure_dirs() -> None:
    for path in (BIN_DIR, CONFIG_DIR, DATA_DIR, STATE_DIR, LOG_DIR, MUSIC_DIR, TRACKS_DIR, CACHE_DIR):
        path.mkdir(parents=True, exist_ok=True)


def stop_daemon() -> None:
    shim = BIN_DIR / "mplay"
    if shim.exists():
        run([str(shim), "daemon", "stop"], check=False)


def create_venv(py: str) -> None:
    if not (VENV_DIR / "bin" / "python").exists():
        run([py, "-m", "venv", str(VENV_DIR)])
    vpy = VENV_DIR / "bin" / "python"
    run([str(vpy), "-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel"])
    run([str(vpy), "-m", "pip", "install", "-e", "."], cwd=Path(__file__).resolve().parent)


def write_shims() -> None:
    for name in ("mplay", "mplayd"):
        target = VENV_DIR / "bin" / name
        shim = BIN_DIR / name
        shim.write_text(f"#!/bin/sh\nexec \"{target}\" \"$@\"\n", encoding="utf-8")
        shim.chmod(0o755)


def ensure_path() -> bool:
    block = f"{MARKER_BEGIN}\nexport PATH=\"$HOME/.local/bin:$PATH\"\n{MARKER_END}\n"
    changed = False
    for profile in (HOME / ".zprofile", HOME / ".zshrc"):
        text = profile.read_text(encoding="utf-8") if profile.exists() else ""
        if MARKER_BEGIN in text and MARKER_END in text:
            continue
        profile.write_text((text.rstrip() + "\n\n" + block).lstrip(), encoding="utf-8")
        changed = True
    return changed


def health_check() -> None:
    checks = [
        ["mpv", "--version"],
        ["yt-dlp", "--version"],
        [str(VENV_DIR / "bin" / "python"), "-c", "import mplay; print(mplay.__version__)"],
        [str(BIN_DIR / "mplay"), "--version"],
    ]
    for cmd in checks:
        run(cmd)


def uninstall(purge_data: bool) -> None:
    stop_daemon()
    for shim in (BIN_DIR / "mplay", BIN_DIR / "mplayd"):
        shim.unlink(missing_ok=True)
    if VENV_DIR.exists():
        shutil.rmtree(VENV_DIR)
    if purge_data:
        answer = input("Remove config, database, logs, and ~/Music/mplay? Type 'purge mplay data' to confirm: ")
        if answer == "purge mplay data":
            for path in (CONFIG_DIR, DATA_DIR, STATE_DIR, MUSIC_DIR):
                if path.exists():
                    shutil.rmtree(path)
        else:
            print("Purge cancelled; user data kept.")
    print("Uninstall complete. Database/config/music were kept unless --purge-data was confirmed.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Install or update mplay on macOS.")
    parser.add_argument("--yes", action="store_true", help="Assume yes for safe installer actions.")
    parser.add_argument("--install-homebrew", action="store_true", help="Install Homebrew using the official command.")
    parser.add_argument("--upgrade-system-deps", action="store_true", help="Run targeted brew upgrades for mplay dependencies.")
    parser.add_argument("--restart-daemon", action="store_true", help="Restart mplayd after updating.")
    parser.add_argument("--uninstall", action="store_true", help="Remove shims and venv, keeping user data.")
    parser.add_argument("--purge-data", action="store_true", help="With --uninstall, also remove config, database, logs, and music after confirmation.")
    args = parser.parse_args()

    require_macos()
    if args.uninstall:
        uninstall(args.purge_data)
        return

    brew = ensure_brew(args)
    ensure_system_deps(brew, args.upgrade_system_deps)
    ensure_dirs()
    stop_daemon()
    create_venv(python_bin(brew))
    write_shims()
    changed_path = ensure_path()
    health_check()
    if args.restart_daemon:
        run([str(BIN_DIR / "mplay"), "daemon", "start"])

    print("\nInstall complete.")
    if changed_path:
        print("Run: source ~/.zprofile  (or open a new shell)")
    print("Next commands:")
    print("  mplay doctor")
    print("  mplay")
    print("  mplay play 'https://www.youtube.com/watch?v=dS18Ulm7MmM&list=RDdS18Ulm7MmM&start_radio=1'")


if __name__ == "__main__":
    main()
