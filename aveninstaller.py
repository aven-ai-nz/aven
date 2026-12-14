"""Download and launch the latest Aven Windows release."""

import ctypes
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


RELEASE_URL = "https://api.github.com/repos/aven-ai-nz/aven/releases/latest"


class InstallerError(RuntimeError):
    """An expected installer failure with a user-facing explanation."""


def get_latest_exe() -> str:
    request = urllib.request.Request(
        RELEASE_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "AvenInstaller",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            release = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise InstallerError(
                "The aven repository has no published release yet. "
                "Publish a GitHub release containing an .exe asset, then try again."
            ) from error
        raise InstallerError(
            f"GitHub could not provide the latest release (HTTP {error.code})."
        ) from error
    except urllib.error.URLError as error:
        raise InstallerError(f"Could not reach GitHub: {error.reason}") from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InstallerError("GitHub returned invalid release data.") from error

    if not isinstance(release, dict):
        raise InstallerError("GitHub returned an unexpected release response.")

    assets = release.get("assets")
    if not isinstance(assets, list):
        raise InstallerError("The latest GitHub release has no assets.")

    executable_assets = [
        asset
        for asset in assets
        if isinstance(asset, dict)
        and isinstance(asset.get("name"), str)
        and asset["name"].lower().endswith(".exe")
        and isinstance(asset.get("browser_download_url"), str)
    ]
    if not executable_assets:
        raise InstallerError(
            "The latest GitHub release does not contain a Windows .exe asset."
        )

    aven_assets = [
        asset for asset in executable_assets
        if asset["name"].lower() == "aven.exe"
    ]
    if len(aven_assets) == 1:
        asset = aven_assets[0]
    elif len(executable_assets) == 1:
        asset = executable_assets[0]
    else:
        names = ", ".join(asset["name"] for asset in executable_assets)
        raise InstallerError(
            "The latest release has multiple .exe assets and none is named "
            f"aven.exe: {names}"
        )

    download_url = asset["browser_download_url"]
    parsed_url = urllib.parse.urlparse(download_url)
    if parsed_url.scheme != "https" or parsed_url.hostname != "github.com":
        raise InstallerError("The release executable has an unexpected download URL.")

    return download_url


def get_desktop_directory() -> Path:
    if os.name != "nt":
        raise InstallerError("The Aven executable installer requires Windows.")

    desktop_path = ctypes.create_unicode_buffer(260)
    result = ctypes.windll.shell32.SHGetFolderPathW(
        None, 0x0010, None, 0, desktop_path
    )
    if result != 0:
        raise OSError(result, "Could not locate the Windows Desktop folder.")

    return Path(desktop_path.value)


def install_pywebview() -> None:
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "pywebview"],
        check=True,
    )


def download_exe(download_url: str, desktop: Path) -> Path:
    destination = desktop / "aven.exe"
    temporary_path = None

    try:
        with urllib.request.urlopen(download_url, timeout=120) as response:
            with tempfile.NamedTemporaryFile(
                dir=desktop,
                prefix=".aven-",
                suffix=".download",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    temporary_file.write(chunk)

        if temporary_path.stat().st_size == 0:
            raise InstallerError("GitHub returned an empty executable.")

        temporary_path.replace(destination)
        temporary_path = None
    except urllib.error.URLError as error:
        raise InstallerError(f"Could not download Aven: {error}") from error
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()

    return destination


def main() -> None:
    download_url = get_latest_exe()
    install_pywebview()

    desktop = get_desktop_directory()
    desktop.mkdir(parents=True, exist_ok=True)
    executable = download_exe(download_url, desktop)
    subprocess.Popen([str(executable)], cwd=str(desktop))
    print(f"Downloaded and launched {executable}")


if __name__ == "__main__":
    try:
        main()
    except InstallerError as error:
        print(f"Aven installer: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    except subprocess.CalledProcessError as error:
        print(f"Aven installer: pip install failed: {error}", file=sys.stderr)
        raise SystemExit(error.returncode) from error
    except OSError as error:
        print(f"Aven installer: {error}", file=sys.stderr)
        raise SystemExit(1) from error
