"""Download and launch the latest Aven Windows release."""

import ctypes
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from tkinter import ttk
from typing import Callable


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
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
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


def install_aven(update_status: Callable[[str], None]) -> Path:
    if os.name != "nt":
        raise InstallerError("The Aven executable installer requires Windows.")

    update_status("Checking for the latest Aven release...")
    download_url = get_latest_exe()

    update_status("Installing pywebview...")
    install_pywebview()

    update_status("Finding your Desktop...")
    desktop = get_desktop_directory()
    desktop.mkdir(parents=True, exist_ok=True)

    update_status("Downloading Aven...")
    executable = download_exe(download_url, desktop)

    update_status("Starting Aven...")
    subprocess.Popen([str(executable)], cwd=str(desktop))
    return executable


def main() -> None:
    paper = "#f8f8f5"
    ink = "#20201e"
    muted = "#73736d"
    green = "#87b84a"

    root = tk.Tk()
    root.title("Aven Installer")
    root.geometry("500x390")
    root.resizable(False, False)
    root.configure(background=paper)

    if os.name == "nt":
        icon_path = Path(__file__).with_name("aven-logo.ico")
        if icon_path.exists():
            root.iconbitmap(str(icon_path))

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Aven.TFrame", background=paper)
    style.configure(
        "Aven.TButton",
        font=("Segoe UI Semibold", 11),
        padding=(24, 12),
        background=ink,
        foreground="#ffffff",
        borderwidth=0,
    )
    style.map(
        "Aven.TButton",
        background=[("active", "#383832"), ("disabled", "#73736d")],
        foreground=[("disabled", "#ffffff")],
    )
    style.configure(
        "Aven.Horizontal.TProgressbar",
        troughcolor="#e8e8e1",
        background=green,
        bordercolor=paper,
        lightcolor=green,
        darkcolor=green,
    )

    content = ttk.Frame(root, style="Aven.TFrame", padding=(38, 28))
    content.pack(fill="both", expand=True)

    brand = ttk.Frame(content, style="Aven.TFrame")
    brand.pack(pady=(0, 20))
    logo_path = Path(__file__).with_name("aven-logo.png")
    logo = tk.PhotoImage(file=str(logo_path)).subsample(2, 2)
    logo_widget = tk.Label(brand, image=logo, background=paper)
    logo_widget.image = logo
    logo_widget.pack(side="left", padx=(0, 9))
    tk.Label(
        brand,
        text="aven",
        background=paper,
        foreground=ink,
        font=("Segoe UI", 20, "bold"),
    ).pack(side="left")
    tk.Label(
        brand,
        text=".",
        background=paper,
        foreground="#769d35",
        font=("Segoe UI", 20, "bold"),
    ).pack(side="left")

    tk.Label(
        content,
        text="A little more possible.",
        background=paper,
        foreground=ink,
        font=("Segoe UI", 20, "bold"),
    ).pack()
    tk.Label(
        content,
        text="Install the latest Aven release for Windows.",
        background=paper,
        foreground=muted,
        font=("Segoe UI", 10),
    ).pack(pady=(8, 24))

    status_text = tk.StringVar(value="Ready to install")
    detail_text = tk.StringVar(
        value="This installs pywebview, downloads Aven to your Desktop, and opens it."
    )
    status_label = tk.Label(
        content,
        textvariable=status_text,
        background=paper,
        foreground=ink,
        font=("Segoe UI", 10, "bold"),
    )
    status_label.pack()
    detail_label = tk.Label(
        content,
        textvariable=detail_text,
        background=paper,
        foreground=muted,
        font=("Segoe UI", 9),
        wraplength=410,
        justify="center",
    )
    detail_label.pack(pady=(7, 0))

    progress = ttk.Progressbar(
        content,
        mode="indeterminate",
        style="Aven.Horizontal.TProgressbar",
        length=360,
    )
    events = queue.Queue()
    install_button = ttk.Button(
        content,
        text="Install Aven",
        style="Aven.TButton",
    )
    install_button.pack(pady=(24, 0))

    def install_worker() -> None:
        try:
            executable = install_aven(
                lambda message: events.put(("status", message))
            )
        except InstallerError as error:
            events.put(("error", str(error)))
        except subprocess.CalledProcessError as error:
            details = (error.stdout or "").strip()
            message = "Installing pywebview failed."
            if details:
                message = f"{message}\n\n{details[-1000:]}"
            events.put(("error", message))
        except OSError as error:
            events.put(("error", str(error)))
        else:
            events.put(("complete", str(executable)))

    def start_install() -> None:
        install_button.configure(state="disabled")
        status_text.set("Starting installer...")
        detail_text.set("This may take a few minutes.")
        progress.pack(fill="x", pady=(18, 0), before=install_button)
        progress.start(12)
        threading.Thread(target=install_worker, daemon=True).start()

    def process_events() -> None:
        while True:
            try:
                event, message = events.get_nowait()
            except queue.Empty:
                break

            if event == "status":
                status_text.set(message)
            elif event == "error":
                progress.stop()
                progress.pack_forget()
                status_text.set("Installation failed")
                status_label.configure(foreground="#a33b32")
                detail_text.set(message)
                install_button.configure(state="normal", text="Try again")
            elif event == "complete":
                progress.stop()
                progress.pack_forget()
                status_text.set("Aven is ready")
                status_label.configure(foreground="#658f2f")
                detail_text.set(f"Downloaded and opened: {message}")
                install_button.configure(text="Installed")

        root.after(100, process_events)

    install_button.configure(command=start_install)
    root.after(100, process_events)
    root.mainloop()


if __name__ == "__main__":
    main()
