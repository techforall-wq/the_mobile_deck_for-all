"""Emplacements des données et des ressources (mode script ou .exe PyInstaller)."""
import os
import sys
from pathlib import Path

from . import APP_NAME


def data_dir() -> Path:
    env = os.environ.get("NEXUS_DATA_DIR")
    if env:
        p = Path(env)
    elif os.name == "nt":
        p = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
    else:
        p = Path.home() / ".nexusdeck"
    p.mkdir(parents=True, exist_ok=True)
    return p


def resource_dir() -> Path:
    """Dossier contenant les ressources embarquées (web/, scan_apps.ps1)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def web_dir() -> Path:
    r = resource_dir()
    for cand in (r / "web", r.parent / "web"):
        if (cand / "index.html").exists():
            return cand
    return r / "web"


def ps_script() -> Path:
    r = resource_dir()
    for cand in (r / "scan_apps.ps1", r / "nexus" / "scan_apps.ps1", Path(__file__).parent / "scan_apps.ps1"):
        if cand.exists():
            return cand
    return Path(__file__).parent / "scan_apps.ps1"


def executable_command() -> list:
    """Commande permettant de relancer le compagnon (utilisée pour le démarrage automatique)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--background"]
    script = Path(__file__).resolve().parent.parent / "nexus_companion.py"
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    return [str(pyw if pyw.exists() else py), str(script), "--background"]
