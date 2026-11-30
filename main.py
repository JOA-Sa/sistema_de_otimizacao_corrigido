import sys
import os
import webbrowser
import winreg
from pathlib import Path

from core.admin_utils import is_admin, request_admin_elevation, enable_memory_privileges

WEBVIEW2_CLIENT_ID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
WEBVIEW2_DOWNLOAD = "https://developer.microsoft.com/microsoft-edge/webview2/"


def has_webview2_runtime():
    """Check the Evergreen WebView2 Runtime registration in common registry views."""
    registry_views = (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY)
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in registry_views:
            key_path = "SOFTWARE\\Microsoft\\EdgeUpdate\\Clients\\" + WEBVIEW2_CLIENT_ID
            try:
                with winreg.OpenKey(hive, key_path, 0, winreg.KEY_READ | view) as key:
                    version, _ = winreg.QueryValueEx(key, "pv")
                if version and version != "0.0.0.0":
                    return True
            except OSError:
                continue
    return False


def show_webview2_requirement():
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(
            "Componente do navegador necessário",
            "O Microsoft Edge WebView2 Runtime não foi encontrado.\n\n"
            "Instale o Runtime gratuito e abra o Command Center Boost novamente.",
        )
        root.destroy()
        webbrowser.open(WEBVIEW2_DOWNLOAD)
    except Exception:
        pass


def run_frontend(user_profile_path=None):
    import webview
    from ui.web_api import SystemAPI

    app_root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    page = app_root / "frontend" / "index.html"
    if not page.is_file():
        raise FileNotFoundError("A interface do Command Center Boost não foi encontrada.")

    api = SystemAPI(user_profile_path=user_profile_path)
    window = webview.create_window(
        "Command Center Boost",
        url=page.as_uri(),
        js_api=api,
        width=1380,
        height=920,
        min_size=(980, 680),
        background_color="#0b0d12",
        text_select=True,
    )
    api._set_window(window)
    webview.start(gui="edgechromium", debug=False)


def main():
    user_profile_path = os.environ.get("USERPROFILE", "")
    for index, argument in enumerate(sys.argv[1:]):
        if argument == "--user-profile" and index + 2 <= len(sys.argv[1:]):
            user_profile_path = sys.argv[index + 2]
            break
    if user_profile_path:
        user_profile_path = os.path.abspath(user_profile_path)

    if not has_webview2_runtime():
        show_webview2_requirement()
        return

    if not is_admin():
        extra_args = ["--user-profile", user_profile_path] if user_profile_path else []
        if not request_admin_elevation(extra_args=extra_args):
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None, "O Windows não autorizou a abertura como administrador. "
                "Abra o aplicativo novamente para tentar de novo.", "Command Center Boost", 0x30
            )
            raise SystemExit(1)
        return
    else:
        enable_memory_privileges()

    run_frontend(user_profile_path=user_profile_path or None)


if __name__ == "__main__":
    main()
