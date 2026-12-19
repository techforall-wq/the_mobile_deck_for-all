"""Configuration du deck (profils, pages, dossiers, boutons), stockée sur le PC.

Le PC est la source de vérité : le téléphone et le panneau PC lisent et modifient
la même configuration, synchronisée en temps réel. Chaque enregistrement
incrémente un numéro de révision pour éviter d'écraser une modification faite
en parallèle sur l'autre appareil.
"""
import json
import re
import secrets
import time

from .actions import ActionError, normalize_action
from .storage import load_json, save_json

MAX_BYTES = 4 * 1024 * 1024
MAX_PROFILES = 20
MAX_BOARDS = 120
MAX_SLOTS = 64
MAX_ICON_CHARS = 200_000
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
CATEGORIES = ["Général", "Gaming", "Stream", "Musique", "Bureau", "Création", "Système", "Autre"]


class ConfigError(Exception):
    pass


def _id():
    return secrets.token_hex(5)


def _txt(s, n):
    return re.sub(r"[\x00-\x1f\x7f]", "", str(s or ""))[:n]


def _button(label, color, action):
    return {"id": _id(), "label": label, "icon": {"type": "auto"}, "color": color, "action": action}


def _sys(label, op, color="#64748b", **kw):
    return _button(label, color, {"type": "system", "op": op, **kw})


def default_config():
    cols, rows = 5, 3
    n = cols * rows
    folder_id = _id()
    home = [
        _button("Chrome", "#4285f4", {"type": "app", "appId": "", "appName": "Google Chrome", "preset": "chrome"}),
        _button("YouTube", "#ff0033", {"type": "url", "url": "https://www.youtube.com", "preset": "youtube"}),
        _button("Volume −", "#22c55e", {"type": "volume", "op": "down", "steps": 2}),
        _button("Volume +", "#22c55e", {"type": "volume", "op": "up", "steps": 2}),
        _button("Muet", "#ef4444", {"type": "volume", "op": "mute", "steps": 1}),
        _button("Précédent", "#a855f7", {"type": "media", "op": "prev"}),
        _button("Lecture / Pause", "#a855f7", {"type": "media", "op": "playpause"}),
        _button("Suivant", "#a855f7", {"type": "media", "op": "next"}),
        _button("Téléchargements", "#f59e0b", {"type": "open", "target": "known:downloads", "name": "Téléchargements"}),
        _sys("Capture", "screenshot", "#06b6d4"),
        _sys("Bureau", "showdesktop", "#06b6d4"),
        _sys("Gest. tâches", "taskmgr", "#f59e0b"),
        _button("Jeux", "#f97316", {"type": "folder", "boardId": folder_id}),
        _sys("Verrouiller", "lock", "#6366f1"),
        None,
    ]
    windows = [
        _sys("Explorateur", "explorer", "#f59e0b"),
        _sys("Paramètres", "settings", "#64748b", page=""),
        _button("Documents", "#3b82f6", {"type": "open", "target": "known:documents", "name": "Documents"}),
        _button("Images", "#ec4899", {"type": "open", "target": "known:pictures", "name": "Images"}),
        _button("Corbeille", "#64748b", {"type": "open", "target": "known:recycle", "name": "Corbeille"}),
        _button("Copier", "#64748b", {"type": "hotkey", "keys": ["ctrl", "c"]}),
        _button("Coller", "#64748b", {"type": "hotkey", "keys": ["ctrl", "v"]}),
        _sys("Vue des tâches", "taskview", "#06b6d4"),
        _sys("Capture écran", "screenshot_full", "#06b6d4"),
        _sys("Éteindre l'écran", "monitor_off", "#334155"),
        _sys("Veille", "sleep", "#6366f1"),
        _sys("Redémarrer", "restart", "#f97316"),
        _sys("Éteindre", "shutdown", "#ef4444"),
        None, None,
    ]
    stream = [
        _button("Live", "#ef4444", {"type": "obs", "op": "stream_toggle"}),
        _button("Enregistrer", "#ef4444", {"type": "obs", "op": "record_toggle"}),
        _button("Pause enreg.", "#f59e0b", {"type": "obs", "op": "record_pause"}),
        _button("Replay", "#22c55e", {"type": "obs", "op": "replay_save"}),
        _button("Caméra virtuelle", "#6366f1", {"type": "obs", "op": "virtualcam_toggle"}),
    ] + [None] * (n - 5)
    page1, page2, page3 = _id(), _id(), _id()
    boards = {
        page1: {"id": page1, "name": "Accueil", "kind": "page", "category": "Général", "buttons": home},
        page2: {"id": page2, "name": "Windows", "kind": "page", "category": "Système", "buttons": windows},
        page3: {"id": page3, "name": "Stream", "kind": "page", "category": "Stream", "buttons": stream},
        folder_id: {"id": folder_id, "name": "Jeux", "kind": "folder", "category": "Gaming", "buttons": [None] * n},
    }
    return {"format": "nexus-deck-config", "version": 1,
            "profiles": [{"id": _id(), "name": "Principal", "cols": cols, "rows": rows,
                          "pages": [page1, page2, page3], "boards": boards}]}


def _sanitize_icon(icon):
    if not isinstance(icon, dict):
        return {"type": "auto"}
    t = icon.get("type")
    if t == "auto":
        return {"type": "auto"}
    if t == "icon" and re.fullmatch(r"[a-z0-9-]{1,40}", str(icon.get("value") or "")):
        return {"type": "icon", "value": icon["value"]}
    if t == "emoji":
        return {"type": "emoji", "value": _txt(icon.get("value"), 16) or "⬛"}
    if t == "text":
        return {"type": "text", "value": _txt(icon.get("value"), 4)}
    if t == "image":
        v = str(icon.get("value") or "")
        if len(v) <= MAX_ICON_CHARS and re.match(r"^data:image/(png|jpeg|webp|gif);base64,[A-Za-z0-9+/=]+$", v):
            return {"type": "image", "value": v}
    return {"type": "auto"}


def _sanitize_button(b):
    if b is None:
        return None
    if not isinstance(b, dict):
        raise ConfigError("Bouton invalide")
    try:
        action = normalize_action(b.get("action") or {"type": "none"})
    except ActionError as e:
        raise ConfigError(f"Bouton « {_txt(b.get('label'), 40)} » : {e.message}")
    color = b.get("color") if isinstance(b.get("color"), str) and COLOR_RE.match(b["color"]) else "#3b82f6"
    bid = b.get("id") if isinstance(b.get("id"), str) and ID_RE.match(b["id"]) else _id()
    return {"id": bid, "label": _txt(b.get("label"), 40), "icon": _sanitize_icon(b.get("icon")),
            "color": color, "action": action}


def sanitize_config(cfg):
    if not isinstance(cfg, dict):
        raise ConfigError("Configuration invalide")
    if len(json.dumps(cfg, ensure_ascii=False)) > MAX_BYTES:
        raise ConfigError("Configuration trop volumineuse (4 Mo max)")
    profiles = cfg.get("profiles")
    if not isinstance(profiles, list) or not 1 <= len(profiles) <= MAX_PROFILES:
        raise ConfigError(f"Il faut entre 1 et {MAX_PROFILES} profils")
    out_profiles, seen_pid, seen_btn = [], set(), set()
    for p in profiles:
        if not isinstance(p, dict):
            raise ConfigError("Profil invalide")
        pid = p.get("id") if isinstance(p.get("id"), str) and ID_RE.match(p["id"]) else _id()
        if pid in seen_pid:
            pid = _id()
        seen_pid.add(pid)
        try:
            cols = max(2, min(int(p.get("cols", 5)), 8))
            rows = max(2, min(int(p.get("rows", 3)), 8))
        except (TypeError, ValueError):
            cols, rows = 5, 3
        boards_in = p.get("boards")
        if not isinstance(boards_in, dict) or not 1 <= len(boards_in) <= MAX_BOARDS:
            raise ConfigError("Pages invalides")
        boards = {}
        for bid, b in boards_in.items():
            if not isinstance(b, dict) or not isinstance(bid, str) or not ID_RE.match(bid):
                raise ConfigError("Page invalide")
            buttons = b.get("buttons")
            if not isinstance(buttons, list) or len(buttons) > MAX_SLOTS:
                raise ConfigError("Trop de boutons sur une page (64 max)")
            clean = []
            for btn in buttons:
                sb = _sanitize_button(btn)
                if sb:
                    if sb["id"] in seen_btn:
                        sb["id"] = _id()
                    seen_btn.add(sb["id"])
                clean.append(sb)
            cat = b.get("category") if b.get("category") in CATEGORIES else "Général"
            boards[bid] = {"id": bid, "name": _txt(b.get("name"), 30) or "Page",
                           "kind": "folder" if b.get("kind") == "folder" else "page",
                           "category": cat, "buttons": clean}
        pages = [x for x in (p.get("pages") or []) if isinstance(x, str) and x in boards and boards[x]["kind"] == "page"]
        pages = list(dict.fromkeys(pages))
        if not pages:
            first = next((k for k, v in boards.items() if v["kind"] == "page"), None)
            if not first:
                raise ConfigError("Un profil doit contenir au moins une page")
            pages = [first]
        out_profiles.append({"id": pid, "name": _txt(p.get("name"), 30) or "Profil",
                             "cols": cols, "rows": rows, "pages": pages, "boards": boards})
    return {"format": "nexus-deck-config", "version": 1, "profiles": out_profiles}


class ConfigStore:
    def __init__(self, path, now=time.time):
        self.path = path
        self.now = now
        data = load_json(path, None)
        if isinstance(data, dict) and "config" in data:
            try:
                self.config = sanitize_config(data["config"])
                self.rev = int(data.get("rev", 1))
            except (ConfigError, ValueError, TypeError):
                self.config, self.rev = default_config(), 1
        else:
            self.config, self.rev = default_config(), 1
            self.save()

    def set(self, cfg, base_rev):
        """Remplace la configuration. Renvoie la nouvelle révision. Lève ConfigError."""
        if base_rev is not None and int(base_rev) != self.rev:
            raise ConfigError("conflict")
        self.config = sanitize_config(cfg)
        self.rev += 1
        self.save()
        return self.rev

    def find_button(self, profile_id, button_id):
        for p in self.config["profiles"]:
            if profile_id and p["id"] != profile_id:
                continue
            for b in p["boards"].values():
                for btn in b["buttons"]:
                    if btn and btn["id"] == button_id:
                        return btn
        return None

    def save(self):
        save_json(self.path, {"rev": self.rev, "savedAt": self.now(), "config": self.config})
