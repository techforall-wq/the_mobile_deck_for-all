"""NEXUS DECK — programme compagnon Windows.

Usage :
  NexusDeck.exe                 démarre le service + icône de notification, ouvre le panneau
  NexusDeck.exe --background    démarre sans ouvrir le navigateur (démarrage automatique)
  python nexus_companion.py --no-tray     mode console (affiche adresse et code)
Options : --port 8765  --no-https  --dry-run (n'exécute aucune action, pour tester)
"""
import argparse
import asyncio
import json
import logging
import logging.handlers
import sys
import urllib.request
import webbrowser

from nexus import VERSION
from nexus.actions import default_backend
from nexus.netinfo import lan_ips
from nexus.paths import data_dir
from nexus.server import NexusServer


def setup_logging(folder, console):
    handlers = [logging.handlers.RotatingFileHandler(folder / "nexus.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")]
    if console and sys.stderr:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s", handlers=handlers)


def already_running(port):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/api/ping", timeout=1.5) as r:
            return json.load(r).get("app") == "nexus-deck"
    except Exception:  # noqa: BLE001
        return False


def print_banner(server):
    code = server.pairing.current_code()[0]
    print("\n  NEXUS DECK", VERSION)
    print("  Panneau PC      : http://localhost:%d" % server.port)
    for ip in lan_ips():
        print("  Sur l'iPhone    : http://%s:%d" % (ip, server.port), end="")
        print("   (écran allumé : https://%s:%d)" % (ip, server.https_port) if server.https_port else "")
    print("  Code d'appairage: %s %s   (Ctrl+C pour quitter)\n" % (code[:3], code[3:]))


def main():
    ap = argparse.ArgumentParser(description="NEXUS DECK — compagnon Windows")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-tray", action="store_true")
    ap.add_argument("--background", action="store_true")
    ap.add_argument("--no-https", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="n'exécute aucune action (test)")
    args = ap.parse_args()

    folder = data_dir()
    setup_logging(folder, console=args.no_tray)
    log = logging.getLogger("nexus")
    panel = f"http://localhost:{args.port}/#pc"

    if already_running(args.port):
        log.info("NEXUS DECK est déjà en cours d'exécution")
        if not args.background:
            webbrowser.open(panel)
        return 0

    server = NexusServer(folder, port=args.port, https=not args.no_https, backend=default_backend(args.dry_run))

    use_tray = not args.no_tray
    if use_tray:
        try:
            import pystray  # noqa: F401
            from PIL import Image  # noqa: F401
        except ImportError:
            use_tray = False
            log.warning("pystray/Pillow absents : mode console")

    if not use_tray:
        async def run():
            await server.start()
            print_banner(server)
            if not args.background:
                webbrowser.open(panel)
            await asyncio.Event().wait()
        try:
            asyncio.run(run())
        except KeyboardInterrupt:
            pass
        except OSError as e:
            print(f"Impossible de démarrer le serveur sur le port {args.port} : {e}")
            return 1
        return 0

    from nexus.tray import Tray, run_loop_in_thread
    loop = run_loop_in_thread()
    try:
        asyncio.run_coroutine_threadsafe(server.start(), loop).result(60)
    except OSError as e:
        log.error("Port %s indisponible : %s", args.port, e)
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, f"Le port {args.port} est déjà utilisé.\n{e}", "NEXUS DECK", 0x10)
        except Exception:  # noqa: BLE001
            pass
        return 1
    if not args.background:
        webbrowser.open(panel)
    Tray(server, loop, panel).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
