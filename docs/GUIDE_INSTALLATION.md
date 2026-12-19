# Guide d'installation — NEXUS DECK sur Windows

Compatible Windows 10 et Windows 11, PC avec 4 Go de RAM (le compagnon utilise environ 40 à 70 Mo).
Aucun abonnement, aucun service payant, aucun compte.

---

## Étape 1 — Obtenir l'installateur `NexusDeck-Setup.exe`

Le code est fourni ; l'installateur se fabrique une seule fois. Deux façons :

### Option A — Sur ton PC (10 minutes)

1. Installe **Python 3.12** depuis https://www.python.org/downloads/
   ⚠️ Pendant l'installation, coche **« Add python.exe to PATH »**.
2. Installe **Inno Setup 6** depuis https://jrsoftware.org/isdl.php (installation par défaut).
3. Ouvre le dossier `nexus-deck\companion` et double-clique sur **`build_windows.bat`**.
4. À la fin, l'installateur est ici : `nexus-deck\installer\Output\NexusDeck-Setup.exe`.

### Option B — Sans rien installer, avec GitHub (gratuit)

1. Mets le dossier `nexus-deck` dans un dépôt GitHub.
2. Onglet **Actions** › **Build Windows** › **Run workflow**.
3. Quand c'est vert, télécharge l'artefact **NexusDeck-Windows** : il contient `NexusDeck-Setup.exe`.

---

## Étape 2 — Installer

1. Double-clique sur `NexusDeck-Setup.exe`.
2. Si Windows affiche **« Windows a protégé votre ordinateur »** : clique sur **Informations complémentaires** › **Exécuter quand même**.
   (Ce message apparaît pour tout programme qui n'est pas signé par un certificat payant.)
3. Accepte la demande d'administrateur : elle sert uniquement à autoriser NEXUS DECK dans le pare-feu, **sur les réseaux privés seulement**.
4. Options proposées :
   - **Démarrer NEXUS DECK automatiquement avec Windows** — décochée par défaut, coche-la si tu le souhaites.
   - **Créer une icône sur le Bureau**.
5. Termine en laissant cochée **« Lancer NEXUS DECK maintenant »**.

Le panneau s'ouvre dans ton navigateur (`http://localhost:8765`) et une icône **NEXUS DECK** apparaît dans la zone de notification (en bas à droite, flèche `^` si elle est cachée).

## Étape 3 — Vérifier que ton Wi-Fi est « Privé »

Sinon l'iPhone ne pourra pas joindre le PC.

**Paramètres › Réseau et Internet › Wi-Fi › (ton réseau) › Type de profil réseau › Privé**
(sur câble Ethernet : **Paramètres › Réseau et Internet › Ethernet**).

## Étape 4 — Connecter l'iPhone

Voir **GUIDE_CONNEXION_IPHONE.md**.

---

## Utilisation au quotidien

- Avec le démarrage automatique activé, tu n'as **plus jamais besoin d'ouvrir le .exe** : NEXUS DECK démarre en arrière-plan à l'ouverture de session, sans fenêtre.
- **Clic droit sur l'icône de notification** :
  - Ouvrir le panneau NEXUS DECK
  - Code d'appairage actuel
  - Générer un nouveau code
  - Actualiser les applications
  - Arrêter / Démarrer le service
  - Démarrer avec Windows (cocher / décocher)
  - Quitter
- Le démarrage automatique se règle aussi dans le panneau : onglet **Paramètres**.

## Utiliser sans installer (mode portable)

- Après l'étape 1 (option A), lance directement `companion\dist\NexusDeck\NexusDeck.exe`.
- Ou, avec Python installé : double-clique sur `companion\run_without_install.bat`.

## Où sont mes réglages ?

`%APPDATA%\NexusDeck` (colle ce chemin dans l'Explorateur) :
- `config.json` — profils, pages, dossiers et boutons
- `devices.json` — appareils autorisés (jetons stockés sous forme d'empreinte, jamais en clair)
- `library.json` — applications détectées
- `nexus.log` — journal en cas de problème

La désinstallation conserve ce dossier pour que tu ne perdes rien si tu réinstalles.
Pense aussi à **Exporter** ta configuration (panneau › Paramètres) pour en garder une copie.

## Désinstaller

**Paramètres › Applications › Applications installées › NEXUS DECK › Désinstaller.**
La règle de pare-feu et le démarrage automatique sont retirés.

## Dépannage

| Problème | Solution |
|---|---|
| Le panneau ne s'ouvre pas | Clic droit sur l'icône › « Ouvrir le panneau », ou va sur `http://localhost:8765` |
| « Le port 8765 est déjà utilisé » | Un autre programme utilise ce port. Lance en console : `NexusDeck.exe --port 8775` (et utilise ce port sur l'iPhone) |
| Une application manque dans « Mes applications » | Clique sur **Actualiser les applications**. Seules les applications ayant un raccourci, une entrée d'installation ou un exécutable principal sont listées |
| « Application indisponible » | Elle a été désinstallée ou déplacée : actualise la bibliothèque puis choisis-la à nouveau dans le bouton |
| Un raccourci clavier ne marche pas dans un jeu | Certains jeux (anti-triche, mode administrateur) ignorent les touches simulées. Lancer NEXUS DECK en administrateur peut aider pour les jeux lancés en administrateur |
