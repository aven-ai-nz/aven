
try:
    import webview
except ModuleNotFoundError as error:
    if error.name != "webview":
        raise
    raise SystemExit(
        "pywebview is required. Install it with: python -m pip install pywebview"
    ) from error


WEBSITE_URL = "https://aven-ai-nz.github.io/aven/"


def main() -> None:
    webview.create_window(
        "Aven AI",
        WEBSITE_URL,
        width=1280,
        height=800,
        min_size=(640, 480),
    )
    webview.start()


if __name__ == "__main__":
    main()
