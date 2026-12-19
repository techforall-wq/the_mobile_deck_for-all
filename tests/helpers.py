"""Outils de test : faux scanner d'applications (fichiers .lnk factices réels sur disque)."""
import base64
import io
import os

from PIL import Image


def png_b64(color):
    buf = io.BytesIO()
    Image.new("RGBA", (32, 32), color).save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


class FakeScanner:
    """Simule ce que WindowsScanner renvoie, avec de vrais fichiers pour tester la disponibilité."""
    def __init__(self, folder):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        self.items = []
        for name, cat_color in [("Google Chrome", (66, 133, 244, 255)), ("Discord", (88, 101, 242, 255)),
                                ("Steam", (23, 26, 33, 255)), ("VLC media player", (255, 136, 0, 255)),
                                ("Microsoft Edge", (0, 120, 215, 255))]:
            lnk = os.path.join(folder, name + ".lnk")
            open(lnk, "w").close()
            self.items.append({"name": name, "kind": "lnk", "launch": lnk,
                               "target": f"C:\\Program Files\\{name}\\{name.split()[0].lower()}.exe",
                               "icon": png_b64(cat_color), "source": "Menu Démarrer"})
        self.items.append({"name": "Spotify", "kind": "store", "launch": "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify",
                           "target": "", "icon": None, "source": "Microsoft Store"})
        # Doit être EXCLU de la bibliothèque (jamais de terminal accessible depuis le téléphone)
        self.items.append({"name": "Invite de commandes", "kind": "lnk", "launch": self.items[0]["launch"] + ".cmd.lnk",
                           "target": "C:\\Windows\\System32\\cmd.exe", "icon": None, "source": "Menu Démarrer"})
        open(self.items[-1]["launch"], "w").close()
        self.sig = 1

    def scan(self):
        return list(self.items)

    def watch_signature(self):
        return (self.sig,)
