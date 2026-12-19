"""Pilotage d'OBS Studio via son serveur WebSocket intégré (obs-websocket 5, OBS 28 et plus).

Dans OBS : Outils › Paramètres du serveur WebSocket › cocher « Activer le serveur WebSocket »,
port 4455 par défaut, copier le mot de passe dans NEXUS DECK (panneau PC › Paramètres › OBS).
Le mot de passe reste sur le PC : il n'est jamais envoyé au téléphone.
"""
import asyncio
import base64
import hashlib
import itertools
import json
import logging

import aiohttp

from .actions import ActionError
from .storage import load_json, save_json

log = logging.getLogger("nexus.obs")


def auth_string(password, salt, challenge):
    secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()


class OBSClient:
    def __init__(self, path):
        self.path = path
        cfg = load_json(path, {})
        self.cfg = {"enabled": bool(cfg.get("enabled")), "host": str(cfg.get("host") or "127.0.0.1"),
                    "port": int(cfg.get("port") or 4455), "password": str(cfg.get("password") or "")}
        self._session = None
        self._ws = None
        self._reader = None
        self._pending = {}
        self._ids = itertools.count(1)
        self._lock = asyncio.Lock()
        self.last_error = ""

    # ---------- configuration ----------
    def public_config(self):
        return {"enabled": self.cfg["enabled"], "host": self.cfg["host"], "port": self.cfg["port"],
                "hasPassword": bool(self.cfg["password"])}

    async def configure(self, enabled, host, port, password=None):
        host = str(host or "127.0.0.1").strip()[:100]
        try:
            port = int(port)
        except (TypeError, ValueError):
            port = 4455
        self.cfg.update({"enabled": bool(enabled), "host": host, "port": max(1, min(port, 65535))})
        if password is not None:
            self.cfg["password"] = str(password)[:200]
        save_json(self.path, self.cfg)
        await self.close()

    # ---------- connexion ----------
    async def close(self):
        if self._reader:
            self._reader.cancel()
            self._reader = None
        if self._ws is not None:
            await self._ws.close()
        self._ws = None
        if self._session:
            await self._session.close()
        self._session = None
        for f in self._pending.values():
            if not f.done():
                f.set_exception(ActionError("obs_disconnected", "Connexion à OBS perdue"))
        self._pending.clear()

    async def _connect(self):
        if self._ws is not None and not self._ws.closed:
            return
        await self.close()
        if not self.cfg["enabled"]:
            raise ActionError("obs_off", "OBS n'est pas configuré. Sur le PC : panneau NEXUS DECK › Paramètres › OBS.")
        url = f"ws://{self.cfg['host']}:{self.cfg['port']}"
        self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, sock_connect=4))
        try:
            ws = await self._session.ws_connect(url, protocols=("obswebsocket.json",), heartbeat=20)
            hello = await ws.receive_json(timeout=5)
            if hello.get("op") != 0:
                raise ActionError("obs_protocol", "Réponse inattendue d'OBS")
            ident = {"rpcVersion": 1, "eventSubscriptions": 0}
            auth = hello.get("d", {}).get("authentication")
            if auth:
                if not self.cfg["password"]:
                    raise ActionError("obs_auth", "OBS demande un mot de passe : copie-le depuis OBS › Outils › Paramètres du serveur WebSocket.")
                ident["authentication"] = auth_string(self.cfg["password"], auth["salt"], auth["challenge"])
            await ws.send_json({"op": 1, "d": ident})
            msg = await ws.receive(timeout=5)
            if msg.type != aiohttp.WSMsgType.TEXT:
                if ws.close_code == 4009:
                    raise ActionError("obs_auth", "Mot de passe OBS incorrect.")
                raise ActionError("obs_protocol", "OBS a refusé la connexion.")
            if json.loads(msg.data).get("op") != 2:
                raise ActionError("obs_protocol", "OBS a refusé l'identification.")
        except ActionError:
            await self.close()
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            await self.close()
            raise ActionError("obs_unreachable", "OBS est fermé, ou son serveur WebSocket est désactivé (OBS › Outils › Paramètres du serveur WebSocket).")
        self._ws = ws
        self._reader = asyncio.ensure_future(self._read(ws))

    async def _read(self, ws):
        try:
            async for msg in ws:
                if msg.type != aiohttp.WSMsgType.TEXT:
                    continue
                m = json.loads(msg.data)
                if m.get("op") == 7:
                    f = self._pending.pop(m["d"].get("requestId"), None)
                    if f and not f.done():
                        f.set_result(m["d"])
        except (aiohttp.ClientError, ValueError, asyncio.CancelledError):
            pass
        finally:
            for f in self._pending.values():
                if not f.done():
                    f.set_exception(ActionError("obs_disconnected", "Connexion à OBS perdue"))
            self._pending.clear()

    async def request(self, rtype, data=None):
        async with self._lock:
            await self._connect()
        rid = str(next(self._ids))
        fut = asyncio.get_running_loop().create_future()
        self._pending[rid] = fut
        body = {"op": 6, "d": {"requestType": rtype, "requestId": rid}}
        if data:
            body["d"]["requestData"] = data
        try:
            await self._ws.send_json(body)
            res = await asyncio.wait_for(fut, 5)
        except (aiohttp.ClientError, ConnectionResetError, asyncio.TimeoutError):
            self._pending.pop(rid, None)
            await self.close()
            raise ActionError("obs_unreachable", "OBS ne répond pas.")
        st = res.get("requestStatus", {})
        if not st.get("result"):
            raise ActionError("obs_error", "OBS : " + (st.get("comment") or f"erreur {st.get('code')}"))
        return res.get("responseData") or {}

    # ---------- actions ----------
    async def info(self):
        try:
            scenes = (await self.request("GetSceneList")).get("scenes", [])
            inputs = (await self.request("GetInputList")).get("inputs", [])
            self.last_error = ""
            return {"connected": True, "scenes": [s["sceneName"] for s in reversed(scenes)],
                    "inputs": [i["inputName"] for i in inputs], **self.public_config()}
        except ActionError as e:
            self.last_error = e.message
            return {"connected": False, "error": e.message, "scenes": [], "inputs": [], **self.public_config()}

    async def run(self, a):
        op = a["op"]
        if op == "scene":
            await self.request("SetCurrentProgramScene", {"sceneName": a["scene"]})
            return f"Scène : {a['scene']}"
        if op == "mute_toggle":
            r = await self.request("ToggleInputMute", {"inputName": a["input"]})
            return f"{a['input']} : {'coupé' if r.get('inputMuted') else 'actif'}"
        simple = {"stream_toggle": ("ToggleStream", "Live"), "stream_start": ("StartStream", "Live démarré"),
                  "stream_stop": ("StopStream", "Live arrêté"), "record_toggle": ("ToggleRecord", "Enregistrement"),
                  "record_pause": ("ToggleRecordPause", "Pause de l'enregistrement"),
                  "virtualcam_toggle": ("ToggleVirtualCam", "Caméra virtuelle"), "replay_save": ("SaveReplayBuffer", "Replay sauvegardé")}
        req, label = simple[op]
        r = await self.request(req)
        if "outputActive" in r:
            return f"{label} : {'en cours' if r['outputActive'] else 'arrêté'}"
        return label
