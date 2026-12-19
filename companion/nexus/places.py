"""Dossiers et fichiers favoris, choisis sur le PC (bouton « Parcourir » du panneau PC).

Le téléphone ne voit qu'un identifiant et un nom ; il ne peut ni parcourir le disque
ni envoyer de chemin. Les programmes et scripts ne sont pas acceptés ici (sécurité).
"""
import os
import secrets

from .actions import DANGEROUS_EXT
from .storage import load_json, save_json

MAX_PLACES = 200


class Places:
    def __init__(self, path):
        self.path = path
        self.items = {p["id"]: p for p in load_json(path, {}).get("places", []) if isinstance(p, dict) and p.get("id")}

    def add(self, path, name=""):
        path = os.path.normpath(str(path or "").strip().strip('"'))
        if not os.path.exists(path):
            raise ValueError("Ce dossier ou fichier n'existe pas.")
        is_dir = os.path.isdir(path)
        if not is_dir and path.lower().endswith(DANGEROUS_EXT):
            raise ValueError("Programmes et scripts refusés ici : pour un logiciel, utilise « Ajouter une application ».")
        for p in self.items.values():
            if p["path"].lower() == path.lower():
                return p
        if len(self.items) >= MAX_PLACES:
            raise ValueError("Trop de dossiers et fichiers enregistrés.")
        pid = secrets.token_hex(5)
        item = {"id": pid, "name": (name or os.path.basename(path.rstrip("\\/")) or path)[:120], "path": path,
                "kind": "folder" if is_dir else "file"}
        self.items[pid] = item
        self.save()
        return item

    def remove(self, pid):
        if self.items.pop(str(pid), None):
            self.save()
            return True
        return False

    def get(self, pid):
        return self.items.get(pid)

    def public_list(self):
        return [{**p, "available": os.path.exists(p["path"])} for p in sorted(self.items.values(), key=lambda p: p["name"].lower())]

    def save(self):
        save_json(self.path, {"places": list(self.items.values())})
