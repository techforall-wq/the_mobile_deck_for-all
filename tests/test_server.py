"""Tests réels du compagnon : serveur HTTP/WebSocket, appairage, sécurité, actions, persistance."""
import asyncio
import json
import os
import sys

import aiohttp
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "companion"))
sys.path.insert(0, os.path.dirname(__file__))

from helpers import FakeScanner  # noqa: E402
from nexus.actions import ActionError, DryRunBackend, normalize_action  # noqa: E402
from nexus.netinfo import lan_ips  # noqa: E402
from nexus.pairing import PairError, PairingManager  # noqa: E402
from nexus.server import NexusServer  # noqa: E402

WEB = os.path.join(os.path.dirname(__file__), "..", "web")


class WS:
    """Client WebSocket de test qui garde les messages reçus."""
    def __init__(self, session, url, headers=None):
        self.session, self.url, self.headers = session, url, headers or {}
        self.inbox = []

    async def __aenter__(self):
        self.ws = await self.session.ws_connect(self.url, headers=self.headers)
        return self

    async def __aexit__(self, *a):
        await self.ws.close()

    async def send(self, obj):
        await self.ws.send_str(json.dumps(obj))

    async def wait(self, t, timeout=5, pred=lambda m: True):
        for i, m in enumerate(self.inbox):
            if m.get("t") == t and pred(m):
                return self.inbox.pop(i)
        end = asyncio.get_event_loop().time() + timeout
        while True:
            left = end - asyncio.get_event_loop().time()
            if left <= 0:
                raise AssertionError(f"message {t!r} non reçu ; reçus : {[m.get('t') for m in self.inbox]}")
            msg = await self.ws.receive(timeout=left)
            if msg.type != aiohttp.WSMsgType.TEXT:
                raise AssertionError(f"connexion fermée en attendant {t!r} ({msg.type})")
            m = json.loads(msg.data)
            if m.get("t") == t and pred(m):
                return m
            self.inbox.append(m)

    async def req(self, obj, timeout=5):
        obj = dict(obj, reqId=str(id(obj)))
        await self.send(obj)
        return await self.wait("result", timeout, lambda m: m.get("reqId") == obj["reqId"])


@pytest.fixture
async def srv(tmp_path, unused_tcp_port_factory):
    port = unused_tcp_port_factory()
    while port + 1 > 65535:
        port = unused_tcp_port_factory()
    backend = DryRunBackend()
    s = NexusServer(tmp_path / "data", port=port, https=False, backend=backend,
                    scanner=FakeScanner(str(tmp_path / "lnk")), web_root=WEB, watch_interval=3600)
    await s.start()
    await asyncio.sleep(0.2)  # analyse initiale
    s.test_backend = backend
    yield s
    await s.stop()


def base(s, host="127.0.0.1"):
    return f"http://{host}:{s.port}"


async def pair_phone(session, s, host="127.0.0.1", name="iPhone test"):
    ws = WS(session, base(s, host).replace("http", "ws") + "/ws")
    await ws.__aenter__()
    await ws.send({"t": "hello", "role": "phone"})
    await ws.wait("auth_required")
    await ws.send({"t": "pair", "code": s.pairing.code, "name": name})
    paired = await ws.wait("paired")
    welcome = await ws.wait("welcome")
    return ws, paired, welcome


# ----------------------------------------------------------------------------
# 1. Démarrage du serveur + interface servie
# ----------------------------------------------------------------------------
async def test_server_starts_and_serves_ui(srv):
    async with aiohttp.ClientSession() as s:
        async with s.get(base(srv) + "/api/ping") as r:
            assert (await r.json())["app"] == "nexus-deck"
        async with s.get(base(srv) + "/") as r:
            body = await r.text()
            assert r.status == 200 and "NEXUS DECK" in body
            assert "default-src 'self'" in r.headers["Content-Security-Policy"]
        for f in ("/core.js", "/ui.js", "/styles.css", "/manifest.webmanifest", "/assets/icon-180.png"):
            async with s.get(base(srv) + f) as r:
                assert r.status == 200, f
        async with s.get(base(srv) + "/../companion/nexus/server.py") as r:
            assert r.status in (403, 404)


# ----------------------------------------------------------------------------
# 2. Génération du code
# ----------------------------------------------------------------------------
async def test_code_generation_and_local_pc_panel(srv):
    code = srv.pairing.code
    assert len(code) == 6 and code.isdigit()
    async with aiohttp.ClientSession() as s:
        async with WS(s, base(srv).replace("http", "ws") + "/ws") as pc:
            await pc.send({"t": "hello", "role": "pc"})
            w = await pc.wait("welcome")
            assert w["admin"] and w["code"]["code"] == code
            r = await pc.req({"t": "new_code"})
            assert r["ok"]
            c2 = await pc.wait("code")
            assert c2["code"] == srv.pairing.code and len(c2["code"]) == 6


def test_codes_are_random(tmp_path):
    codes = set()
    pm = PairingManager(tmp_path / "codes.json")
    for _ in range(200):
        codes.add(pm.new_code())
    assert len(codes) > 190


# ----------------------------------------------------------------------------
# 3. Connexion du téléphone (appairage) + protection force brute
# ----------------------------------------------------------------------------
async def test_pairing_wrong_then_right_code(srv):
    async with aiohttp.ClientSession() as s:
        async with WS(s, base(srv).replace("http", "ws") + "/ws") as ph:
            await ph.send({"t": "hello", "role": "phone"})
            await ph.wait("auth_required")
            wrong = "000000" if srv.pairing.code != "000000" else "111111"
            await ph.send({"t": "pair", "code": wrong, "name": "iPhone"})
            e = await ph.wait("pair_error")
            assert e["reason"] == "invalid_code"
            await ph.send({"t": "run", "buttonId": "x"})  # pas encore authentifié : refusé
            await ph.wait("auth_required")
            code_before = srv.pairing.code
            await ph.send({"t": "pair", "code": code_before, "name": "iPhone de Basma"})
            p = await ph.wait("paired")
            assert p["token"] and p["deviceId"]
            w = await ph.wait("welcome")
            assert not w["admin"] and "code" not in w  # le téléphone ne voit jamais le code
            assert srv.pairing.code != code_before  # code à usage unique
            dev = srv.pairing.devices[p["deviceId"]]
            assert p["token"] not in json.dumps(dev)  # seul le hash est stocké


def test_bruteforce_lockout_and_global_limit(tmp_path):
    t = [1000.0]
    pm = PairingManager(tmp_path / "d.json", now=lambda: t[0])
    good = pm.code
    bad = "000000" if good != "000000" else "111111"
    for i in range(4):
        with pytest.raises(PairError) as e:
            pm.try_pair("10.0.0.5", bad, "x")
        assert e.value.reason == "invalid_code"
    with pytest.raises(PairError) as e:
        pm.try_pair("10.0.0.5", bad, "x")
    assert e.value.retry_after == 30
    with pytest.raises(PairError) as e:  # même le bon code est refusé pendant le blocage
        pm.try_pair("10.0.0.5", good, "x")
    assert e.value.reason == "too_many_attempts"
    t[0] += 31
    with pytest.raises(PairError):
        pm.try_pair("10.0.0.5", bad, "x")
    assert pm.retry_after("10.0.0.5") == 60  # blocage doublé
    # Limite globale : 30 échecs toutes IP confondues
    for i in range(40):
        try:
            pm.try_pair(f"10.1.{i}.1", bad, "x")
        except PairError:
            pass
    with pytest.raises(PairError) as e:
        pm.try_pair("10.9.9.9", good, "x")
    assert e.value.reason == "too_many_attempts"
    # Expiration du code
    pm.new_code()
    t[0] += 601
    with pytest.raises(PairError) as e:
        pm.try_pair("10.50.0.1", pm.code, "x")
    assert e.value.reason == "code_expired"


# ----------------------------------------------------------------------------
# 4. Envoi de commandes (liste blanche) + 5. ouverture de Chrome
# ----------------------------------------------------------------------------
async def test_commands_execute_through_whitelist(srv):
    calls = srv.test_backend.calls
    async with aiohttp.ClientSession() as s:
        ph, paired, w = await pair_phone(s, srv)
        prof = w["config"]["profiles"][0]
        by_label = {b["label"]: b for bd in prof["boards"].values() for b in bd["buttons"] if b}
        # Bouton « Chrome » par défaut : résolu par nom dans la bibliothèque détectée
        r = await ph.req({"t": "run", "profileId": prof["id"], "buttonId": by_label["Chrome"]["id"]})
        assert r["ok"], r
        chrome = srv.library.resolve(None, "Google Chrome")
        assert ("launch_app", chrome["id"], None) in calls
        assert r["message"] == "Google Chrome lancé"
        # Volume, médias, raccourci
        for label, expected in [("Volume +", ("volume", "up", 2)), ("Muet", ("volume", "mute", 1)),
                                ("Lecture / Pause", ("media", "playpause")), ("Copier", ("hotkey", ("ctrl", "c")))]:
            r = await ph.req({"t": "run", "profileId": prof["id"], "buttonId": by_label[label]["id"]})
            assert r["ok"], (label, r)
            assert calls[-1] == expected
        # YouTube
        r = await ph.req({"t": "run", "profileId": prof["id"], "buttonId": by_label["YouTube"]["id"]})
        assert r["ok"] and calls[-1] == ("open_url", "https://www.youtube.com", None)
        # URL dans Chrome
        r = await ph.req({"t": "test_action", "action": {"type": "url", "url": "https://example.org/a?b=1", "browserAppId": chrome["id"]}})
        assert r["ok"] and calls[-1] == ("open_url", "https://example.org/a?b=1", chrome["id"])
        # Macro multi-étapes
        n = len(calls)
        r = await ph.req({"t": "test_action", "action": {"type": "multi", "steps": [
            {"delayMs": 0, "action": {"type": "hotkey", "keys": ["win", "d"]}},
            {"delayMs": 50, "action": {"type": "app", "appName": "Discord"}},
            {"delayMs": 50, "action": {"type": "media", "op": "next"}}]}})
        assert r["ok"] and len(calls) == n + 3
        # Refus : schémas dangereux, chemins, commandes arbitraires
        for bad in [{"type": "url", "url": "javascript:alert(1)"}, {"type": "url", "url": "file:///C:/Windows/System32/cmd.exe"},
                    {"type": "url", "url": "https://x.com/\" & calc"}, {"type": "app", "appId": "C:\\Windows\\System32\\cmd.exe"},
                    {"type": "hotkey", "keys": ["ctrl", "alt", "delete", "x"]}, {"type": "shell", "cmd": "calc"},
                    {"type": "hotkey", "keys": ["win", "r"]}, {"type": "app", "appName": "Invite de commandes"},
                    {"type": "multi", "steps": [{"action": {"type": "multi", "steps": []}}]}]:
            n = len(calls)
            r = await ph.req({"t": "test_action", "action": bad})
            assert not r["ok"], bad
            assert len(calls) == n
        # Une commande réservée au PC est refusée au téléphone
        r = await ph.req({"t": "new_code"})
        assert not r["ok"] and r["error"] == "forbidden"
        await ph.__aexit__()


def test_normalize_strips_unknown_fields():
    a = normalize_action({"type": "app", "appId": "abc", "path": "C:\\evil.exe", "args": ["/c", "x"]})
    assert a == {"type": "app", "appId": "abc", "appName": ""}
    with pytest.raises(ActionError):
        normalize_action({"type": "volume", "op": "max"})


async def test_unavailable_app_reported(srv):
    async with aiohttp.ClientSession() as s:
        ph, _, _ = await pair_phone(s, srv)
        vlc = srv.library.resolve(None, "VLC media player")
        os.remove(vlc["launch"])  # « désinstallée »
        await ph.send({"t": "apps_get"})
        apps = (await ph.wait("apps"))["apps"]
        assert [a for a in apps if a["name"] == "VLC media player"][0]["available"] is False
        r = await ph.req({"t": "test_action", "action": {"type": "app", "appId": vlc["id"]}})
        assert not r["ok"] and r["error"] == "app_unavailable" and "Actualise" in r["message"]
        r = await ph.req({"t": "test_action", "action": {"type": "app", "appName": "Logiciel inventé"}})
        assert not r["ok"] and r["error"] == "app_unknown"
        await ph.__aexit__()


async def test_apps_library_and_refresh(srv):
    async with aiohttp.ClientSession() as s:
        ph, _, _ = await pair_phone(s, srv)
        await ph.send({"t": "apps_get"})
        m = await ph.wait("apps")
        names = [a["name"] for a in m["apps"]]
        assert names == sorted(names, key=str.lower)
        assert set(names) == {"Discord", "Google Chrome", "Microsoft Edge", "Spotify", "Steam", "VLC media player"}
        chrome = [a for a in m["apps"] if a["name"] == "Google Chrome"][0]
        assert chrome["iconUrl"].startswith("/icons/") and chrome["category"] == "Navigateurs"
        async with s.get(base(srv) + chrome["iconUrl"]) as r:  # logo HD servi par le PC
            assert r.status == 200 and r.headers["Content-Type"] == "image/png"
            from PIL import Image
            import io
            assert Image.open(io.BytesIO(await r.read())).size == (192, 192)
        assert all(not a["isNew"] for a in m["apps"])  # première analyse : rien de « nouveau »
        # Nouvelle application installée
        srv.library.scanner.items.append({"name": "OBS Studio", "kind": "exe", "launch": __file__, "target": __file__,
                                          "icon": None, "source": "Program Files"})
        r = await ph.req({"t": "apps_refresh"})
        assert r["ok"]
        m = await ph.wait("apps", pred=lambda x: any(a["name"] == "OBS Studio" for a in x["apps"]))
        obs = [a for a in m["apps"] if a["name"] == "OBS Studio"][0]
        assert obs["isNew"] and obs["category"] == "Multimédia"
        await ph.__aexit__()


# ----------------------------------------------------------------------------
# 6. Déconnexion  7. Reconnexion
# ----------------------------------------------------------------------------
async def test_reconnect_with_token_then_revoke(srv):
    async with aiohttp.ClientSession() as s:
        ph, p, _ = await pair_phone(s, srv)
        await ph.__aexit__()  # coupure réseau / fermeture de Safari
        async with WS(s, base(srv).replace("http", "ws") + "/ws") as ph2:  # reconnexion automatique
            await ph2.send({"t": "hello", "role": "phone", "deviceId": p["deviceId"], "token": p["token"]})
            w = await ph2.wait("welcome")
            assert w["device"]["id"] == p["deviceId"]
            async with WS(s, base(srv).replace("http", "ws") + "/ws") as pc:
                await pc.send({"t": "hello", "role": "pc"})
                w = await pc.wait("welcome")
                assert [d for d in w["devices"] if d["id"] == p["deviceId"]][0]["online"]
                r = await pc.req({"t": "device_revoke", "id": p["deviceId"]})
                assert r["ok"]
            await ph2.wait("revoked")
        async with WS(s, base(srv).replace("http", "ws") + "/ws") as ph3:  # l'ancien jeton ne marche plus
            await ph3.send({"t": "hello", "role": "phone", "deviceId": p["deviceId"], "token": p["token"]})
            m = await ph3.wait("auth_required")
            assert m["reason"] == "invalid_token"


async def test_phone_logout(srv):
    async with aiohttp.ClientSession() as s:
        ph, p, _ = await pair_phone(s, srv)
        await ph.send({"t": "logout"})
        await ph.wait("logged_out")
        assert p["deviceId"] not in srv.pairing.devices


# ----------------------------------------------------------------------------
# 8. Persistance des configurations (édition depuis le téléphone ET le PC)
# ----------------------------------------------------------------------------
async def test_config_edit_sync_conflict_and_persistence(srv, tmp_path):
    async with aiohttp.ClientSession() as s:
        ph, _, w = await pair_phone(s, srv)
        async with WS(s, base(srv).replace("http", "ws") + "/ws") as pc:
            await pc.send({"t": "hello", "role": "pc"})
            wpc = await pc.wait("welcome")
            cfg, rev = w["config"], w["rev"]
            prof = cfg["profiles"][0]
            stream = prof["boards"][prof["pages"][1]]
            stream["buttons"][0] = {"id": "btnobs1", "label": "Discord", "icon": {"type": "emoji", "value": "💬"},
                                    "color": "#5865f2", "action": {"type": "app", "appName": "Discord", "appId": ""}}
            r = await ph.req({"t": "config_set", "config": cfg, "baseRev": rev})  # édition depuis le téléphone
            assert r["ok"] and r["rev"] == rev + 1
            m = await pc.wait("config")  # le PC reçoit la modification en temps réel
            assert m["config"]["profiles"][0]["boards"][prof["pages"][1]]["buttons"][0]["label"] == "Discord"
            # Édition depuis le PC
            cfg2 = m["config"]
            cfg2["profiles"][0]["boards"][prof["pages"][1]]["buttons"][0]["label"] = "Discord (PC)"
            r = await pc.req({"t": "config_set", "config": cfg2, "baseRev": m["rev"]})
            assert r["ok"]
            m2 = await ph.wait("config", pred=lambda x: x["rev"] == rev + 2)
            assert m2["config"]["profiles"][0]["boards"][prof["pages"][1]]["buttons"][0]["label"] == "Discord (PC)"
            # Conflit : le téléphone renvoie une version obsolète
            r = await ph.req({"t": "config_set", "config": cfg, "baseRev": rev + 1})
            assert not r["ok"] and r["error"] == "conflict"
            # Données invalides refusées
            bad = json.loads(json.dumps(m2["config"]))
            bad["profiles"][0]["boards"][prof["pages"][0]]["buttons"][0]["action"] = {"type": "url", "url": "javascript:x"}
            r = await pc.req({"t": "config_set", "config": bad, "baseRev": m2["rev"]})
            assert not r["ok"] and r["error"] == "invalid_config"
            # Le bouton édité s'exécute
            r = await ph.req({"t": "run", "profileId": prof["id"], "buttonId": "btnobs1"})
            assert r["ok"] and r["message"] == "Discord lancé"
            _ = wpc
        await ph.__aexit__()
    data_dir = srv.data_dir
    await srv.stop()
    # Redémarrage du compagnon : configuration et appareils conservés
    s2 = NexusServer(data_dir, port=srv.port, https=False, backend=DryRunBackend(),
                     scanner=FakeScanner(str(tmp_path / "lnk2")), web_root=WEB, scan_on_start=False)
    assert s2.config.rev == rev + 2
    assert s2.config.find_button(None, "btnobs1")["label"] == "Discord (PC)"
    assert len(s2.pairing.devices) == 1
    srv.start = srv.stop = (lambda *a: asyncio.sleep(0))  # évite un second stop dans la fixture


# ----------------------------------------------------------------------------
# Sécurité réseau : origine, mode PC distant
# ----------------------------------------------------------------------------
async def test_cross_origin_websocket_refused(srv):
    async with aiohttp.ClientSession() as s:
        with pytest.raises(aiohttp.WSServerHandshakeError) as e:
            await s.ws_connect(base(srv).replace("http", "ws") + "/ws", headers={"Origin": "https://site-malveillant.example"})
        assert e.value.status == 403


async def test_remote_device_cannot_use_pc_mode(srv):
    ips = lan_ips()
    if not ips:
        pytest.skip("pas d'IP réseau")
    async with aiohttp.ClientSession() as s:
        async with WS(s, f"ws://{ips[0]}:{srv.port}/ws") as remote:
            await remote.send({"t": "hello", "role": "pc"})
            e = await remote.wait("error")
            assert e["error"] == "pc_mode_local_only"
        # Mais un téléphone distant peut s'appairer normalement via le réseau
        ph, p, w = await pair_phone(s, srv, host=ips[0])
        assert srv.pairing.devices[p["deviceId"]]["last_ip"] == ips[0]
        async with s.get(f"http://{ips[0]}:{srv.port}/api/qr.svg?ip={ips[0]}") as r:
            txt = await r.text()
            assert r.status == 200 and "<svg" in txt and 'xmlns="http://www.w3.org/2000/svg"' in txt
        async with s.get(f"http://{ips[0]}:{srv.port}/api/qr.svg?ip=8.8.8.8") as r:
            assert r.status == 404
        await ph.__aexit__()
