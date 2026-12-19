"""Démarrage automatique avec Windows (clé Run de l'utilisateur courant, sans droits admin).

N'est activé que si l'utilisateur le demande (case de l'installateur, menu de la
zone de notification ou panneau PC). Peut être désactivé à tout moment.
"""
import subprocess
import sys

from .paths import executable_command

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "NexusDeck"


def supported() -> bool:
    return sys.platform == "win32"


def is_enabled() -> bool:
    if not supported():
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, VALUE)
            return True
    except OSError:
        return False


def set_enabled(enabled: bool) -> bool:
    if not supported():
        return False
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, VALUE, 0, winreg.REG_SZ, subprocess.list2cmdline(executable_command()))
        else:
            try:
                winreg.DeleteValue(k, VALUE)
            except FileNotFoundError:
                pass
    return is_enabled()
