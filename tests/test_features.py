"""Nouvelles fonctions : OBS (faux serveur OBS conforme au protocole v5), logos des sites,
logos automatiques des boutons, texte, dossiers, actions Windows, ajout manuel d'applications."""
import asyncio
import base64
import hashlib
import io
import json
import os
import sys

import aiohttp
from aiohttp import web
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "companion"))
sys.path.insert(0, os.path.dirname(__file__))

from helpers import FakeScanner, png_b64  # noqa: E402
from test_server import WS, base, pair_phone  # noqa: E402
from nexus.actions import DryRunBackend  # noqa: E402
from nexus.server import NexusServer  # noqa: E402

WEB = os.path.join(os.path.dirname(__file__), "..", "web")


# --------------------------------------------------------------------------- #
# Faux OBS (obs-websocket 5)
# --------------------------------------------------------------------------- #
class FakeOBS:
    def __init__(self, password="motdepasse"):
        self.password = password
        self.calls = []
        self.muted = False
        self.sockets = []

    async def close_all(self):  # OBS qui se ferme
        for ws in self.sockets:
            await ws.close()

    async def handler(self, request):
        ws = web.WebSocketResponse(protocols=("obswebsocket.json",))
        await ws.prepare(request)
        self.sockets.append(ws)
        salt, challenge = "sel123", "defi456"
        await ws.send_json({"op": 0, "d": {"obsWebSocketVersion": "5.5.0", "rpcVersion": 1,
                                           "authentication": {"salt": salt, "challenge": challenge}}})
        ident = await ws.receive_json()
        secret = base64.b64encode(hashlib.sha256((self.password + salt).encode()).digest()).decode()
        good = base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()
        if ident["d"].get("authentication") != good:
            await ws.close(code=4009)
            return ws
        await ws.send_json({"op": 2, "d": {"negotiatedRpcVersion": 1}})
        async for msg in ws:
            m = json.loads(msg.data)
            d = m["d"]
            self.calls.append((d["requestType"], d.get("requestData")))
            data = {}
            status = {"result": True, "code": 100}
            if d["requestType"] == "GetSceneList":
                data = {"scenes": [{"sceneName": "Pause"}, {"sceneName": "Jeu"}]}
            elif d["requestType"] == "GetInputList":
                data = {"inputs": [{"inputName": "Micro"}, {"inputName": "Son du bureau"}]}
            elif d["requestType"] == "ToggleInputMute":
                self.muted = not self.muted
                data = {"inputMuted": self.muted}
            elif d["requestType"] == "ToggleStream":
                data = {"outputActive": True}
            elif d["requestType"] == "SetCurrentProgramScene" and d["requestData"]["sceneName"] not in ("Jeu", "Pause"):
                status = {"result": False, "code": 600, "comment": "No source was found by the name of `x`."}
            await ws.send_json({"op": 7, "d": {"requestType": d["requestType"], "requestId": d["requestId"],
                                               "requestStatus": status, "responseData": data}})
        return ws


async def start_app(app, port):
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    return runner


async def make_server(tmp_path, port):
    s = NexusServer(tmp_path / "data", port=port, https=False, backend=DryRunBackend(),
                    scanner=FakeScanner(str(tmp_path / "lnk")), web_root=WEB, watch_interval=3600,
                    allow_private_favicons=True)
    await s.start()
    await asyncio.sleep(0.2)
    return s


async def test_obs_integration(tmp_path, unused_tcp_port_factory):
    obs = FakeOBS()
    app = web.Application()
    app.router.add_get("/", obs.handler)
    oport = unused_tcp_port_factory()
    runner = await start_app(app, oport)
    srv = await make_server(tmp_path, unused_tcp_port_factory())
    try:
        async with aiohttp.ClientSession() as s:
            ph, _, _ = await pair_phone(s, srv)
            r = await ph.req({"t": "test_action", "action": {"type": "obs", "op": "stream_toggle"}})
            assert not r["ok"] and "pas configuré" in r["message"]
            async with WS(s, base(srv).replace("http", "ws") + "/ws") as pc:
                await pc.send({"t": "hello", "role": "pc"})
                await pc.wait("welcome")
                r = await pc.req({"t": "obs_config", "enabled": True, "host": "127.0.0.1", "port": oport, "password": "faux"})
                assert not r["ok"] and "incorrect" in r["message"]
                r = await pc.req({"t": "obs_config", "enabled": True, "host": "127.0.0.1", "port": oport, "password": "motdepasse"})
                assert r["ok"] and r["obs"]["scenes"] == ["Jeu", "Pause"] and "Micro" in r["obs"]["inputs"]
                assert "password" not in json.dumps(r["obs"]).replace("hasPassword", "")  # le mot de passe ne sort jamais
            info = (await ph.req({"t": "obs_info"}))["obs"]
            assert info["connected"] and info["scenes"] == ["Jeu", "Pause"]
            r = await ph.req({"t": "test_action", "action": {"type": "obs", "op": "scene", "scene": "Jeu"}})
            assert r["ok"] and r["message"] == "Scène : Jeu"
            r = await ph.req({"t": "test_action", "action": {"type": "obs", "op": "mute_toggle", "input": "Micro"}})
            assert r["ok"] and r["message"] == "Micro : coupé"
            r = await ph.req({"t": "test_action", "action": {"type": "obs", "op": "stream_toggle"}})
            assert r["ok"] and r["message"] == "Live : en cours"
            r = await ph.req({"t": "test_action", "action": {"type": "obs", "op": "scene", "scene": "x"}})
            assert not r["ok"] and "OBS :" in r["message"]
            assert ("SetCurrentProgramScene", {"sceneName": "Jeu"}) in obs.calls
            await ph.__aexit__()
        # OBS fermé
        import time
        t0 = time.monotonic()
        await obs.close_all()
        await runner.cleanup()
        assert time.monotonic() - t0 < 5
        async with aiohttp.ClientSession() as s:
            ph, _, _ = await pair_phone(s, srv)
            t0 = time.monotonic()
            r = await ph.req({"t": "test_action", "action": {"type": "obs", "op": "record_toggle"}}, timeout=10)
            assert time.monotonic() - t0 < 6  # échec rapide et clair
            assert not r["ok"] and "OBS" in r["message"]
            await ph.__aexit__()
    finally:
        await srv.stop()


async def test_site_logo_and_auto_icons(tmp_path, unused_tcp_port_factory):
    # Faux site web avec apple-touch-icon
    wport = unused_tcp_port_factory()
    buf = io.BytesIO()
    Image.new("RGBA", (180, 180), (255, 0, 51, 255)).save(buf, "PNG")
    logo = buf.getvalue()
    site = web.Application()
    async def home(r):
        return web.Response(text='<html><head><link rel="icon" href="/fav.ico"><link rel="apple-touch-icon" sizes="180x180" href="/logo.png"></head></html>', content_type="text/html")

    async def logo_png(r):
        return web.Response(body=logo, content_type="image/png")
    site.router.add_get("/", home)
    site.router.add_get("/logo.png", logo_png)
    runner = await start_app(site, wport)
    srv = await make_server(tmp_path, unused_tcp_port_factory())
    try:
        async with aiohttp.ClientSession() as s:
            ph, _, w = await pair_phone(s, srv)
            prof = w["config"]["profiles"][0]
            btns = {b["label"]: b for bd in prof["boards"].values() for b in bd["buttons"] if b}
            # Logo réel de l'application Chrome détectée, automatiquement
            assert w["icons"][btns["Chrome"]["id"]] == srv.library.resolve(None, "Google Chrome")["iconUrl"]
            # Aperçu du logo d'un site
            url = f"http://127.0.0.1:{wport}/watch?v=1"
            r = await ph.req({"t": "icon_preview", "action": {"type": "url", "url": url}}, timeout=15)
            assert r["ok"] and r["url"].startswith("/icons/")
            async with s.get(base(srv) + r["url"]) as resp:
                im = Image.open(io.BytesIO(await resp.read()))
                assert im.size == (192, 192) and im.getpixel((96, 96))[:3] == (255, 0, 51)
            # Un bouton « site » enregistré reçoit ce logo
            cfg = w["config"]
            cfg["profiles"][0]["boards"][prof["pages"][2]]["buttons"][6] = {"id": "monsite1", "label": "Mon site", "icon": {"type": "auto"},
                                                                          "color": "#ff0033", "action": {"type": "url", "url": url}}
            r = await ph.req({"t": "config_set", "config": cfg, "baseRev": w["rev"]})
            assert r["ok"]
            m = await ph.wait("config")
            assert m["icons"]["monsite1"].startswith("/icons/")
            await ph.__aexit__()
        # Les adresses privées sont refusées pour les logos en usage normal
        from nexus.icons import IconStore
        strict = IconStore(tmp_path / "strict")
        assert await strict.favicon(f"http://127.0.0.1:{wport}/") is None
    finally:
        await srv.stop()
        await runner.cleanup()


async def test_text_folders_windows_close_volume(tmp_path, unused_tcp_port_factory):
    srv = await make_server(tmp_path, unused_tcp_port_factory())
    calls = srv.backend.calls
    try:
        async with aiohttp.ClientSession() as s:
            ph, _, _ = await pair_phone(s, srv)
            ok = lambda r: r["ok"] or (_ for _ in ()).throw(AssertionError(r))  # noqa: E731
            ok(await ph.req({"t": "test_action", "action": {"type": "text", "text": "Bonjour à tous 👋\nÀ bientôt", "enter": True}}))
            assert calls[-1] == ("text", "Bonjour à tous 👋\nÀ bientôt", True)
            ok(await ph.req({"t": "test_action", "action": {"type": "open", "target": "known:downloads"}}))
            assert calls[-1] == ("open_shell", "shell:Downloads")
            ok(await ph.req({"t": "test_action", "action": {"type": "system", "op": "lock"}}))
            assert calls[-1] == ("system", "lock", "")
            ok(await ph.req({"t": "test_action", "action": {"type": "system", "op": "settings", "page": "bluetooth"}}))
            assert calls[-1] == ("system", "settings", "bluetooth")
            ok(await ph.req({"t": "test_action", "action": {"type": "close", "appName": "Discord"}}))
            assert calls[-1] == ("close_app", srv.library.resolve(None, "Discord")["id"])
            n = len(calls)
            ok(await ph.req({"t": "test_action", "action": {"type": "volume", "op": "set", "level": 30}}))
            assert calls[n:] == [("volume", "down", 50), ("volume", "up", 15)]
            for bad in [{"type": "open", "target": "C:\\Windows"}, {"type": "open", "target": "known:system32"},
                        {"type": "system", "op": "format_c"}, {"type": "system", "op": "settings", "page": "../../x"},
                        {"type": "text", "text": ""}, {"type": "open", "target": "place:deadbeef00"}]:
                r = await ph.req({"t": "test_action", "action": bad})
                assert not r["ok"], bad
            # Le téléphone ne peut pas ajouter de dossier ni d'application
            for cmd in ({"t": "place_add", "path": str(tmp_path)}, {"t": "app_add", "path": "x.exe"}, {"t": "obs_config"}):
                r = await ph.req(cmd)
                assert not r["ok"] and r["error"] == "forbidden"
            # Le PC ajoute un dossier favori ; le téléphone peut ensuite l'ouvrir
            async with WS(s, base(srv).replace("http", "ws") + "/ws") as pc:
                await pc.send({"t": "hello", "role": "pc"})
                await pc.wait("welcome")
                folder = tmp_path / "Mes projets"
                folder.mkdir()
                r = await pc.req({"t": "place_add", "path": str(folder)})
                assert r["ok"]
                pid = r["place"]["id"]
                bat = tmp_path / "x.bat"
                bat.write_text("")
                r = await pc.req({"t": "place_add", "path": str(bat)})
                assert not r["ok"]
                exe = tmp_path / "MonOutil.exe"
                exe.write_text("")
                r = await pc.req({"t": "app_add", "path": str(exe)})
                assert r["ok"]
            places = await ph.wait("places")
            assert places["places"][0]["name"] == "Mes projets"
            ok(await ph.req({"t": "test_action", "action": {"type": "open", "target": "place:" + pid}}))
            assert calls[-1] == ("open_path", str(folder))
            await ph.__aexit__()
    finally:
        await srv.stop()
