"""Liste blanche des actions et exécution.

Le téléphone n'envoie JAMAIS de chemin ni de commande : il envoie une action
structurée (ex. {"type": "app", "appId": "..."}) que le PC valide puis exécute.
Aucune commande shell arbitraire n'existe dans ce programme.
"""
import asyncio
import logging
import ntpath
import os
import re
import subprocess
import sys
from urllib.parse import urlsplit

log = logging.getLogger("nexus.actions")

MODIFIERS = ["ctrl", "alt", "shift", "win"]
_NAMED_KEYS = [
    "enter", "esc", "tab", "space", "backspace", "delete", "insert", "home", "end",
    "pageup", "pagedown", "up", "down", "left", "right", "printscreen", "capslock",
    "numlock", "scrolllock", "pause", "menu",
    "plus", "minus", "comma", "period", "slash", "semicolon", "quote", "bracketleft",
    "bracketright", "backslash", "backquote",
]
KEYS = [chr(c) for c in range(ord("a"), ord("z") + 1)] + [str(d) for d in range(10)] + [f"f{i}" for i in range(1, 25)] + _NAMED_KEYS
ALLOWED_KEYS = set(MODIFIERS + KEYS)
# Combinaisons qui ouvrent une invite de commandes / exécuter : interdites
BLOCKED_COMBOS = {("win", "r"), ("win", "x"), ("ctrl", "win", "r")}

VOLUME_OPS = {"up", "down", "mute", "set"}
MEDIA_OPS = {"playpause", "next", "prev", "stop"}
KNOWN_FOLDERS = {
    "desktop": ("Bureau", "shell:Desktop"), "documents": ("Documents", "shell:Personal"),
    "downloads": ("Téléchargements", "shell:Downloads"), "pictures": ("Images", "shell:My Pictures"),
    "videos": ("Vidéos", "shell:My Video"), "music": ("Musique", "shell:My Music"),
    "thispc": ("Ce PC", "shell:MyComputerFolder"), "recycle": ("Corbeille", "shell:RecycleBinFolder"),
    "home": ("Dossier personnel", "shell:Profile"),
}
SYSTEM_OPS = {
    "lock": "Verrouiller le PC", "sleep": "Mettre en veille", "shutdown": "Éteindre le PC", "restart": "Redémarrer le PC",
    "signout": "Se déconnecter de Windows", "monitor_off": "Éteindre l'écran", "showdesktop": "Afficher le bureau",
    "taskview": "Vue des tâches", "screenshot": "Capture d'une zone", "screenshot_full": "Capture de tout l'écran",
    "explorer": "Explorateur de fichiers", "taskmgr": "Gestionnaire des tâches", "settings": "Paramètres Windows",
}
SETTINGS_PAGES = {
    "": "Accueil des paramètres", "display": "Affichage", "sound": "Son", "bluetooth": "Bluetooth",
    "network": "Réseau et Internet", "personalization": "Personnalisation", "apps-feature": "Applications",
    "windowsupdate": "Windows Update", "batterysaver": "Batterie", "notifications": "Notifications",
    "privacy": "Confidentialité", "printers": "Imprimantes", "mousetouchpad": "Souris",
}
OBS_OPS = {"scene", "stream_toggle", "stream_start", "stream_stop", "record_toggle", "record_pause",
           "mute_toggle", "virtualcam_toggle", "replay_save"}
DANGEROUS_EXT = (".exe", ".bat", ".cmd", ".com", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
                 ".msi", ".msc", ".scr", ".hta", ".reg", ".lnk", ".pif", ".cpl", ".jar", ".py", ".pyw", ".sh")
MAX_STEPS = 20
MAX_DELAY_MS = 10_000
MAX_TEXT = 1000
SERVER_TYPES = {"app", "url", "hotkey", "volume", "media", "multi", "text", "open", "system", "close", "obs"}
CLIENT_TYPES = {"folder", "page", "none"}


class ActionError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _short(s, n):
    return re.sub(r"[\x00-\x1f\x7f]", "", str(s or ""))[:n]


def validate_url(url):
    url = str(url or "").strip()
    if not url or len(url) > 2048:
        raise ActionError("bad_url", "Adresse vide ou trop longue")
    if re.search(r"[\s\"<>\x00-\x1f\x7f\\^`{|}]", url):
        raise ActionError("bad_url", "L'adresse contient des caractères non autorisés")
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise ActionError("bad_url", "L'adresse doit commencer par http:// ou https://")
    return url


def normalize_action(a, depth=0):
    """Valide une action et renvoie une copie ne contenant que les champs connus."""
    if not isinstance(a, dict):
        raise ActionError("bad_action", "Action invalide")
    t = a.get("type")
    preset = _short(a.get("preset"), 20) or None

    def out(d):
        if preset:
            d["preset"] = preset
        return d

    if t in ("app", "close"):
        app_id, name = _short(a.get("appId"), 64), _short(a.get("appName"), 120)
        if not app_id and not name:
            raise ActionError("bad_action", "Aucune application choisie")
        return out({"type": t, "appId": app_id, "appName": name})
    if t == "url":
        d = {"type": "url", "url": validate_url(a.get("url"))}
        b = _short(a.get("browserAppId"), 64)
        if b:
            d["browserAppId"] = b
            d["browserName"] = _short(a.get("browserName"), 120)
        return out(d)
    if t == "hotkey":
        keys = a.get("keys")
        if not isinstance(keys, list) or not 1 <= len(keys) <= 4:
            raise ActionError("bad_hotkey", "Raccourci : 1 à 4 touches")
        keys = [str(k).lower() for k in keys]
        if any(k not in ALLOWED_KEYS for k in keys):
            raise ActionError("bad_hotkey", "Touche non autorisée")
        mods = [k for k in keys if k in MODIFIERS]
        main = [k for k in keys if k not in MODIFIERS]
        if len(main) > 1 or (not main and not mods) or len(set(mods)) != len(mods):
            raise ActionError("bad_hotkey", "Raccourci invalide (une seule touche principale)")
        ordered = [m for m in MODIFIERS if m in mods] + main
        if tuple(ordered) in BLOCKED_COMBOS:
            raise ActionError("bad_hotkey", "Ce raccourci ouvre une invite de commandes Windows : interdit par sécurité")
        return out({"type": "hotkey", "keys": ordered})
    if t == "volume":
        op = a.get("op")
        if op not in VOLUME_OPS:
            raise ActionError("bad_action", "Opération de volume inconnue")
        if op == "set":
            try:
                level = int(a.get("level", 50))
            except (TypeError, ValueError):
                level = 50
            return out({"type": "volume", "op": "set", "level": max(0, min(level, 100))})
        try:
            steps = int(a.get("steps", 1))
        except (TypeError, ValueError):
            steps = 1
        return out({"type": "volume", "op": op, "steps": max(1, min(steps, 10)) if op != "mute" else 1})
    if t == "media":
        op = a.get("op")
        if op not in MEDIA_OPS:
            raise ActionError("bad_action", "Commande média inconnue")
        return out({"type": "media", "op": op})
    if t == "text":
        text = str(a.get("text") or "").replace("\r\n", "\n")
        text = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", "", text)[:MAX_TEXT]
        if not text:
            raise ActionError("bad_action", "Écris le texte à taper")
        return out({"type": "text", "text": text, "enter": bool(a.get("enter"))})
    if t == "open":
        target = _short(a.get("target"), 60)
        if not re.fullmatch(r"(known:[a-z]+|place:[0-9a-f]{6,16})", target) or (target.startswith("known:") and target[6:] not in KNOWN_FOLDERS):
            raise ActionError("bad_action", "Choisis un dossier ou un fichier")
        return out({"type": "open", "target": target, "name": _short(a.get("name"), 120)})
    if t == "system":
        op = a.get("op")
        if op not in SYSTEM_OPS:
            raise ActionError("bad_action", "Action Windows inconnue")
        d = {"type": "system", "op": op}
        if op == "settings":
            page = a.get("page") or ""
            if page not in SETTINGS_PAGES:
                raise ActionError("bad_action", "Page de paramètres inconnue")
            d["page"] = page
        return out(d)
    if t == "obs":
        op = a.get("op")
        if op not in OBS_OPS:
            raise ActionError("bad_action", "Action OBS inconnue")
        d = {"type": "obs", "op": op}
        if op == "scene":
            d["scene"] = _short(a.get("scene"), 120)
            if not d["scene"]:
                raise ActionError("bad_action", "Choisis une scène OBS")
        if op == "mute_toggle":
            d["input"] = _short(a.get("input"), 120)
            if not d["input"]:
                raise ActionError("bad_action", "Choisis la source audio OBS")
        return out(d)
    if t == "multi":
        if depth > 0:
            raise ActionError("bad_action", "Séquence imbriquée interdite")
        steps = a.get("steps")
        if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
            raise ActionError("bad_action", f"Une séquence contient 1 à {MAX_STEPS} étapes")
        norm = []
        for s in steps:
            if not isinstance(s, dict):
                raise ActionError("bad_action", "Étape invalide")
            act = normalize_action(s.get("action"), depth + 1)
            if act["type"] not in SERVER_TYPES - {"multi"}:
                raise ActionError("bad_action", "Étape non exécutable par le PC")
            try:
                delay = int(s.get("delayMs", 0))
            except (TypeError, ValueError):
                delay = 0
            norm.append({"action": act, "delayMs": max(0, min(delay, MAX_DELAY_MS))})
        return out({"type": "multi", "steps": norm})
    if t == "folder":
        return {"type": "folder", "boardId": _short(a.get("boardId"), 40)}
    if t == "page":
        return {"type": "page", "target": _short(a.get("target"), 40) or "next"}
    if t in (None, "", "none"):
        return {"type": "none"}
    raise ActionError("bad_action", "Type d'action inconnu")


# --------------------------------------------------------------------------- #
# Opérations système
# --------------------------------------------------------------------------- #
class Backend:
    def launch_app(self, entry, args=None): raise NotImplementedError
    def open_url(self, url, browser_entry=None): raise NotImplementedError
    def hotkey(self, keys): raise NotImplementedError
    def volume(self, op, steps): raise NotImplementedError
    def media(self, op): raise NotImplementedError
    def type_text(self, text, enter): raise NotImplementedError
    def open_shell(self, shell_name): raise NotImplementedError
    def open_path(self, path): raise NotImplementedError
    def system(self, op, page=""): raise NotImplementedError
    def close_app(self, entry): raise NotImplementedError


class DryRunBackend(Backend):
    """N'exécute rien : enregistre les appels (tests et développement hors Windows)."""
    def __init__(self):
        self.calls = []
    def launch_app(self, entry, args=None): self.calls.append(("launch_app", entry["id"], args))
    def open_url(self, url, browser_entry=None): self.calls.append(("open_url", url, browser_entry["id"] if browser_entry else None))
    def hotkey(self, keys): self.calls.append(("hotkey", tuple(keys)))
    def volume(self, op, steps): self.calls.append(("volume", op, steps))
    def media(self, op): self.calls.append(("media", op))
    def type_text(self, text, enter): self.calls.append(("text", text, enter))
    def open_shell(self, shell_name): self.calls.append(("open_shell", shell_name))
    def open_path(self, path): self.calls.append(("open_path", path))
    def system(self, op, page=""): self.calls.append(("system", op, page))
    def close_app(self, entry): self.calls.append(("close_app", entry["id"]))


class WindowsBackend(Backend):
    DETACHED = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    NO_WINDOW = 0x08000000

    def launch_app(self, entry, args=None):
        kind, launch = entry["kind"], entry["launch"]
        if kind in ("store", "startapp"):
            subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + launch], close_fds=True)
            return
        if kind == "steam":
            if not str(launch).isdigit():
                raise ActionError("bad_action", "Jeu Steam invalide")
            os.startfile(f"steam://rungameid/{launch}")  # type: ignore[attr-defined]
            return
        if kind == "epic":
            if not re.fullmatch(r"com\.epicgames\.launcher://apps/[A-Za-z0-9._-]+%3A[A-Za-z0-9._-]+%3A[A-Za-z0-9._-]+\?action=launch&silent=true", launch):
                raise ActionError("bad_action", "Jeu Epic invalide")
            os.startfile(launch)  # type: ignore[attr-defined]
            return
        if not os.path.exists(launch):
            raise ActionError("app_unavailable", f"{entry['name']} est introuvable (désinstallée ou déplacée). Actualise la liste des applications.")
        exe = launch if kind == "exe" else entry.get("target") or ""
        if (kind == "exe" or args) and exe.lower().endswith(".exe") and os.path.exists(exe):
            try:
                subprocess.Popen([exe] + list(args or []), cwd=os.path.dirname(exe), creationflags=self.DETACHED, close_fds=True)
                return
            except OSError:
                if args:
                    raise
        os.startfile(launch)  # type: ignore[attr-defined]  # .lnk / .url / .exe détectés uniquement

    @staticmethod
    def accepts_url(entry):
        exe = entry["launch"] if entry["kind"] == "exe" else entry.get("target") or ""
        return entry["kind"] in ("exe", "lnk") and exe.lower().endswith(".exe") and os.path.exists(exe)

    def open_url(self, url, browser_entry=None):
        if browser_entry and self.accepts_url(browser_entry):
            self.launch_app(browser_entry, [url])
            return
        os.startfile(url)  # type: ignore[attr-defined]  # navigateur par défaut de Windows

    def hotkey(self, keys):
        from . import winkeys
        winkeys.send_combo(keys)

    def volume(self, op, steps):
        from . import winkeys
        vk = {"up": winkeys.VK_VOLUME_UP, "down": winkeys.VK_VOLUME_DOWN, "mute": winkeys.VK_VOLUME_MUTE}[op]
        for _ in range(steps):
            winkeys.tap(vk, extended=True)

    def media(self, op):
        from . import winkeys
        vk = {"playpause": winkeys.VK_MEDIA_PLAY_PAUSE, "next": winkeys.VK_MEDIA_NEXT_TRACK,
              "prev": winkeys.VK_MEDIA_PREV_TRACK, "stop": winkeys.VK_MEDIA_STOP}[op]
        winkeys.tap(vk, extended=True)

    def type_text(self, text, enter):
        from . import winkeys
        winkeys.type_text(text)
        if enter:
            winkeys.send_combo(["enter"])

    def open_shell(self, shell_name):
        subprocess.Popen(["explorer.exe", shell_name], close_fds=True)

    def open_path(self, path):
        if not os.path.exists(path):
            raise ActionError("place_unavailable", "Ce dossier ou fichier n'existe plus. Ajoute-le de nouveau depuis le PC.")
        if os.path.isfile(path) and path.lower().endswith(DANGEROUS_EXT):
            raise ActionError("forbidden", "Ce type de fichier ne peut pas être ouvert par NEXUS DECK")
        os.startfile(path)  # type: ignore[attr-defined]

    def system(self, op, page=""):
        import ctypes
        from . import winkeys

        def u32():
            return ctypes.windll.user32  # type: ignore[attr-defined]
        if op == "lock":
            u32().LockWorkStation()
        elif op == "sleep":
            ctypes.windll.powrprof.SetSuspendState(0, 0, 0)  # type: ignore[attr-defined]
        elif op in ("shutdown", "restart", "signout"):
            flag = {"shutdown": "/s", "restart": "/r", "signout": "/l"}[op]
            args = ["shutdown.exe", flag] + ([] if op == "signout" else ["/t", "0"])
            subprocess.Popen(args, creationflags=self.NO_WINDOW, close_fds=True)
        elif op == "monitor_off":
            u32().PostMessageW(0xFFFF, 0x0112, 0xF170, 2)  # WM_SYSCOMMAND / SC_MONITORPOWER
        elif op == "showdesktop":
            winkeys.send_combo(["win", "d"])
        elif op == "taskview":
            winkeys.send_combo(["win", "tab"])
        elif op == "screenshot":
            winkeys.send_combo(["win", "shift", "s"])
        elif op == "screenshot_full":
            winkeys.send_combo(["win", "printscreen"])
        elif op == "explorer":
            subprocess.Popen(["explorer.exe"], close_fds=True)
        elif op == "taskmgr":
            winkeys.send_combo(["ctrl", "shift", "esc"])
        elif op == "settings":
            os.startfile("ms-settings:" + page)  # type: ignore[attr-defined]  # page de la liste blanche

    def close_app(self, entry):
        exe = entry["launch"] if entry["kind"] == "exe" else entry.get("target") or ""
        if not exe.lower().endswith(".exe"):
            raise ActionError("cannot_close", f"Impossible de fermer {entry['name']} automatiquement (application sans programme .exe identifié).")
        r = subprocess.run(["taskkill", "/IM", ntpath.basename(exe)], creationflags=self.NO_WINDOW,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode not in (0,):
            raise ActionError("not_running", f"{entry['name']} n'est pas ouvert.")


def default_backend(dry_run=False):
    if dry_run or sys.platform != "win32":
        return DryRunBackend()
    return WindowsBackend()


class Executor:
    def __init__(self, library, backend, places=None, obs=None):
        self.library = library
        self.backend = backend
        self.places = places
        self.obs = obs
        self._sem = asyncio.Semaphore(2)

    def _app(self, action, what="Application"):
        entry = self.library.resolve(action.get("appId"), action.get("appName"))
        if not entry:
            raise ActionError("app_unknown", f"{what} « {action.get('appName') or action.get('appId')} » non trouvée sur ce PC. Actualise la liste des applications.")
        if not self.library.is_available(entry):
            raise ActionError("app_unavailable", f"{entry['name']} est indisponible (désinstallée ou déplacée). Actualise la liste des applications.")
        return entry

    async def run(self, action):
        action = normalize_action(action)
        if action["type"] in CLIENT_TYPES:
            raise ActionError("client_action", "Action gérée par l'interface")
        async with self._sem:
            return await self._run_one(action)

    async def _run_one(self, a):
        t, b = a["type"], self.backend
        if t == "app":
            entry = self._app(a)
            await asyncio.to_thread(b.launch_app, entry)
            return f"{entry['name']} lancé"
        if t == "close":
            entry = self._app(a)
            await asyncio.to_thread(b.close_app, entry)
            return f"{entry['name']} fermé"
        if t == "url":
            browser = self._app({"appId": a["browserAppId"], "appName": a.get("browserName")}, "Navigateur") if a.get("browserAppId") else None
            await asyncio.to_thread(b.open_url, a["url"], browser)
            return "Site ouvert"
        if t == "hotkey":
            await asyncio.to_thread(b.hotkey, a["keys"])
            return "Raccourci envoyé : " + "+".join(k.upper() for k in a["keys"])
        if t == "volume":
            if a["op"] == "set":
                await asyncio.to_thread(b.volume, "down", 50)          # 0 %
                if a["level"]:
                    await asyncio.to_thread(b.volume, "up", round(a["level"] / 2))  # 1 cran = 2 %
                return f"Volume réglé à {a['level']} %"
            await asyncio.to_thread(b.volume, a["op"], a["steps"])
            return {"up": "Volume +", "down": "Volume −", "mute": "Son coupé / rétabli"}[a["op"]]
        if t == "media":
            await asyncio.to_thread(b.media, a["op"])
            return "Commande envoyée"
        if t == "text":
            await asyncio.to_thread(b.type_text, a["text"], a["enter"])
            return "Texte écrit"
        if t == "open":
            kind, key = a["target"].split(":", 1)
            if kind == "known":
                label, shell = KNOWN_FOLDERS[key]
                await asyncio.to_thread(b.open_shell, shell)
                return f"{label} ouvert"
            place = self.places.get(key) if self.places else None
            if not place:
                raise ActionError("place_unknown", "Ce dossier ou fichier a été retiré. Ajoute-le de nouveau depuis le PC.")
            await asyncio.to_thread(b.open_path, place["path"])
            return f"{place['name']} ouvert"
        if t == "system":
            await asyncio.to_thread(b.system, a["op"], a.get("page", ""))
            return SYSTEM_OPS[a["op"]]
        if t == "obs":
            if not self.obs:
                raise ActionError("obs_off", "OBS n'est pas configuré")
            return await self.obs.run(a)
        if t == "multi":
            done = 0
            for step in a["steps"]:
                if step["delayMs"]:
                    await asyncio.sleep(step["delayMs"] / 1000)
                await self._run_one(step["action"])
                done += 1
            return f"Séquence terminée ({done} étapes)"
        raise ActionError("bad_action", "Action inconnue")
