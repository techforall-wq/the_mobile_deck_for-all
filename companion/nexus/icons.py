"""Vrais logos : stockage des icônes HD, logos des sites web (favicon), icônes Windows.

- Les icônes sont normalisées (marges transparentes retirées, carré, 192 px) et rangées
  dans %APPDATA%\\NexusDeck\\icons\\<empreinte>.png, servies en /icons/<empreinte>.png.
- Logos des sites : récupérés par le PC sur le site lui-même (apple-touch-icon, favicon),
  comme le fait un navigateur pour ses favoris. Jamais d'adresse réseau privée.
"""
import asyncio
import base64
import hashlib
import io
import ipaddress
import json
import logging
import os
import re
import socket
import sys
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

log = logging.getLogger("nexus.icons")
SIZE = 192
MAX_DOWNLOAD = 1_500_000
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def normalize_png(raw: bytes, cover=False):
    """Retourne un PNG carré 192 px, ou None si l'image est inutilisable."""
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(raw))
        if getattr(im, "format", "") == "ICO":
            sizes = sorted(im.info.get("sizes") or [im.size], key=lambda s: s[0] * s[1])
            im.size = sizes[-1]  # plus grande taille disponible du .ico
        im.load()
        im = im.convert("RGBA")
    except Exception:  # noqa: BLE001
        return None
    if im.width < 12 or im.height < 12:
        return None
    alpha = im.getchannel("A")
    lo, hi = alpha.getextrema()
    if hi == 0:  # transparence perdue : on rend l'image opaque
        im.putalpha(255)
        alpha = im.getchannel("A")
    if cover:  # jaquette de jeu : recadrage carré centré (haut de l'image)
        s = min(im.width, im.height)
        left = (im.width - s) // 2
        top = 0 if im.height > im.width else (im.height - s) // 2
        im = im.crop((left, top, left + s, top + s))
    else:
        bbox = alpha.point(lambda a: 255 if a > 8 else 0).getbbox()
        if bbox:
            im = im.crop(bbox)
        s = max(im.width, im.height)
        canvas = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        canvas.paste(im, ((s - im.width) // 2, (s - im.height) // 2))
        im = canvas
    im = im.resize((SIZE, SIZE), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


class IconStore:
    def __init__(self, data_dir, allow_private=False):
        self.dir = os.path.join(str(data_dir), "icons")
        os.makedirs(self.dir, exist_ok=True)
        self.meta_path = os.path.join(str(data_dir), "icon_cache.json")
        try:
            with open(self.meta_path, encoding="utf-8") as f:
                self.meta = json.load(f)
        except (OSError, ValueError):
            self.meta = {}
        self.meta.setdefault("favicons", {})   # origine -> {"url": ..., "ts": ...}
        self.meta.setdefault("shell", {})      # nom shell -> url
        self.allow_private = allow_private
        self._pending = {}

    def save_meta(self):
        tmp = self.meta_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.meta, f)
        os.replace(tmp, self.meta_path)

    # ---------- stockage ----------
    def put(self, raw: bytes, cover=False):
        png = normalize_png(raw, cover)
        if not png:
            return None
        h = hashlib.sha1(png).hexdigest()[:20]
        path = os.path.join(self.dir, h + ".png")
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(png)
        return f"/icons/{h}.png"

    def put_b64(self, b64):
        try:
            return self.put(base64.b64decode(b64))
        except (ValueError, TypeError):
            return None

    def file_for(self, name):
        if not re.fullmatch(r"[0-9a-f]{20}\.png", name or ""):
            return None
        p = os.path.join(self.dir, name)
        return p if os.path.exists(p) else None

    # ---------- icônes Windows (shell) ----------
    def shell_cached(self, name):
        return self.meta["shell"].get(name)

    def extract_shell(self, names, runner):
        """names : chemins ou 'shell:...'. runner = fonction PowerShell (apps.run_powershell)."""
        todo = [n for n in dict.fromkeys(names) if n and n not in self.meta["shell"]]
        if todo and sys.platform == "win32":
            res = runner({"icons": todo, "size": 256})
            for it in res.get("icons", []):
                if isinstance(it, dict) and it.get("name"):
                    self.meta["shell"][it["name"]] = self.put_b64(it["icon"]) if it.get("icon") else None
            self.save_meta()
        return {n: self.meta["shell"].get(n) for n in names}

    # ---------- logos de sites web ----------
    def favicon_cached(self, url):
        origin = _origin(url)
        e = self.meta["favicons"].get(origin) if origin else None
        if not e:
            return None, False
        fresh = e.get("url") or (time.time() - e.get("ts", 0) < 86400)  # un échec est retenté après 24 h
        return e.get("url"), bool(fresh)

    async def favicon(self, url):
        origin = _origin(url)
        if not origin:
            return None
        cached, known = self.favicon_cached(url)
        if known:
            return cached
        if origin in self._pending:
            return await asyncio.shield(self._pending[origin])
        fut = asyncio.ensure_future(self._fetch_favicon(url, origin))
        self._pending[origin] = fut
        try:
            return await fut
        finally:
            self._pending.pop(origin, None)

    async def _safe_host(self, host):
        if self.allow_private:
            return True
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(host, None)
        except OSError:
            return False
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True

    async def _get(self, session, url, limit=MAX_DOWNLOAD):
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or not await self._safe_host(parts.hostname):
            return None, None, url
        async with session.get(url, allow_redirects=True, max_redirects=4) as r:
            if r.status != 200:
                return None, None, str(r.url)
            data = await r.content.read(limit + 1)
            if len(data) > limit:
                return None, None, str(r.url)
            return data, r.headers.get("Content-Type", ""), str(r.url)

    async def _fetch_favicon(self, url, origin):
        import aiohttp
        result = None
        try:
            timeout = aiohttp.ClientTimeout(total=8)
            async with aiohttp.ClientSession(timeout=timeout, headers={"User-Agent": UA}, trust_env=not self.allow_private) as s:
                cands = []
                for page_url in dict.fromkeys([url, origin + "/"]):  # la page choisie, puis l'accueil du site
                    try:
                        page, ctype, final = await self._get(s, page_url)
                        if page and "html" in (ctype or "html"):
                            cands = _icon_links(page.decode("utf-8", "ignore"), final)
                    except (aiohttp.ClientError, asyncio.TimeoutError, UnicodeError):
                        pass
                    if cands:
                        break
                cands += [origin + "/apple-touch-icon.png", origin + "/favicon.ico"]
                for c in dict.fromkeys(cands):
                    try:
                        data, _, _ = await self._get(s, c)
                    except (aiohttp.ClientError, asyncio.TimeoutError):
                        continue
                    if data:
                        result = await asyncio.to_thread(self.put, data)
                        if result:
                            break
        except Exception as e:  # noqa: BLE001
            log.info("Logo du site %s indisponible : %s", origin, e)
        self.meta["favicons"][origin] = {"url": result, "ts": time.time()}
        self.save_meta()
        return result


def _origin(url):
    try:
        p = urlsplit(str(url))
    except ValueError:
        return None
    if p.scheme not in ("http", "https") or not p.netloc:
        return None
    return f"{p.scheme}://{p.netloc}".lower()


class _LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag != "link":
            return
        a = {k.lower(): (v or "") for k, v in attrs}
        rel = a.get("rel", "").lower()
        if "icon" in rel and a.get("href"):
            self.links.append((rel, a.get("sizes", ""), a["href"], a.get("type", "")))


def _icon_links(html, base):
    p = _LinkParser()
    try:
        p.feed(html[:400_000])
    except Exception:  # noqa: BLE001
        pass

    def score(item):
        rel, sizes, href, typ = item
        if href.lower().endswith(".svg") or "svg" in typ:
            return -1  # SVG non converti
        size = max([int(x) for x in re.findall(r"(\d+)x\d+", sizes)] or [0])
        if "apple-touch" in rel:
            size = max(size, 180)
        return size or 16
    ranked = sorted((x for x in p.links if score(x) >= 0), key=score, reverse=True)
    return [urljoin(base, x[2]) for x in ranked]


def known_folder_shell(kid):
    return {
        "desktop": "shell:Desktop", "documents": "shell:Personal", "downloads": "shell:Downloads",
        "pictures": "shell:My Pictures", "videos": "shell:My Video", "music": "shell:My Music",
        "thispc": "shell:MyComputerFolder", "recycle": "shell:RecycleBinFolder", "home": "shell:Profile",
    }.get(kid)


def windows_path(*parts):
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), *parts)


def system_icon_name(op):
    """Logo Windows réel pour certaines actions système (None = pictogramme)."""
    return {
        "explorer": windows_path("explorer.exe"),
        "taskmgr": windows_path("System32", "Taskmgr.exe"),
        "settings": "shell:AppsFolder\\windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel",
        "screenshot": "shell:AppsFolder\\Microsoft.ScreenSketch_8wekyb3d8bbwe!App",
    }.get(op)


def resolve_host_safe(host):
    try:
        return all(not ipaddress.ip_address(i[4][0]).is_private for i in socket.getaddrinfo(host, None))
    except OSError:
        return False
