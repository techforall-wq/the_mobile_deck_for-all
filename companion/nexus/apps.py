"""Détection de TOUTES les applications du PC et bibliothèque « Mes applications ».

Sources (ordre de priorité en cas de doublon) :
  1. Raccourcis du menu Démarrer (.lnk, et .url des jeux : steam://, epic…)
  2. Toutes les applications du menu Démarrer (Get-StartApps : bureau + Microsoft Store + Xbox)
  3. Bureau (raccourcis et programmes portables .exe) et barre des tâches épinglée
  4. Jeux Steam (toutes les bibliothèques) et Epic Games
  5. Applications enregistrées (registre App Paths) et installées (désinstallation)
  6. %LOCALAPPDATA%\\Programs, Program Files, Program Files (x86)
  7. Applications ouvertes au moins une fois pendant que NEXUS DECK tournait
  8. Applications ajoutées à la main (bouton « Parcourir »)

Le téléphone ne peut lancer qu'une application de cette liste, désignée par son id.
Exclus par sécurité : invites de commandes, PowerShell, terminaux, éditeur du registre, interpréteurs.
"""
import asyncio
import glob
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time

from .paths import ps_script
from .storage import load_json, save_json

log = logging.getLogger("nexus.apps")
RECENT_DAYS = 7
CREATE_NO_WINDOW = 0x08000000

# Liens d'aide, de désinstallation… : non affichés par défaut, mais visibles dans « ignorées »
SKIP_NAME = re.compile(
    r"(uninstall|d[ée]sinstall|\bunins\d*\b|readme|read me|lisez-?moi|\bhelp\b|\baide\b|manual|manuel|"
    r"documentation|license|licence|release notes|changelog|notes de version|what'?s new|nouveaut[ée]s|"
    r"\bfaq\b|website|site web)", re.I)
JUNK_EXE = re.compile(
    r"(unins|uninstall|update|updater|helper|crash|report|setup|install|service|svc|host|elevat|"
    r"notif|broker|agent|daemon|redist|cleanup|repair|diag|feedback|telemetry|squirrel|maintenance|"
    r"register|migrat|debug|webview|cef|subprocess|renderer|gpu|plugin|bootstrap|stub|proxy|"
    r"\bcli\b|console|compat|sandbox|watchdog|monitor|tray)", re.I)
SKIP_PF_DIR = re.compile(r"^(windows|microsoft|common files|reference assemblies|dotnet|msbuild|"
                         r"uninstall information|package cache|internet explorer|modifiablewindowsapps|"
                         r"windowsapps|windows\s)", re.I)
# Jamais de terminal ni d'interpréteur de commandes accessible depuis le téléphone
BLOCKED_EXE = re.compile(r"^(cmd|powershell|powershell_ise|pwsh|wt|windowsterminal|wsl|wslhost|bash|sh|conhost|"
                         r"mshta|wscript|cscript|regedit|regedt32|rundll32|msiexec|python[w0-9.]*|py|pyw|node|"
                         r"git-bash|mintty)\.exe$", re.I)
BLOCKED_NAME = re.compile(r"(invite de commandes|command prompt|powershell|\bterminal\b|\bwsl\b|ubuntu|"
                          r"git bash|\bbash\b|éditeur du registre|registry editor|python \d)", re.I)
STEAM_TOOLS = re.compile(r"(steamworks|redistributable|proton|steam linux runtime|steamvr|soundtrack|dedicated server|sdk)", re.I)
DOC_EXT = (".pdf", ".txt", ".chm", ".htm", ".html", ".rtf", ".doc", ".docx", ".md", ".hlp", ".ini", ".log", ".xml")

CATEGORIES = [
    ("Navigateurs", r"chrome|\bedge\b|firefox|opera|brave|vivaldi|navigateur|browser|tor browser"),
    ("Jeux", r"steam|epic games|riot|valorant|league of legends|battle\.net|minecraft|ubisoft|uplay|"
             r"\bea app\b|\borigin\b|\bgog\b|xbox|roblox|fortnite|\bgames?\b|\bjeux?\b|rockstar"),
    ("Communication", r"discord|teams|zoom|skype|whatsapp|telegram|slack|signal|messenger|outlook|thunderbird|\bmail\b"),
    ("Création", r"photoshop|illustrator|lightroom|gimp|blender|figma|canva|\bpaint|krita|inkscape|affinity|"
                 r"premiere|after effects|davinci|capcut|clipchamp"),
    ("Multimédia", r"spotify|vlc|\bobs\b|audacity|itunes|music|musique|\bmedia|video|vidéo|photos?\b|deezer|"
                   r"streamlabs|netflix|prime video|twitch|winamp|foobar|disney"),
    ("Bureautique", r"\bword\b|excel|powerpoint|onenote|\baccess\b|publisher|libreoffice|openoffice|acrobat|"
                    r"\bpdf\b|notepad|bloc-notes|wordpad|onlyoffice|notion|evernote"),
    ("Développement", r"visual studio|vs ?code|\bcode\b|pycharm|intellij|\bgit|android studio|unity|unreal|"
                      r"postman|docker|sublime"),
    ("Système", r"param[eè]tres|settings|panneau de configuration|control panel|gestionnaire|task manager|"
                r"explorateur|explorer|calculatrice|calculator|nvidia|\bamd\b|radeon|\bintel\b|logitech|razer|corsair|"
                r"steelseries|antivirus|defender|ccleaner|7-zip|winrar"),
]
_CAT_RE = [(c, re.compile(p, re.I)) for c, p in CATEGORIES]


def categorize(name, target="", kind=""):
    if kind in ("steam", "epic"):
        return "Jeux"
    if kind == "url" and target and re.match(r"(steam|com\.epicgames|uplay|origin|battlenet|riotclient|eadm|goggalaxy)", target, re.I):
        return "Jeux"
    hay = f"{name} {os.path.basename(target or '')}"
    for cat, rx in _CAT_RE:
        if rx.search(hay):
            return cat
    return "Autres"


def is_blocked(name, target="", launch=""):
    for p in (target, launch):
        if p and BLOCKED_EXE.search(os.path.basename(str(p))):
            return True
    return bool(BLOCKED_NAME.search(name or ""))


def app_id(kind, launch):
    return hashlib.sha1(f"{kind}|{str(launch).lower()}".encode("utf-8")).hexdigest()[:16]


def _norm(n):
    return re.sub(r"[^a-z0-9]+", "", str(n).lower())


def _scandir(path):
    try:
        return list(os.scandir(path))
    except OSError:
        return []


def run_powershell(payload, timeout=240):
    """Exécute scan_apps.ps1 (Windows uniquement) et renvoie son résultat JSON."""
    if sys.platform != "win32":
        return {}
    with tempfile.TemporaryDirectory(prefix="nexusscan-") as tmp:
        inp, outp = os.path.join(tmp, "in.json"), os.path.join(tmp, "out.json")
        with open(inp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
               "-File", str(ps_script()), "-InputJson", inp, "-OutputJson", outp]
        try:
            subprocess.run(cmd, timeout=timeout, creationflags=CREATE_NO_WINDOW,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with open(outp, encoding="utf-8-sig") as f:
                data = json.load(f)
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            log.warning("PowerShell : %s", e)
            return {}
    out = {}
    for k, v in data.items():
        out[k] = v if isinstance(v, list) else ([v] if isinstance(v, dict) else v)
    return out


# --------------------------------------------------------------------------- #
# Jeux Steam / Epic (fichiers lus directement, sans PowerShell)
# --------------------------------------------------------------------------- #
def steam_root():
    cands = []
    if sys.platform == "win32":
        try:
            import winreg
            for hive, key, val in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                   (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
                try:
                    with winreg.OpenKey(hive, key) as k:
                        cands.append(winreg.QueryValueEx(k, val)[0])
                except OSError:
                    pass
        except ImportError:
            pass
    cands += [os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Steam"),
              os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Steam")]
    for c in cands:
        if c and os.path.isdir(os.path.join(c, "steamapps")):
            return os.path.normpath(c)
    return None


def parse_steam(root):
    """Liste des jeux Steam installés : [{appid, name, installdir, library, image}]"""
    if not root:
        return []
    libs = [root]
    vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
    try:
        with open(vdf, encoding="utf-8", errors="ignore") as f:
            for m in re.finditer(r'"path"\s+"([^"]+)"', f.read()):
                libs.append(m.group(1).replace("\\\\", "\\"))
    except OSError:
        pass
    games, seen = [], set()
    for lib in dict.fromkeys(os.path.normpath(x) for x in libs):
        for acf in glob.glob(os.path.join(lib, "steamapps", "appmanifest_*.acf")):
            try:
                with open(acf, encoding="utf-8", errors="ignore") as f:
                    txt = f.read()
            except OSError:
                continue
            g = {k: (re.search(rf'"{k}"\s+"([^"]*)"', txt, re.I) or [None, ""])[1] for k in ("appid", "name", "installdir")}
            if not g["appid"].isdigit() or not g["name"] or g["appid"] in seen or g["appid"] == "228980" or STEAM_TOOLS.search(g["name"]):
                continue
            seen.add(g["appid"])
            g["installdir"] = os.path.join(lib, "steamapps", "common", g["installdir"])
            g["image"] = steam_image(root, g["appid"])
            games.append(g)
    return games


def steam_image(root, appid):
    cache = os.path.join(root, "appcache", "librarycache")
    for p in (os.path.join(cache, appid, "library_600x900.jpg"), os.path.join(cache, f"{appid}_library_600x900.jpg"),
              os.path.join(cache, appid, "header.jpg"), os.path.join(cache, f"{appid}_header.jpg")):
        if os.path.isfile(p):
            return p
    folder = os.path.join(cache, appid)
    if os.path.isdir(folder):
        jpgs = [e.path for e in _scandir(folder) if e.is_file() and e.name.lower().endswith((".jpg", ".png"))]
        jpgs.sort(key=lambda p: ("600x900" not in p, -os.path.getsize(p)))
        if jpgs:
            return jpgs[0]
    icon = os.path.join(cache, f"{appid}_icon.jpg")
    return icon if os.path.isfile(icon) else None


def parse_epic(manifest_dir=None):
    d = manifest_dir or os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "Epic", "EpicGamesLauncher", "Data", "Manifests")
    out = []
    for item in glob.glob(os.path.join(d, "*.item")):
        try:
            with open(item, encoding="utf-8") as f:
                m = json.load(f)
        except (OSError, ValueError):
            continue
        name, loc, exe = m.get("DisplayName"), m.get("InstallLocation"), m.get("LaunchExecutable")
        ns, cat, app = m.get("CatalogNamespace", ""), m.get("CatalogItemId", ""), m.get("AppName", "")
        if not (name and loc and exe) or m.get("bIsIncompleteInstall"):
            continue
        if not all(re.fullmatch(r"[A-Za-z0-9._-]+", x or "") for x in (ns, cat, app)):
            continue
        out.append({"name": name, "exe": os.path.join(loc, exe), "installdir": loc,
                    "uri": f"com.epicgames.launcher://apps/{ns}%3A{cat}%3A{app}?action=launch&silent=true"})
    return out


# --------------------------------------------------------------------------- #
# Scanner Windows
# --------------------------------------------------------------------------- #
class WindowsScanner:
    def __init__(self, include_program_files=True):
        self.include_program_files = include_program_files
        self.skipped = []

    @staticmethod
    def start_menu_dirs():
        env = os.environ
        dirs = [os.path.join(env.get("ProgramData", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs"),
                os.path.join(env.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs")]
        return [d for d in dirs if d and os.path.isdir(d)]

    @staticmethod
    def desktop_dirs():
        env = os.environ
        home = env.get("USERPROFILE", os.path.expanduser("~"))
        dirs = [os.path.join(home, "Desktop"), os.path.join(home, "Bureau"), os.path.join(home, "OneDrive", "Desktop"),
                os.path.join(home, "OneDrive", "Bureau"), os.path.join(env.get("PUBLIC", r"C:\Users\Public"), "Desktop")]
        seen, out = set(), []
        for d in dirs:
            if os.path.isdir(d) and d.lower() not in seen:
                seen.add(d.lower())
                out.append(d)
        return out

    @staticmethod
    def taskbar_dir():
        d = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar")
        return [d] if os.path.isdir(d) else []

    def watch_signature(self):
        sig = []
        for d in self.start_menu_dirs() + self.desktop_dirs() + self.taskbar_dir():
            try:
                sig.append((d, os.stat(d).st_mtime))
                for e in _scandir(d):
                    if e.is_dir():
                        sig.append((e.path, e.stat().st_mtime))
            except OSError:
                pass
        return tuple(sig)

    def _skip(self, name, path, reason, addable=True):
        self.skipped.append({"name": name, "path": path, "reason": reason, "addable": addable})

    def _shortcuts(self):
        found = []
        for source, dirs, deep in (("Menu Démarrer", self.start_menu_dirs(), True), ("Bureau", self.desktop_dirs(), 1),
                                   ("Barre des tâches", self.taskbar_dir(), False)):
            for base in dirs:
                for root, subdirs, files in os.walk(base):
                    depth = root[len(base):].count(os.sep)
                    if deep is False or (deep == 1 and depth >= 1):
                        subdirs[:] = []
                    for f in files:
                        low = f.lower()
                        if low.endswith((".lnk", ".url")) or (source == "Bureau" and low.endswith(".exe")):
                            found.append((source, os.path.join(root, f), os.path.splitext(f)[0]))
        return found

    @staticmethod
    def _read_url_file(path):
        url, icon = "", ""
        try:
            with open(path, encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    line = line.strip()
                    if line.lower().startswith("url="):
                        url = line[4:]
                    elif line.lower().startswith("iconfile="):
                        icon = os.path.expandvars(line[9:])
        except OSError:
            pass
        return url, icon

    def _registry(self):
        try:
            import winreg
        except ImportError:
            return [], []
        uninstall, apppaths = [], []
        for hive, path in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                           (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                           (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")):
            try:
                key = winreg.OpenKey(hive, path)
            except OSError:
                continue
            with key:
                for i in range(winreg.QueryInfoKey(key)[0]):
                    try:
                        sub = winreg.OpenKey(key, winreg.EnumKey(key, i))
                    except OSError:
                        continue
                    with sub:
                        def val(n):
                            try:
                                return winreg.QueryValueEx(sub, n)[0]
                            except OSError:
                                return None
                        if val("SystemComponent") == 1 or val("ParentKeyName"):
                            continue
                        name, icon = val("DisplayName"), val("DisplayIcon")
                        if not name or not icon:
                            continue
                        exe = os.path.expandvars(str(icon).split(",")[0].strip().strip('"'))
                        if exe.lower().endswith(".exe") and not re.search(r"unins|uninstall|setup", os.path.basename(exe), re.I) and os.path.isfile(exe):
                            uninstall.append((str(name), exe))
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                key = winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths")
            except OSError:
                continue
            with key:
                for i in range(winreg.QueryInfoKey(key)[0]):
                    try:
                        with winreg.OpenKey(key, winreg.EnumKey(key, i)) as sub:
                            exe = os.path.expandvars(str(winreg.QueryValueEx(sub, "")[0]).strip().strip('"'))
                    except OSError:
                        continue
                    if exe.lower().endswith(".exe") and os.path.isfile(exe) and not JUNK_EXE.search(os.path.basename(exe)):
                        apppaths.append(exe)
        return uninstall, apppaths

    def _program_dirs_exes(self, limit=300):
        env = os.environ
        bases = [env.get("LOCALAPPDATA") and os.path.join(env["LOCALAPPDATA"], "Programs")]
        if self.include_program_files:
            bases += [env.get("ProgramFiles"), env.get("ProgramFiles(x86)"), env.get("ProgramW6432")]
        out = []
        for base in dict.fromkeys(b for b in bases if b):
            if not os.path.isdir(base):
                continue
            for top in [e for e in _scandir(base) if e.is_dir() and not SKIP_PF_DIR.search(e.name)]:
                cands = []
                for folder in [top.path] + [s.path for s in _scandir(top.path) if s.is_dir()][:15]:
                    for e in _scandir(folder):
                        if e.is_file() and e.name.lower().endswith(".exe") and not JUNK_EXE.search(e.name):
                            cands.append(e.path)
                fname = _norm(top.name)
                keep = []
                for exe in cands:
                    stem = _norm(os.path.splitext(os.path.basename(exe))[0])
                    parent = _norm(os.path.basename(os.path.dirname(exe)))
                    if len(stem) >= 3 and (stem in fname or fname[:4] == stem[:4] or stem in parent or parent[:4] == stem[:4]):
                        keep.append(exe)
                if not keep and len(cands) == 1:
                    keep = cands
                out.extend(keep[:2])
                if len(out) >= limit:
                    return out
        return out

    def scan(self, extra=None):
        """extra : {"manual": [...], "seen_running": [...]} venant de la bibliothèque."""
        extra = extra or {}
        self.skipped = []
        shortcuts = self._shortcuts()
        lnk_paths = [p for _, p, _ in shortcuts if p.lower().endswith(".lnk")]
        manual_lnks = [m["path"] for m in extra.get("manual", []) if m["path"].lower().endswith(".lnk")]
        uninstall, apppaths = self._registry()
        progs = self._program_dirs_exes()
        url_info = {p: self._read_url_file(p) for _, p, _ in shortcuts if p.lower().endswith(".url")}
        desk_exes = [p for _, p, _ in shortcuts if p.lower().endswith(".exe")]
        meta_exes = list(dict.fromkeys(apppaths + progs + desk_exes + [m["path"] for m in extra.get("manual", []) if m["path"].lower().endswith(".exe")]))
        ps = run_powershell({"shortcuts": lnk_paths + manual_lnks, "exes": meta_exes, "startApps": True, "running": True})
        lnk_map = {x.get("path"): x for x in ps.get("lnks", []) if isinstance(x, dict)}
        exe_meta = {x.get("path"): x for x in ps.get("exes", []) if isinstance(x, dict)}
        raw = []

        def exe_name(path):
            info = exe_meta.get(path, {})
            return (info.get("desc") or info.get("product") or os.path.splitext(os.path.basename(path))[0]).strip()

        def add_lnk(path, name, source):
            info = lnk_map.get(path, {})
            target = (info.get("target") or "").strip()
            if target:
                tl = target.lower()
                if os.path.isdir(target):
                    self._skip(name, target, "Raccourci vers un dossier (ajoute-le dans « Dossiers et fichiers »)", False)
                    return
                if tl.endswith(DOC_EXT):
                    self._skip(name, target, "Document, pas une application")
                    return
                if re.search(r"(unins|uninstall)", os.path.basename(target), re.I):
                    self._skip(name, target, "Programme de désinstallation")
                    return
            raw.append({"name": name, "kind": "lnk", "launch": path, "target": target, "source": source,
                        "iconName": target if target and os.path.isfile(target) else path})

        for source, path, name in shortcuts:
            low = path.lower()
            if SKIP_NAME.search(name):
                self._skip(name, path, "Lien d'aide, de site web ou de désinstallation")
                continue
            if low.endswith(".lnk"):
                add_lnk(path, name, source)
            elif low.endswith(".url"):
                url, icon_file = url_info.get(path, ("", ""))
                if not url or url.lower().startswith(("http:", "https:", "file:", "ftp:")):
                    self._skip(name, url or path, "Lien vers un site web (utilise l'action « Site web »)", False)
                    continue
                raw.append({"name": name, "kind": "url", "launch": path, "target": url, "source": source,
                            "iconName": icon_file if icon_file and os.path.isfile(icon_file) else path})
            else:
                raw.append({"name": exe_name(path), "kind": "exe", "launch": path, "target": path, "source": source, "iconName": path})

        for a in ps.get("startApps", []):
            if not isinstance(a, dict):
                continue
            name, aid = a.get("name") or "", a.get("appid") or ""
            if SKIP_NAME.search(name):
                self._skip(name, aid, "Lien d'aide ou de désinstallation")
                continue
            target = aid if re.match(r"^[A-Za-z]:\\", aid) else ""
            if target.lower().endswith(DOC_EXT) or aid.lower().startswith(("http:", "https:")):
                self._skip(name, aid, "Document ou lien web", False)
                continue
            raw.append({"name": name, "kind": "startapp", "launch": aid, "target": target,
                        "source": "Microsoft Store" if "!" in aid else "Menu Démarrer", "iconName": "shell:AppsFolder\\" + aid})

        for g in parse_steam(steam_root()):
            raw.append({"name": g["name"], "kind": "steam", "launch": g["appid"], "target": g["installdir"],
                        "source": "Steam", "imageFile": g["image"]})
        for g in parse_epic():
            raw.append({"name": g["name"], "kind": "epic", "launch": g["uri"], "target": g["exe"],
                        "source": "Epic Games", "iconName": g["exe"]})
        for name, exe in uninstall:
            raw.append({"name": name, "kind": "exe", "launch": exe, "target": exe, "source": "Applications installées", "iconName": exe})
        for exe in apppaths:
            raw.append({"name": exe_name(exe), "kind": "exe", "launch": exe, "target": exe, "source": "Applications enregistrées", "iconName": exe})
        for exe in progs:
            raw.append({"name": exe_name(exe), "kind": "exe", "launch": exe, "target": exe, "source": "Dossier des programmes", "iconName": exe})
        running = [r for r in ps.get("running", []) if isinstance(r, dict) and r.get("path")]
        for r in running:
            p = r["path"]
            if p.lower().startswith(os.environ.get("SystemRoot", r"C:\Windows").lower()) or JUNK_EXE.search(os.path.basename(p)):
                continue
            raw.append({"name": (r.get("desc") or os.path.splitext(os.path.basename(p))[0]).strip(), "kind": "exe",
                        "launch": p, "target": p, "source": "Applications ouvertes", "iconName": p, "running": True})
        for p in extra.get("seen_running", []):
            if os.path.isfile(p):
                raw.append({"name": exe_name(p), "kind": "exe", "launch": p, "target": p, "source": "Applications ouvertes", "iconName": p})
        for m in extra.get("manual", []):
            p = m["path"]
            if p.lower().endswith(".lnk"):
                add_lnk(p, m["name"], "Ajoutée par toi")
                if raw and raw[-1]["launch"] == p:
                    raw[-1]["manual"] = True
            else:
                raw.append({"name": m["name"] or exe_name(p), "kind": "url" if p.lower().endswith(".url") else "exe",
                            "launch": p, "target": p, "source": "Ajoutée par toi", "iconName": p, "manual": True})
        return raw


class NullScanner:
    """Hors Windows : aucune application (on n'invente rien)."""
    skipped = []

    def scan(self, extra=None):
        return []

    def watch_signature(self):
        return ()


def default_scanner():
    return WindowsScanner() if sys.platform == "win32" else NullScanner()


# --------------------------------------------------------------------------- #
# Bibliothèque
# --------------------------------------------------------------------------- #
class AppLibrary:
    def __init__(self, path, scanner=None, icons=None, now=time.time):
        self.path = path
        self.scanner = scanner or default_scanner()
        self.icons = icons
        self.now = now
        data = load_json(path, {})
        self.apps = {a["id"]: a for a in data.get("apps", []) if isinstance(a, dict) and "id" in a}
        self.first_seen = data.get("firstSeen", {})
        self.scanned_at = data.get("scannedAt", 0)
        self.initial_done = bool(data.get("initialDone"))
        self.manual = [m for m in data.get("manual", []) if isinstance(m, dict) and m.get("path")]
        self.seen_running = [p for p in data.get("seenRunning", []) if isinstance(p, str)]
        self.skipped = data.get("skipped", [])
        self.sources = data.get("sources", {})
        self.scanning = False
        self._lock = asyncio.Lock()
        self._sig = None

    @staticmethod
    def dedupe(raw):
        out, seen_target, seen_name = [], set(), set()
        for r in raw:
            tgt = (r.get("target") or "").lower() if r["kind"] in ("lnk", "exe", "startapp", "epic") else ""
            nm = _norm(r["name"])
            if (tgt and tgt in seen_target) or (nm and nm in seen_name):
                continue
            if tgt:
                seen_target.add(tgt)
            if nm:
                seen_name.add(nm)
            out.append(r)
        return out

    def _icon_for(self, r, shell_icons):
        if not self.icons:
            return r.get("icon")  # tests : icône déjà fournie
        if r.get("imageFile"):
            key = "img:" + r["imageFile"]
            cached = self.icons.shell_cached(key)
            if cached is None and key not in self.icons.meta["shell"]:
                try:
                    with open(r["imageFile"], "rb") as f:
                        cached = self.icons.put(f.read(), cover=True)
                except OSError:
                    cached = None
                self.icons.meta["shell"][key] = cached
            return cached
        if r.get("icon"):
            return self.icons.put_b64(r["icon"])
        return shell_icons.get(r.get("iconName"))

    def _merge(self, raw, shell_icons=None):
        t = self.now()
        shell_icons = shell_icons or {}
        apps, sources = {}, {}
        for r in self.dedupe(raw):
            if is_blocked(r["name"], r.get("target") or "", r["launch"]):
                self.skipped.append({"name": r["name"], "path": r.get("target") or r["launch"],
                                     "reason": "Terminal ou outil de commandes : bloqué par sécurité", "addable": False})
                continue
            aid = app_id(r["kind"], r["launch"])
            first = self.first_seen.setdefault(aid, t)
            if r.get("running") and r["launch"] not in self.seen_running:
                self.seen_running = (self.seen_running + [r["launch"]])[-200:]
            src = r.get("source", "")
            sources[src] = sources.get(src, 0) + 1
            apps[aid] = {
                "id": aid, "name": r["name"][:120], "kind": r["kind"], "launch": r["launch"],
                "target": r.get("target") or "",
                "path": (r.get("target") or r["launch"]) if r["kind"] not in ("steam",) else f"steam://rungameid/{r['launch']}",
                "iconUrl": self._icon_for(r, shell_icons),
                "category": categorize(r["name"], r.get("target") or "", r["kind"]),
                "source": src, "manual": bool(r.get("manual")), "firstSeen": first,
            }
        self.apps = apps
        self.sources = sources
        self.scanned_at = t
        self.initial_done = True

    def _scan_sync(self):
        extra = {"manual": self.manual, "seen_running": self.seen_running}
        try:
            raw = self.scanner.scan(extra)
        except TypeError:
            raw = self.scanner.scan()
        self.skipped = list(getattr(self.scanner, "skipped", []) or [])
        shell_icons = {}
        if self.icons:
            names = [r.get("iconName") for r in raw if r.get("iconName")]
            shell_icons = self.icons.extract_shell(names, run_powershell)
        self._merge(raw, shell_icons)
        self._sig = self.scanner.watch_signature()
        self.save()

    async def refresh(self):
        async with self._lock:
            self.scanning = True
            try:
                await asyncio.to_thread(self._scan_sync)
                log.info("%d applications détectées", len(self.apps))
            finally:
                self.scanning = False

    async def changed_since_scan(self):
        sig = await asyncio.to_thread(self.scanner.watch_signature)
        if self._sig is None:
            self._sig = sig
            return False
        return sig != self._sig

    def save(self):
        save_json(self.path, {"apps": list(self.apps.values()), "firstSeen": self.first_seen,
                              "scannedAt": self.scanned_at, "initialDone": self.initial_done,
                              "manual": self.manual, "seenRunning": self.seen_running,
                              "skipped": self.skipped[:500], "sources": self.sources})

    # ---------- ajout manuel ----------
    def add_manual(self, path, name=""):
        """Valide et mémorise une application choisie par l'utilisateur sur le PC."""
        path = os.path.normpath(str(path or "").strip().strip('"'))
        if not os.path.isfile(path) or not path.lower().endswith((".exe", ".lnk", ".url")):
            raise ValueError("Choisis un programme (.exe) ou un raccourci (.lnk, .url) existant.")
        nm = (name or os.path.splitext(os.path.basename(path))[0]).strip()[:120]
        if is_blocked(nm, path, path):
            raise ValueError("Les terminaux et outils de commandes sont bloqués par sécurité.")
        if not any(m["path"].lower() == path.lower() for m in self.manual):
            self.manual.append({"path": path, "name": nm})
        self.save()
        return nm

    def remove_manual(self, aid):
        a = self.apps.get(aid)
        if not a or not a.get("manual"):
            return False
        self.manual = [m for m in self.manual if m["path"].lower() != a["launch"].lower()]
        self.apps.pop(aid, None)
        self.save()
        return True

    # ---------- accès ----------
    @staticmethod
    def is_available(entry):
        k = entry["kind"]
        if k in ("startapp", "store"):
            return True
        if k in ("steam", "epic"):
            return os.path.isdir(entry.get("target") or "") or os.path.isfile(entry.get("target") or "")
        return os.path.exists(entry["launch"])

    def resolve(self, aid=None, name=None):
        if aid and aid in self.apps:
            return self.apps[aid]
        if name:
            n = _norm(name)
            if not n:
                return None
            for a in self.apps.values():
                if _norm(a["name"]) == n:
                    return a
        return None

    def public_list(self):
        t = self.now()
        items = []
        for a in self.apps.values():
            d = {k: a.get(k) for k in ("id", "name", "kind", "path", "iconUrl", "category", "source", "firstSeen", "manual")}
            d["isNew"] = self.initial_done and t - a["firstSeen"] < RECENT_DAYS * 86400 and a["firstSeen"] > self._first_scan_time()
            d["available"] = self.is_available(a)
            items.append(d)
        items.sort(key=lambda d: d["name"].lower())
        return items

    def _first_scan_time(self):
        return min(self.first_seen.values()) if self.first_seen else 0
