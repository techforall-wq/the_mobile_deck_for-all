"""Appairage par code à 6 chiffres, jetons d'appareils et protection anti-force brute.

- Le code est généré et vérifié UNIQUEMENT par le PC.
- Un code sert une seule fois : il est renouvelé après chaque appairage réussi.
- Le code expire après CODE_TTL secondes.
- Après 5 échecs depuis une même adresse IP : blocage progressif (30 s, 60 s, ... jusqu'à 15 min).
- Au-delà de 30 échecs en 10 minutes (toutes IP confondues) : appairage suspendu 5 minutes.
- Les jetons d'appareils sont stockés uniquement sous forme d'empreinte SHA-256.
"""
import hashlib
import hmac
import re
import secrets
import time

from .storage import load_json, save_json

CODE_TTL = 600            # 10 minutes
IP_FREE_FAILS = 5
IP_BASE_LOCK = 30
IP_MAX_LOCK = 900
GLOBAL_WINDOW = 600
GLOBAL_MAX_FAILS = 30
GLOBAL_LOCK = 300
MAX_DEVICES = 20


class PairError(Exception):
    def __init__(self, reason: str, retry_after: int = 0):
        super().__init__(reason)
        self.reason = reason
        self.retry_after = int(retry_after)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def clean_name(name, default="Téléphone"):
    name = re.sub(r"[\x00-\x1f\x7f]", "", str(name or "")).strip()
    return name[:40] or default


class PairingManager:
    def __init__(self, path, now=time.time):
        self.path = path
        self.now = now
        data = load_json(path, {})
        self.devices = data.get("devices", {}) if isinstance(data, dict) else {}
        self.code = ""
        self.code_expires = 0.0
        self.ip_fails = {}          # ip -> {"count": int, "locked_until": float}
        self.global_fails = []      # horodatages des échecs
        self.global_locked_until = 0.0
        self._last_seen_save = 0.0
        self.new_code()

    # ---------- code ----------
    def new_code(self):
        self.code = f"{secrets.randbelow(1_000_000):06d}"
        self.code_expires = self.now() + CODE_TTL
        self.global_locked_until = 0.0
        self.global_fails = []
        return self.code

    def current_code(self):
        if self.now() >= self.code_expires:
            self.new_code()
        return self.code, self.code_expires

    # ---------- limitation ----------
    def retry_after(self, ip: str) -> int:
        t = self.now()
        wait = 0.0
        if self.global_locked_until > t:
            wait = self.global_locked_until - t
        entry = self.ip_fails.get(ip)
        if entry and entry["locked_until"] > t:
            wait = max(wait, entry["locked_until"] - t)
        return int(wait + 0.999)

    def _register_fail(self, ip: str):
        t = self.now()
        entry = self.ip_fails.setdefault(ip, {"count": 0, "locked_until": 0.0})
        entry["count"] += 1
        if entry["count"] >= IP_FREE_FAILS:
            lock = min(IP_BASE_LOCK * (2 ** (entry["count"] - IP_FREE_FAILS)), IP_MAX_LOCK)
            entry["locked_until"] = t + lock
        self.global_fails = [x for x in self.global_fails if t - x < GLOBAL_WINDOW]
        self.global_fails.append(t)
        if len(self.global_fails) >= GLOBAL_MAX_FAILS:
            self.global_locked_until = t + GLOBAL_LOCK

    def try_pair(self, ip: str, code, name):
        wait = self.retry_after(ip)
        if wait:
            raise PairError("too_many_attempts", wait)
        code = str(code or "").strip().replace(" ", "")
        if not re.fullmatch(r"\d{6}", code):
            self._register_fail(ip)
            raise PairError("invalid_code", self.retry_after(ip))
        if self.now() >= self.code_expires:
            raise PairError("code_expired")
        if not hmac.compare_digest(code, self.code):
            self._register_fail(ip)
            raise PairError("invalid_code", self.retry_after(ip))
        if len(self.devices) >= MAX_DEVICES:
            raise PairError("too_many_devices")
        # succès
        self.ip_fails.pop(ip, None)
        device_id = secrets.token_hex(8)
        token = secrets.token_urlsafe(32)
        t = self.now()
        self.devices[device_id] = {
            "id": device_id,
            "name": clean_name(name),
            "token_hash": _hash(token),
            "created": t,
            "last_seen": t,
            "last_ip": ip,
        }
        self.new_code()  # code à usage unique
        self.save()
        return device_id, token

    # ---------- jetons ----------
    def authenticate(self, device_id, token, ip=None):
        dev = self.devices.get(str(device_id or ""))
        if not dev or not token:
            return None
        if not hmac.compare_digest(dev["token_hash"], _hash(str(token))):
            return None
        dev["last_seen"] = self.now()
        if ip:
            dev["last_ip"] = ip
        if self.now() - self._last_seen_save > 60:
            self._last_seen_save = self.now()
            self.save()
        return dev

    def revoke(self, device_id) -> bool:
        if self.devices.pop(str(device_id), None) is not None:
            self.save()
            return True
        return False

    def list_devices(self):
        return [
            {k: v for k, v in d.items() if k != "token_hash"}
            for d in sorted(self.devices.values(), key=lambda d: d["created"])
        ]

    def save(self):
        save_json(self.path, {"devices": self.devices})
