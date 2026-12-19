"""Serveur local NEXUS DECK : interface web (HTTP/HTTPS) + WebSocket temps réel.

Règles de sécurité :
- Le mode PC (code d'appairage, appareils, paramètres) n'est accessible que depuis
  le PC lui-même (127.0.0.1 / ::1).
- Un téléphone doit s'appairer avec le code à 6 chiffres affiché sur le PC, puis
  utilise un jeton secret propre à l'appareil (révocable).
- Les connexions WebSocket venant d'une autre origine (autre site web) sont refusées.
- Les actions passent par la liste blanche de actions.py.
"""
import asyncio
import io
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import WSMsgType, web

from . import VERSION, autostart
from .actions import ActionError, Executor, default_backend, normalize_action
from .apps import AppLibrary, run_powershell
from .certs import ensure_cert
from .icons import IconStore, known_folder_shell, system_icon_name
from .obs import OBSClient
from .places import Places
from .config_store import ConfigError, ConfigStore
from .netinfo import SysStats, hostname, lan_ips
from .pairing import PairError, PairingManager, clean_name
from .paths import resource_dir, web_dir

log = logging.getLogger("nexus.server")
LOCAL_IPS = {"127.0.0.1", "::1", "::ffff:127.0.0.1"}


class Client:
    def __init__(self, ws, ip, local):
        self.ws = ws
        self.ip = ip
        self.local = local
        self.authed = False
        self.admin = False
        self.device_id = None
        self.name = ""
        self.role = None
        self.apps_sub = False
        self._tokens = 60.0
        self._last = time.monotonic()

    def allow(self):
        """Limite : 20 messages/s en moyenne, rafale de 60."""
        now = time.monotonic()
        self._tokens = min(60.0, self._tokens + (now - self._last) * 20)
        self._last = now
        if self._tokens < 1:
            return False
        self._tokens -= 1
        return True

    async def send(self, obj):
        if self.ws.closed:
            return
        try:
            await self.ws.send_str(json.dumps(obj, ensure_ascii=False))
        except (ConnectionResetError, RuntimeError):
            pass


@web.middleware
async def security_headers(request, handler):
    resp = await handler(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
        "connect-src 'self' ws: wss:; script-src 'self'; frame-ancestors 'none'")
    if request.path.endswith((".html", ".js", ".css")) or request.path == "/":
        resp.headers["Cache-Control"] = "no-cache"
    return resp


class NexusServer:
    def __init__(self, data_dir, port=8765, host=None, https=True, backend=None,
                 scanner=None, web_root=None, scan_on_start=True, watch_interval=60, allow_private_favicons=False):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.port = port
        self.host = host
        self.want_https = https
        self.https_port = None
        self.web_root = Path(web_root) if web_root else web_dir()
        self.pairing = PairingManager(self.data_dir / "devices.json")
        self.config = ConfigStore(self.data_dir / "config.json")
        self.icons = IconStore(self.data_dir, allow_private=allow_private_favicons)
        self.library = AppLibrary(self.data_dir / "library.json", scanner, icons=self.icons)
        self.places = Places(self.data_dir / "places.json")
        self.obs = OBSClient(self.data_dir / "obs.json")
        self.backend = backend or default_backend()
        self.executor = Executor(self.library, self.backend, self.places, self.obs)
        self._icon_jobs = set()
        self.clients = set()
        self.stats = SysStats()
        self.scan_on_start = scan_on_start
        self.watch_interval = watch_interval
        self.listeners = []
        self.loop = None
        self._tasks = []
        self._runner = None
        self._last_code = None

    # ------------------------------------------------------------------ #
    # Infos
    # ------------------------------------------------------------------ #
    def pc_info(self):
        return {"hostname": hostname(), "os": self.stats.os_name(), "version": VERSION,
                "ips": lan_ips(), "port": self.port, "httpsPort": self.https_port,
                "dataDir": str(self.data_dir)}

    def device_list(self):
        online = {c.device_id for c in self.clients if c.authed and c.device_id}
        devs = self.pairing.list_devices()
        for d in devs:
            d["online"] = d["id"] in online
        return devs

    def phones_online(self):
        return sum(1 for c in self.clients if c.authed and c.device_id)

    def _emit(self, event):
        for fn in list(self.listeners):
            try:
                fn(event)
            except Exception:  # noqa: BLE001
                log.exception("listener")

    # ------------------------------------------------------------------ #
    # HTTP
    # ------------------------------------------------------------------ #
    def build_app(self):
        app = web.Application(middlewares=[security_headers], client_max_size=6 * 1024 * 1024)
        app.router.add_get("/", self.index)
        app.router.add_get("/api/ping", self.ping)
        app.router.add_get("/api/qr.svg", self.qr)
        app.router.add_get("/ws", self.ws_handler)
        app.router.add_get("/icons/{name}", self.icon_file)
        if self.web_root.exists():
            app.router.add_static("/", str(self.web_root), show_index=False, follow_symlinks=False)
        return app

    async def index(self, request):
        f = self.web_root / "index.html"
        if not f.exists():
            return web.Response(status=500, text="Interface web introuvable")
        return web.FileResponse(f)

    async def icon_file(self, request):
        f = self.icons.file_for(request.match_info["name"])
        if not f:
            return web.Response(status=404)
        return web.FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable"})

    async def ping(self, request):
        return web.json_response({"app": "nexus-deck", "version": VERSION})

    async def qr(self, request):
        ip = request.query.get("ip", "")
        secure = request.query.get("https") == "1"
        if ip not in lan_ips():
            return web.Response(status=404)
        port = self.https_port if secure else self.port
        if not port:
            return web.Response(status=404)
        try:
            import segno
        except ImportError:
            return web.Response(status=404)
        url = f"{'https' if secure else 'http'}://{ip}:{port}/"
        buf = io.BytesIO()
        segno.make(url, error="m").save(buf, kind="svg", scale=6, dark="#0b0b10", light="#ffffff", border=2, xmldecl=False)
        return web.Response(body=buf.getvalue(), content_type="image/svg+xml")

    # ------------------------------------------------------------------ #
    # WebSocket
    # ------------------------------------------------------------------ #
    async def ws_handler(self, request):
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc.lower() != (request.host or "").lower():
            log.warning("Connexion refusée : origine %s", origin)
            return web.Response(status=403, text="Origine refusée")
        ip = request.remote or ""
        local = ip in LOCAL_IPS
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=6 * 1024 * 1024)
        await ws.prepare(request)
        c = Client(ws, ip, local)
        self.clients.add(c)
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    if not c.allow():
                        await c.send({"t": "error", "error": "rate_limited"})
                        continue
                    if not c.authed and len(msg.data) > 4096:
                        await ws.close(code=1009)
                        break
                    try:
                        data = json.loads(msg.data)
                        if not isinstance(data, dict):
                            raise ValueError
                    except ValueError:
                        await c.send({"t": "error", "error": "bad_json"})
                        continue
                    try:
                        await self.dispatch(c, data)
                    except Exception:  # noqa: BLE001
                        log.exception("Erreur de traitement")
                        await c.send({"t": "result", "reqId": data.get("reqId"), "ok": False,
                                      "error": "internal", "message": "Erreur interne du compagnon"})
                elif msg.type == WSMsgType.ERROR:
                    break
        finally:
            self.clients.discard(c)
            if c.device_id:
                await self.broadcast_devices()
                self._emit("devices")
        return ws

    async def welcome(self, c):
        msg = {"t": "welcome", "role": c.role, "admin": c.admin, "pc": self.pc_info(),
               "config": self.config.config, "rev": self.config.rev, "icons": self.button_icons(),
               "places": self.places.public_list(), "obs": self.obs.public_config(),
               "appsMeta": {"count": len(self.library.apps), "scannedAt": self.library.scanned_at,
                            "scanning": self.library.scanning}}
        if c.device_id:
            msg["device"] = {"id": c.device_id, "name": c.name}
        if c.admin:
            code, exp = self.pairing.current_code()
            msg["code"] = {"code": code, "expiresAt": exp, "now": time.time()}
            msg["devices"] = self.device_list()
            msg["autostart"] = {"supported": autostart.supported(), "enabled": autostart.is_enabled()}
        await c.send(msg)

    async def dispatch(self, c, d):
        t = d.get("t")
        req = d.get("reqId")

        async def result(ok, message="", error=None, **extra):
            await c.send({"t": "result", "reqId": req, "ok": ok, "message": message, "error": error, **extra})

        if t == "ping":
            await c.send({"t": "pong", "time": time.time()})
            return
        if t == "hello":
            c.role = "pc" if d.get("role") == "pc" else "phone"
            if c.role == "pc":
                if not c.local:
                    await c.send({"t": "error", "error": "pc_mode_local_only"})
                    return
                c.authed, c.admin, c.name = True, True, "PC"
                await self.welcome(c)
                return
            dev = self.pairing.authenticate(d.get("deviceId"), d.get("token"), c.ip)
            if dev:
                c.authed, c.device_id, c.name = True, dev["id"], dev["name"]
                await self.welcome(c)
                await self.broadcast_devices()
                self._emit("devices")
            else:
                await c.send({"t": "auth_required", "reason": "invalid_token" if d.get("token") else "new"})
            return
        if t == "pair":
            if c.authed:
                await c.send({"t": "pair_error", "reason": "already_authenticated"})
                return
            c.role = "phone"
            try:
                did, tok = self.pairing.try_pair(c.ip, d.get("code"), d.get("name"))
            except PairError as e:
                log.info("Appairage refusé (%s) depuis %s", e.reason, c.ip)
                await c.send({"t": "pair_error", "reason": e.reason, "retryAfter": e.retry_after})
                return
            c.authed, c.device_id, c.name = True, did, clean_name(d.get("name"))
            log.info("Nouvel appareil appairé : %s (%s)", c.name, c.ip)
            await c.send({"t": "paired", "deviceId": did, "token": tok, "name": c.name})
            await self.welcome(c)
            await self.broadcast_code()
            await self.broadcast_devices()
            self._emit("paired")
            return

        if not c.authed:
            await c.send({"t": "auth_required", "reason": "new"})
            return

        # ---------------- commandes authentifiées ----------------
        if t in ("run", "test_action"):
            if t == "run":
                btn = self.config.find_button(d.get("profileId"), d.get("buttonId"))
                if not btn:
                    await result(False, "Bouton introuvable (configuration modifiée ?)", "unknown_button")
                    return
                action = btn["action"]
            else:
                action = d.get("action")
            try:
                msg = await self.executor.run(action)
                await result(True, msg)
            except ActionError as e:
                await result(False, e.message, e.code)
            except OSError as e:
                log.warning("Échec d'exécution : %s", e)
                await result(False, f"Windows a refusé l'action : {e.strerror or e}", "os_error")
            return
        if t == "config_get":
            await c.send({"t": "config", "config": self.config.config, "rev": self.config.rev, "icons": self.button_icons()})
            return
        if t == "config_set":
            try:
                rev = self.config.set(d.get("config"), d.get("baseRev"))
            except ConfigError as e:
                if str(e) == "conflict":
                    await result(False, "La configuration a été modifiée sur un autre appareil. Réessaie.", "conflict")
                    await c.send({"t": "config", "config": self.config.config, "rev": self.config.rev, "icons": self.button_icons()})
                else:
                    await result(False, str(e), "invalid_config")
                return
            await result(True, "Enregistré", rev=rev)
            await self.broadcast({"t": "config", "config": self.config.config, "rev": rev, "by": c.name,
                                  "icons": self.button_icons()})
            return
        if t == "apps_get":
            c.apps_sub = True
            await c.send(self.apps_message())
            return
        if t == "apps_refresh":
            asyncio.ensure_future(self.refresh_apps())
            await result(True, "Actualisation lancée")
            return
        if t == "icon_preview":
            try:
                a = normalize_action(d.get("action"))
            except ActionError:
                a = None
            url = await self.resolve_icon(a, wait=True) if a else None
            await result(True, "", url=url)
            return
        if t == "places_get":
            await c.send({"t": "places", "places": self.places.public_list()})
            return
        if t == "obs_info":
            await result(True, "", obs=await self.obs.info())
            return
        if t == "logout" and c.device_id:
            self.pairing.revoke(c.device_id)
            await c.send({"t": "logged_out"})
            await self.broadcast_devices()
            self._emit("devices")
            await c.ws.close()
            return

        # ---------------- commandes réservées au PC ----------------
        if not c.admin:
            await result(False, "Réservé au PC", "forbidden")
            return
        if t == "new_code":
            self.pairing.new_code()
            await self.broadcast_code()
            self._emit("code")
            await result(True, "Nouveau code généré")
        elif t == "device_revoke":
            await self.revoke(d.get("id"))
            await result(True, "Appareil retiré")
        elif t == "revoke_all":
            for dev in list(self.pairing.devices):
                await self.revoke(dev)
            await result(True, "Tous les appareils ont été retirés")
        elif t in ("place_add", "place_browse"):
            path = d.get("path")
            if t == "place_browse":
                path = await self.browse("folder" if d.get("kind") == "folder" else "file")
                if not path:
                    await result(False, "Aucun élément choisi", "cancelled")
                    return
            try:
                item = self.places.add(path, d.get("name") or "")
            except ValueError as e:
                await result(False, str(e), "invalid")
                return
            await self.broadcast({"t": "places", "places": self.places.public_list()})
            await result(True, f"« {item['name']} » ajouté", place=item)
            asyncio.ensure_future(self.refresh_icons())
        elif t == "place_remove":
            self.places.remove(d.get("id"))
            await self.broadcast({"t": "places", "places": self.places.public_list()})
            await result(True, "Retiré")
        elif t in ("app_add", "app_browse"):
            path = d.get("path")
            if t == "app_browse":
                path = await self.browse("app")
                if not path:
                    await result(False, "Aucune application choisie", "cancelled")
                    return
            try:
                name = self.library.add_manual(path, d.get("name") or "")
            except ValueError as e:
                await result(False, str(e), "invalid")
                return
            await result(True, f"« {name} » ajoutée : actualisation de la liste…")
            asyncio.ensure_future(self.refresh_apps())
        elif t == "app_remove":
            ok = self.library.remove_manual(d.get("id"))
            await result(ok, "Retirée" if ok else "Seules les applications ajoutées à la main peuvent être retirées")
            if ok:
                await self.broadcast(self.apps_message(), lambda x: x.authed and x.apps_sub)
        elif t == "obs_config":
            await self.obs.configure(d.get("enabled", True), d.get("host"), d.get("port"),
                                     d.get("password") if d.get("password") is not None else None)
            info = await self.obs.info()
            await self.broadcast({"t": "obs", "obs": self.obs.public_config()})
            await result(info["connected"], "OBS connecté" if info["connected"] else info.get("error", "OBS injoignable"), obs=info)
        elif t == "autostart_set":
            if not autostart.supported():
                await result(False, "Disponible uniquement sous Windows", "unsupported")
                return
            try:
                state = await asyncio.to_thread(autostart.set_enabled, bool(d.get("enabled")))
            except OSError as e:
                await result(False, f"Impossible de modifier le démarrage automatique : {e}", "os_error")
                return
            await result(True, "Démarrage automatique " + ("activé" if state else "désactivé"), enabled=state)
            self._emit("autostart")
        else:
            await result(False, "Commande inconnue", "unknown")

    # ------------------------------------------------------------------ #
    async def revoke(self, device_id):
        device_id = str(device_id or "")
        self.pairing.revoke(device_id)
        for cl in [x for x in self.clients if x.device_id == device_id]:
            await cl.send({"t": "revoked"})
            await cl.ws.close()
        await self.broadcast_devices()
        self._emit("devices")

    async def broadcast(self, obj, pred=lambda c: c.authed):
        await asyncio.gather(*(c.send(obj) for c in list(self.clients) if pred(c)), return_exceptions=True)

    async def broadcast_code(self):
        code, exp = self.pairing.current_code()
        self._last_code = code
        await self.broadcast({"t": "code", "code": code, "expiresAt": exp, "now": time.time()}, lambda c: c.admin)

    async def broadcast_devices(self):
        await self.broadcast({"t": "devices", "devices": self.device_list()}, lambda c: c.admin)

    def apps_message(self):
        return {"t": "apps", "apps": self.library.public_list(), "scannedAt": self.library.scanned_at,
                "scanning": self.library.scanning, "skipped": self.library.skipped[:300],
                "sources": self.library.sources}

    # ------------------------------------------------------------------ #
    # Vrais logos des boutons (icône « automatique »)
    # ------------------------------------------------------------------ #
    def _icon_source(self, a):
        t = a.get("type")
        if t in ("app", "close"):
            e = self.library.resolve(a.get("appId"), a.get("appName"))
            return ("url", e.get("iconUrl")) if e and e.get("iconUrl") else None
        if t == "url":
            return ("favicon", a.get("url"))
        if t == "open":
            kind, _, key = str(a.get("target", "")).partition(":")
            if kind == "known":
                return ("shell", known_folder_shell(key))
            p = self.places.get(key)
            return ("shell", p["path"]) if p else None
        if t == "system":
            n = system_icon_name(a.get("op"))
            return ("shell", n) if n else None
        if t == "obs":
            e = next((x for x in self.library.apps.values() if x["name"].lower().startswith("obs")), None)
            return ("url", e.get("iconUrl")) if e and e.get("iconUrl") else None
        if t == "multi" and a.get("steps"):
            return self._icon_source(a["steps"][0]["action"])
        return None

    def _icon_now(self, src):
        if not src or not src[1]:
            return None, False
        kind, val = src
        if kind == "url":
            return val, False
        if kind == "favicon":
            url, known = self.icons.favicon_cached(val)
            return url, not known
        if kind == "shell":
            if sys.platform != "win32":
                return None, False
            if val in self.icons.meta["shell"]:
                return self.icons.meta["shell"][val], False
            return None, True
        return None, False

    def button_icons(self):
        icons, todo = {}, []
        for p in self.config.config["profiles"]:
            for b in p["boards"].values():
                for btn in b["buttons"]:
                    if not btn or btn["icon"].get("type") != "auto":
                        continue
                    src = self._icon_source(btn["action"])
                    url, missing = self._icon_now(src)
                    if url:
                        icons[btn["id"]] = url
                    elif missing:
                        todo.append(src)
        if todo:
            key = tuple(sorted(set(todo)))
            if key not in self._icon_jobs:
                self._icon_jobs.add(key)
                asyncio.ensure_future(self._fetch_icons(list(set(todo)), key))
        return icons

    async def _fetch_one(self, src):
        kind, val = src
        if kind == "favicon":
            await self.icons.favicon(val)
        elif kind == "shell":
            await asyncio.to_thread(self.icons.extract_shell, [val], run_powershell)

    async def _fetch_icons(self, todo, key):
        sem = asyncio.Semaphore(4)

        async def one(src):
            async with sem:
                try:
                    await self._fetch_one(src)
                except Exception:  # noqa: BLE001
                    log.exception("Logo indisponible : %s", src)
        await asyncio.gather(*(one(s) for s in todo))
        self._icon_jobs.discard(key)
        await self.refresh_icons()

    async def refresh_icons(self):
        await self.broadcast({"t": "icons", "icons": self.button_icons()})

    async def resolve_icon(self, a, wait=False):
        src = self._icon_source(a)
        url, missing = self._icon_now(src)
        if url or not missing or not wait:
            return url
        try:
            await asyncio.wait_for(self._fetch_one(src), 10)
        except (asyncio.TimeoutError, Exception):  # noqa: BLE001
            return None
        return self._icon_now(src)[0]

    async def browse(self, kind):
        """Ouvre la fenêtre « Parcourir » de Windows sur le PC et renvoie le chemin choisi."""
        if sys.platform != "win32":
            return None
        script = None
        for cand in (resource_dir() / "pick_path.ps1", resource_dir() / "nexus" / "pick_path.ps1", Path(__file__).parent / "pick_path.ps1"):
            if cand.exists():
                script = cand
                break
        if not script:
            return None
        with tempfile.TemporaryDirectory(prefix="nexuspick-") as tmp:
            outp = os.path.join(tmp, "out.txt")
            cmd = ["powershell.exe", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", str(script),
                   "-Kind", kind, "-OutputFile", outp]
            try:
                await asyncio.to_thread(subprocess.run, cmd, timeout=600, creationflags=0x08000000)
                with open(outp, encoding="utf-8-sig") as f:
                    return f.read().strip() or None
            except (OSError, subprocess.SubprocessError):
                return None

    async def refresh_apps(self):
        if self.library.scanning:
            return
        await self.broadcast({"t": "apps_scanning"}, lambda c: c.authed)
        try:
            await self.library.refresh()
        except Exception:  # noqa: BLE001
            log.exception("Analyse des applications impossible")
        await self.broadcast(self.apps_message(), lambda c: c.authed and c.apps_sub)
        await self.broadcast({"t": "apps_meta", "count": len(self.library.apps),
                              "scannedAt": self.library.scanned_at, "scanning": False},
                             lambda c: c.authed and not c.apps_sub)
        await self.refresh_icons()
        self._emit("apps")

    # ------------------------------------------------------------------ #
    async def _status_loop(self):
        while True:
            await asyncio.sleep(5)
            s = await asyncio.to_thread(self.stats.sample)
            code, _ = self.pairing.current_code()
            if code != self._last_code:
                await self.broadcast_code()
                self._emit("code")
            await self.broadcast({"t": "status", "cpu": s["cpu"], "mem": s["mem"],
                                  "phones": self.phones_online(), "time": time.time()})

    async def _apps_loop(self):
        if self.scan_on_start:
            await self.refresh_apps()
        while True:
            await asyncio.sleep(self.watch_interval)
            try:
                if await self.library.changed_since_scan():
                    log.info("Nouveaux raccourcis détectés : actualisation")
                    await self.refresh_apps()
            except Exception:  # noqa: BLE001
                log.exception("Surveillance des applications")

    async def start(self):
        self.loop = asyncio.get_running_loop()
        self._runner = web.AppRunner(self.build_app(), access_log=None)
        await self._runner.setup()
        await web.TCPSite(self._runner, self.host, self.port).start()
        if self.want_https:
            ctx = await asyncio.to_thread(ensure_cert, str(self.data_dir), lan_ips(), hostname())
            if ctx:
                try:
                    await web.TCPSite(self._runner, self.host, self.port + 1, ssl_context=ctx).start()
                    self.https_port = self.port + 1
                except OSError as e:
                    log.warning("HTTPS indisponible : %s", e)
        self._last_code = self.pairing.current_code()[0]
        self._tasks = [asyncio.ensure_future(self._status_loop()), asyncio.ensure_future(self._apps_loop())]
        log.info("Serveur démarré sur le port %s (https : %s)", self.port, self.https_port)
        self._emit("started")

    async def stop(self):
        for t in self._tasks:
            t.cancel()
        try:
            await self.obs.close()
        except Exception:  # noqa: BLE001
            pass
        for c in list(self.clients):
            try:
                await c.ws.close()
            except Exception:  # noqa: BLE001
                pass
        if self._runner:
            await self._runner.cleanup()
        self._emit("stopped")
