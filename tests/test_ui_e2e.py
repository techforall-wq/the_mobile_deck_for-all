"""Test de bout en bout dans un vrai navigateur (Chrome) :
PC (localhost) + téléphone simulé (viewport iPhone, via l'IP réseau) sur le même serveur.
Captures d'écran enregistrées dans tests/screenshots/.
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "companion"))
sys.path.insert(0, os.path.dirname(__file__))

from helpers import FakeScanner  # noqa: E402
from nexus.actions import DryRunBackend  # noqa: E402
from nexus.netinfo import lan_ips  # noqa: E402
from nexus.server import NexusServer  # noqa: E402

pw = pytest.importorskip("playwright.async_api")
WEB = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "web"))
SHOTS = os.path.join(os.path.dirname(__file__), "screenshots")
CHROME = "/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else None
IPHONE = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "is_mobile": True, "has_touch": True,
          "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"}


def step(msg):
    print("  ✔", msg, flush=True)


async def test_full_flow(tmp_path, unused_tcp_port):
    os.makedirs(SHOTS, exist_ok=True)
    ips = lan_ips()
    assert ips, "aucune IP réseau"
    ip, port = ips[0], unused_tcp_port
    backend = DryRunBackend()
    srv = NexusServer(tmp_path / "data", port=port, https=True, backend=backend,
                      scanner=FakeScanner(str(tmp_path / "lnk")), web_root=WEB, watch_interval=3600)
    await srv.start()
    errors = []
    async with pw.async_playwright() as p:
        browser = await p.chromium.launch(executable_path=CHROME, args=["--no-sandbox", "--no-proxy-server"])
        try:
            # ---------------- PC ----------------
            pc_ctx = await browser.new_context(viewport={"width": 1280, "height": 900})
            pc = await pc_ctx.new_page()
            pc.on("pageerror", lambda e: errors.append(("pc", str(e))))
            pc.on("console", lambda m: m.type == "error" and errors.append(("pc-console", m.text)))
            await pc.goto(f"http://localhost:{port}/")
            await pc.get_by_role("button", name="Je suis sur mon PC").click()
            await pc.get_by_text("Comparaison des deux modes").wait_for()
            await pc.screenshot(path=f"{SHOTS}/01-pc-choix-modes.png", full_page=True)
            await pc.get_by_role("button", name="Ouvrir le panneau du compagnon").click()
            code_el = pc.locator(".code-display")
            await pc.wait_for_function("() => /\\d{3} \\d{3}/.test(document.querySelector('.code-display')?.textContent || '')")
            shown = (await code_el.text_content()).replace(" ", "")
            assert shown == srv.pairing.code
            await pc.wait_for_timeout(400)
            await pc.screenshot(path=f"{SHOTS}/02-pc-connexion-code.png", full_page=True)
            step(f"Panneau PC : code {shown} affiché, adresse http://{ip}:{port}")

            # ---------------- Téléphone ----------------
            ph_ctx = await browser.new_context(**IPHONE)
            ph = await ph_ctx.new_page()
            ph.on("pageerror", lambda e: errors.append(("phone", str(e))))
            ph.on("console", lambda m: m.type == "error" and errors.append(("phone-console", m.text)))
            await ph.goto(f"http://{ip}:{port}/")
            await ph.screenshot(path=f"{SHOTS}/03-iphone-accueil.png")
            await ph.get_by_role("button", name="Je suis sur mon téléphone").click()
            await ph.get_by_text("PC joignable").wait_for()
            bad = "000000" if srv.pairing.code != "000000" else "111111"
            await ph.locator(".code-input input").fill(bad)
            await ph.get_by_text("Code incorrect").wait_for()
            step("Mauvais code refusé par le PC")
            await ph.locator(".code-input input").fill(srv.pairing.code)
            await ph.locator(".deck .key", has_text="Volume +").wait_for()
            await pc.wait_for_function("() => document.body.innerText.includes('1 téléphone connecté')")
            new_code = (await code_el.text_content()).replace(" ", "")
            assert new_code == srv.pairing.code and new_code != shown
            await ph.screenshot(path=f"{SHOTS}/04-iphone-deck.png")
            step("iPhone appairé ; le PC affiche « 1 téléphone connecté » et un nouveau code")

            # Envoi de commandes
            await ph.locator(".deck .key", has_text="Volume +").click()
            await ph.wait_for_function("() => true")
            await asyncio.sleep(0.4)
            assert backend.calls[-1] == ("volume", "up", 2), backend.calls
            await ph.locator(".deck .key", has_text="Chrome").click()
            await asyncio.sleep(0.4)
            chrome = srv.library.resolve(None, "Google Chrome")
            assert backend.calls[-1] == ("launch_app", chrome["id"], None)
            step("Boutons Volume + et Chrome → commandes reçues et exécutées par le PC")

            # Paysage
            await ph.set_viewport_size({"width": 844, "height": 390})
            await asyncio.sleep(0.3)
            await ph.screenshot(path=f"{SHOTS}/05-iphone-deck-paysage.png")
            await ph.set_viewport_size({"width": 390, "height": 844})

            # Vrais logos : Chrome affiche l'icône HD de l'application détectée
            src = await ph.locator(".deck .key", has_text="Chrome").locator("img").get_attribute("src")
            assert src and src.startswith("/icons/")
            step("Le bouton Chrome affiche le vrai logo de l'application du PC")

            # Édition depuis le téléphone : nouveau bouton « Discord » (grandes tuiles)
            await ph.get_by_role("button", name="Modifier").click()
            await ph.locator(".deck .key.empty.add").first.click(force=True)
            await ph.get_by_text("Que doit faire ce bouton ?").wait_for()
            await ph.screenshot(path=f"{SHOTS}/06a-iphone-tuiles.png")
            await ph.locator(".tile", has_text="Ouvrir une application").click()
            await ph.get_by_placeholder("Tape le nom de l’application").fill("disc")
            await ph.screenshot(path=f"{SHOTS}/06-iphone-choix-application.png")
            await ph.locator(".modal .list-item", has_text="Discord").click()
            await ph.locator(".modal .preview-wrap img").wait_for()
            await ph.screenshot(path=f"{SHOTS}/07-iphone-editeur-bouton.png")
            assert await ph.locator(".modal input[placeholder='Nom du bouton']").input_value() == "Discord"
            await ph.locator(".modal").get_by_role("button", name="✓ Enregistrer").click()
            await ph.locator(".deck .key", has_text="Discord").wait_for()
            await ph.get_by_role("button", name="Modifier").click()  # quitter le mode édition
            step("Bouton Discord créé en 3 touches : tuile → application → Enregistrer (nom et logo automatiques)")

            # Synchronisation vers le panneau PC + édition depuis le PC
            await pc.get_by_role("button", name="🎛️ Mes boutons").click()
            await pc.locator(".pc-deck .key", has_text="Discord").wait_for()
            step("Le bouton apparaît instantanément dans « Mes boutons » sur le PC")
            await pc.get_by_role("button", name="Modifier").click()
            await pc.locator(".pc-deck .key", has_text="Discord").click(force=True)  # animation « wiggle » du mode édition
            name = pc.locator(".modal input[placeholder='Nom du bouton']")
            await name.fill("Discord PC")
            await pc.screenshot(path=f"{SHOTS}/08-pc-editeur-bouton.png")
            await pc.locator(".modal").get_by_role("button", name="✓ Enregistrer").click()
            await ph.locator(".deck .key", has_text="Discord PC").wait_for()
            step("Bouton renommé depuis le PC → mis à jour sur l'iPhone")
            await ph.locator(".deck .key", has_text="Discord PC").click()
            await asyncio.sleep(0.4)
            assert backend.calls[-1][0:2] == ("launch_app", srv.library.resolve(None, "Discord")["id"])
            step("Le nouveau bouton lance réellement l'application sélectionnée")

            # Macro depuis le PC (page « Stream », la page Accueil est pleine)
            await pc.locator(".deck-pages button", has_text="Stream").click()
            await ph.locator(".deck-pages button", has_text="Stream").click()
            await pc.locator(".pc-deck .key.empty.add").first.click(force=True)
            await pc.locator(".tile", has_text="Plusieurs actions").click()
            await pc.get_by_role("button", name="＋ Ajouter une étape").click()
            await pc.get_by_role("button", name="＋ Ajouter une étape").click()
            steps_sel = pc.locator(".modal .step-card select")
            await pc.locator(".modal .step-card").nth(1).locator("select").first.select_option("volume")
            await pc.locator(".modal input[placeholder='Nom du bouton']").fill("Ma macro")
            await pc.locator(".modal").get_by_role("button", name="✓ Enregistrer").click()
            await ph.locator(".deck .key", has_text="Ma macro").wait_for()
            n = len(backend.calls)
            await ph.locator(".deck .key", has_text="Ma macro").click()
            await asyncio.sleep(0.8)
            assert backend.calls[n:] == [("hotkey", ("ctrl", "c")), ("volume", "up", 2)], backend.calls[n:]
            step("Macro à 2 étapes créée sur le PC, exécutée depuis l'iPhone")
            # Écrire un texte + double appui pour « Éteindre »
            await pc.locator(".pc-deck .key.empty.add").first.click(force=True)
            await pc.locator(".tile", has_text="Écrire un texte").click()
            await pc.locator(".modal textarea").fill("Bonjour à tous 👋")
            await pc.locator(".modal .check-row input").check()
            await pc.locator(".modal").get_by_role("button", name="✓ Enregistrer").click()
            await ph.locator(".deck .key", has_text="Bonjour").wait_for()
            await ph.locator(".deck .key", has_text="Bonjour").click()
            await asyncio.sleep(0.4)
            assert backend.calls[-1] == ("text", "Bonjour à tous 👋", True)
            await pc.get_by_role("button", name="Modifier").click()
            await pc.screenshot(path=f"{SHOTS}/09-pc-mes-boutons.png", full_page=True)
            await ph.locator(".deck-pages button", has_text="Windows").click()
            n = len(backend.calls)
            await ph.locator(".deck .key", has_text="Éteindre").last.click()
            await asyncio.sleep(0.3)
            assert len(backend.calls) == n  # premier appui : demande de confirmation
            await ph.screenshot(path=f"{SHOTS}/09b-iphone-confirmation.png")
            await ph.locator(".deck .key", has_text="Éteindre").last.click()
            await asyncio.sleep(0.4)
            assert backend.calls[-1] == ("system", "shutdown", "")
            step("« Écrire un texte » fonctionne ; « Éteindre » demande un second appui de confirmation")

            # Mes applications
            await pc.get_by_role("button", name="🗂️ Mes applications").click()
            await pc.locator(".list-item", has_text="VLC media player").wait_for()
            await pc.screenshot(path=f"{SHOTS}/10-pc-mes-applications.png", full_page=True)
            step("« Mes applications » : liste des applications détectées avec icônes")

            # Persistance + reconnexion automatique (rechargement de Safari)
            await ph.reload()
            await ph.locator(".deck .key", has_text="Discord PC").wait_for()
            await ph.wait_for_function("() => document.querySelector('.conn-dot.on')")
            step("Rechargement de l'iPhone → reconnexion automatique sans code, configuration conservée")

            # Coupure du serveur puis reprise
            await srv.stop()
            await ph.locator(".offline-overlay:not(.hidden)").wait_for(timeout=8000)
            await ph.screenshot(path=f"{SHOTS}/11-iphone-deconnecte.png")
            srv2 = NexusServer(tmp_path / "data", port=port, https=False, backend=backend,
                               scanner=FakeScanner(str(tmp_path / "lnk")), web_root=WEB, watch_interval=3600)
            await srv2.start()
            await ph.wait_for_function("() => document.querySelector('.conn-dot.on')", timeout=15000)
            step("Compagnon redémarré → l'iPhone se reconnecte tout seul")

            # Déconnexion depuis le PC
            await pc.reload()
            await pc.get_by_role("button", name="🔗 Connexion").click()
            await pc.locator(".list-item", has_text="iPhone").get_by_role("button", name="Déconnecter").click()
            await pc.locator(".modal").get_by_role("button", name="Retirer").click()
            await ph.get_by_text("Connexion au PC").wait_for(timeout=8000)
            await ph.screenshot(path=f"{SHOTS}/12-iphone-retire.png")
            step("Appareil déconnecté depuis le PC → l'iPhone revient à l'écran du code")
            srv = srv2

            # Écran allumé (Wake Lock) : http (non sécurisé) puis https
            await ph.locator(".code-input input").fill(srv.pairing.code)
            await ph.locator(".deck .key").first.wait_for()
            await ph.get_by_role("button", name="Garder l’écran allumé").click()
            await ph.locator(".modal").get_by_role("button", name="Garder l’écran allumé").click()
            await ph.get_by_text("Indisponible sur cette adresse").wait_for()
            await ph.screenshot(path=f"{SHOTS}/13-iphone-ecran-allume-http.png")
            step("Écran allumé sur http : indisponible, explication + lien https affichés (comme sur Safari)")
            _ = srv  # https testé sur le premier serveur (certificat déjà généré)
        finally:
            await browser.close()
    await srv.stop()
    assert not errors, errors


async def test_wake_lock_https_and_web_mode(tmp_path, unused_tcp_port):
    ips = lan_ips()
    ip, port = ips[0], unused_tcp_port
    srv = NexusServer(tmp_path / "data", port=port, https=True, backend=DryRunBackend(),
                      scanner=FakeScanner(str(tmp_path / "lnk")), web_root=WEB, watch_interval=3600)
    await srv.start()
    assert srv.https_port == port + 1
    errors = []
    async with pw.async_playwright() as p:
        browser = await p.chromium.launch(executable_path=CHROME, args=["--no-sandbox", "--no-proxy-server"])
        try:
            ctx = await browser.new_context(**IPHONE, ignore_https_errors=True)
            ph = await ctx.new_page()
            ph.on("pageerror", lambda e: errors.append(str(e)))
            await ph.goto(f"https://{ip}:{srv.https_port}/#phone")
            await ph.locator(".code-input input").fill(srv.pairing.code)
            await ph.locator(".deck .key").first.wait_for()
            assert await ph.evaluate("isSecureContext && 'wakeLock' in navigator")
            await ph.get_by_role("button", name="Garder l’écran allumé").click()
            await ph.locator(".modal").get_by_role("button", name="Garder l’écran allumé").click()
            await ph.wait_for_function("() => ['on','error'].includes(Wake.state)")
            state = await ph.evaluate("Wake.state")
            await ph.screenshot(path=f"{SHOTS}/14-iphone-ecran-allume-https.png")
            print(f"  ✔ HTTPS + WSS fonctionnent ; Wake Lock dans Chrome headless : état « {state} »")
            assert state in ("on", "error")

            # Mode Web sans compagnon (fichier local) : édition + persistance
            web = await (await browser.new_context(viewport={"width": 1200, "height": 900})).new_page()
            web.on("pageerror", lambda e: errors.append(str(e)))
            await web.goto("file://" + os.path.join(WEB, "index.html"))
            await web.get_by_role("button", name="Je suis sur mon PC").click()
            await web.get_by_role("link", name="⬇ Télécharger pour Windows").wait_for()
            await web.get_by_role("button", name="Continuer sur le Web").click()
            await web.get_by_text("Limites du mode Web").wait_for()
            await web.locator(".pc-deck .key", has_text="YouTube").click(force=True)
            await web.locator(".modal input[placeholder='Nom du bouton']").fill("YouTube Web")
            await web.locator(".modal").get_by_role("button", name="✓ Enregistrer").click()
            await web.locator(".pc-deck .key", has_text="YouTube Web").wait_for()
            await web.screenshot(path=f"{SHOTS}/15-mode-web.png", full_page=True)
            await web.reload()
            await web.locator(".pc-deck .key", has_text="YouTube Web").wait_for()
            async with web.expect_download() as dl:
                await web.get_by_role("button", name="⬇ Exporter").click()
            d = await dl.value
            path = await d.path()
            import json
            exported = json.load(open(path, encoding="utf-8"))
            assert exported["format"] == "nexus-deck-config"
            # import dans le compagnon : la config Web est acceptée par le validateur du PC
            from nexus.config_store import sanitize_config
            sanitize_config(exported["config"])
            print("  ✔ Mode Web : édition persistante, export, et fichier importable dans le compagnon")
            # bouton en mode Web : refus honnête
            await web.get_by_role("button", name="Modifier").click()  # quitter l'édition
            await web.locator(".pc-deck .key", has_text="Volume +").click()
            await web.get_by_text("Mode Web : aucun PC").wait_for()
        finally:
            await browser.close()
    await srv.stop()
    assert not errors, errors
