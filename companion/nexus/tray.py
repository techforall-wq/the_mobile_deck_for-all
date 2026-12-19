"""Icône dans la zone de notification Windows (pystray)."""
import asyncio
import logging
import threading
import webbrowser

from . import autostart

log = logging.getLogger("nexus.tray")


def make_icon_image(size=64):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = size // 6
    d.rounded_rectangle([1, 1, size - 2, size - 2], radius=r, fill=(10, 10, 16, 255), outline=(0, 229, 255, 255), width=max(2, size // 24))
    cell = size // 5
    gap = (size - 3 * cell) // 4
    colors = [(0, 229, 255), (168, 85, 247), (0, 229, 255), (168, 85, 247), (255, 255, 255), (168, 85, 247),
              (0, 229, 255), (168, 85, 247), (0, 229, 255)]
    for i in range(9):
        x = gap + (i % 3) * (cell + gap)
        y = gap + (i // 3) * (cell + gap)
        d.rounded_rectangle([x, y, x + cell, y + cell], radius=max(2, cell // 4), fill=colors[i] + (255,))
    return img


class Tray:
    def __init__(self, server, loop: asyncio.AbstractEventLoop, panel_url: str):
        import pystray
        self.pystray = pystray
        self.server = server
        self.loop = loop
        self.panel_url = panel_url
        self.running = True
        self._last_phones = 0
        M = pystray.MenuItem
        self.icon = pystray.Icon(
            "NexusDeck", make_icon_image(), "NEXUS DECK",
            menu=pystray.Menu(
                M(lambda i: "NEXUS DECK — " + ("actif" if self.running else "arrêté"), None, enabled=False),
                M(lambda i: "Code d'appairage : " + self._code(), None, enabled=False),
                M(lambda i: f"Téléphones connectés : {self.server.phones_online()}", None, enabled=False),
                pystray.Menu.SEPARATOR,
                M("Ouvrir le panneau NEXUS DECK", self.open_panel, default=True),
                M("Générer un nouveau code", self.new_code),
                M("Actualiser les applications", self.refresh_apps),
                M(lambda i: "Arrêter le service" if self.running else "Démarrer le service", self.toggle_service),
                M("Démarrer avec Windows", self.toggle_autostart, checked=lambda i: autostart.is_enabled(),
                  visible=autostart.supported()),
                pystray.Menu.SEPARATOR,
                M("Quitter", self.quit),
            ))
        server.listeners.append(self.on_event)

    def _code(self):
        if not self.running:
            return "—"
        c = self.server.pairing.code
        return f"{c[:3]} {c[3:]}"

    def _submit(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def on_event(self, event):
        try:
            phones = self.server.phones_online()
            if event in ("paired",) or phones > self._last_phones:
                self.icon.notify("Téléphone connecté à NEXUS DECK", "NEXUS DECK")
            self._last_phones = phones
            self.icon.update_menu()
        except Exception:  # noqa: BLE001
            pass

    def open_panel(self, *_):
        webbrowser.open(self.panel_url)

    def new_code(self, *_):
        async def go():
            self.server.pairing.new_code()
            await self.server.broadcast_code()
            self.server._emit("code")
        self._submit(go())

    def refresh_apps(self, *_):
        self._submit(self.server.refresh_apps())

    def toggle_service(self, *_):
        if self.running:
            self._submit(self.server.stop()).result(10)
            self.running = False
        else:
            try:
                self._submit(self.server.start()).result(30)
                self.running = True
            except OSError as e:
                self.icon.notify(f"Impossible de démarrer : {e}", "NEXUS DECK")
        self.icon.update_menu()

    def toggle_autostart(self, *_):
        try:
            autostart.set_enabled(not autostart.is_enabled())
        except OSError as e:
            log.warning("autostart : %s", e)
        self.icon.update_menu()

    def quit(self, *_):
        try:
            if self.running:
                self._submit(self.server.stop()).result(10)
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.icon.stop()

    def run(self):
        self.icon.run()


def run_loop_in_thread():
    loop = asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, name="nexus-loop", daemon=True)
    t.start()
    return loop
