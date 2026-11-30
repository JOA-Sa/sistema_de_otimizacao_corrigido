"""Abra o painel a partir do fonte com recarga ao salvar HTML, CSS ou JS."""

import os
import time
from pathlib import Path


FRONTEND = Path(__file__).resolve().parent / "frontend"
ASSETS = tuple(FRONTEND / name for name in ("index.html", "styles.css", "app.js"))


def asset_version():
    return tuple(path.stat().st_mtime_ns for path in ASSETS)


def watch(window):
    previous = asset_version()
    while True:
        time.sleep(0.5)
        try:
            current = asset_version()
        except FileNotFoundError:
            continue
        if current != previous:
            window.evaluate_js("window.location.reload()")
            previous = current


def main():
    import webview
    from ui.web_api import SystemAPI

    api = SystemAPI(user_profile_path=os.environ.get("USERPROFILE"))
    window = webview.create_window(
        "Command Center Boost | Desenvolvimento",
        url=ASSETS[0].as_uri(),
        js_api=api,
        width=1380,
        height=920,
        min_size=(980, 680),
        background_color="#0b0d12",
        text_select=True,
    )
    api._set_window(window)
    webview.start(watch, window, gui="edgechromium")


if __name__ == "__main__":
    main()
