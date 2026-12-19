# NEXUS DECK

Transforme ton iPhone en Stream Deck pour ton PC Windows, en Wi-Fi local, sans abonnement ni serveur cloud.

- **iPhone (Safari)** : tableau de boutons plein écran, pages, dossiers, catégories, profils, éditeur de boutons, mode « écran allumé ».
- **PC Windows** : programme compagnon léger (icône dans la zone de notification) qui héberge le service local, vérifie le code d'appairage, détecte les applications installées et exécute les actions autorisées.
- **Les boutons se modifient sur l'iPhone ET sur le PC** (onglet « Mes boutons »), avec synchronisation en temps réel.

Guides : [Installation Windows](docs/GUIDE_INSTALLATION.md) · [Connexion iPhone ↔ PC](docs/GUIDE_CONNEXION_IPHONE.md)

---

## Contenu

```
nexus-deck/
├── web/                     Site (servi par le compagnon, fonctionne aussi seul en « mode Web »)
│   ├── index.html  styles.css  core.js  ui.js  manifest.webmanifest  assets/
├── companion/               Programme Windows (Python)
│   ├── nexus_companion.py   Point d'entrée (icône de notification ou console)
│   ├── nexus/
│   │   ├── server.py        Serveur HTTP/HTTPS + WebSocket, sécurité, synchronisation
│   │   ├── pairing.py       Code à 6 chiffres, jetons d'appareils, anti force brute
│   │   ├── actions.py       Liste blanche des actions + exécution Windows
│   │   ├── winkeys.py       Touches clavier, volume, médias (API user32)
│   │   ├── apps.py          Détection des applications installées
│   │   ├── scan_apps.ps1    Lecture des raccourcis, icônes, apps Microsoft Store
│   │   ├── config_store.py  Profils / pages / boutons, validation, révisions
│   │   ├── autostart.py     Démarrage avec Windows (option)
│   │   ├── tray.py          Icône de la zone de notification
│   │   ├── certs.py         Certificat HTTPS local (pour l'écran allumé sur Safari)
│   │   └── netinfo.py       Adresses IP, CPU, RAM
│   ├── requirements.txt  nexusdeck.spec  build_windows.bat  run_without_install.bat  nexus.ico
├── installer/installer.iss  Installateur Windows (Inno Setup)
├── .github/workflows/       Construction automatique de l'installateur sur GitHub (option)
├── tests/                   Tests automatisés + captures d'écran
└── docs/                    Guides
```

## Architecture

```
 iPhone (Safari)                          PC Windows
┌──────────────────┐   Wi-Fi local    ┌────────────────────────────────────┐
│ Tableau de       │  HTTP :8765      │ NexusDeck.exe (compagnon)          │
│ boutons + éditeur│◄────────────────►│  ├ sert le site web                │
│                  │  WebSocket /ws   │  ├ vérifie le code / les jetons    │
│ jeton d'appareil │  (HTTPS :8766    │  ├ config.json (source de vérité)  │
│ (localStorage)   │   en option)     │  ├ bibliothèque d'applications     │
└──────────────────┘                  │  └ exécute la liste blanche        │
                                      └───────────────▲────────────────────┘
 Panneau PC (navigateur du PC) ───── http://localhost:8765 (mode PC réservé au PC lui-même)
```

Protocole : messages JSON sur WebSocket (`hello`, `pair`, `run`, `config_set`, `apps_get`…). Le transport est isolé dans `Conn` (web) et `server.py`, ce qui permet d'ajouter plus tard un accès par Internet (relais ou tunnel chiffré) ou le Bluetooth sans toucher à l'interface ni aux actions.

## Sécurité

- **Appairage réel** : le code à 6 chiffres est généré et vérifié **par le PC** ; il expire après 10 min et ne sert qu'une fois. Le téléphone ne voit jamais le code par le réseau.
- **Anti force brute** : 5 erreurs depuis une même adresse → blocage 30 s, puis 60 s, 120 s… (15 min max) ; 30 erreurs en 10 min au total → appairage suspendu 5 min.
- **Jetons d'appareil** : 256 bits, stockés sur le PC uniquement sous forme d'empreinte SHA-256, révocables (« Déconnecter »).
- **Mode PC** (code, appareils, démarrage auto) accessible **uniquement depuis le PC** (127.0.0.1 / ::1).
- **Origine vérifiée** : un autre site web ouvert dans un navigateur ne peut pas se connecter au compagnon.
- **Liste blanche d'actions** : le téléphone n'envoie jamais de chemin ni de commande. Il envoie par exemple `{"type":"app","appId":"…"}` ; le PC ne lance que des applications de sa propre bibliothèque, n'ouvre que des URL `http(s)` (passées en argument, jamais via un shell), et n'accepte que des touches connues.
- **Dossiers et fichiers** : choisis uniquement sur le PC ; le téléphone ne voit qu'un nom. Programmes et scripts (.exe, .bat, .ps1…) refusés comme « fichier ».
- **OBS** : le mot de passe reste sur le PC, jamais envoyé au téléphone.
- **Pas de terminal** : invite de commandes, PowerShell, Windows Terminal, WSL, regedit, interpréteurs (python, wscript…) sont exclus de la bibliothèque, et Win+R / Win+X sont interdits.
- Pare-feu : règle ajoutée par l'installateur pour les **réseaux privés uniquement**.
- Note : comme tout clavier ou Stream Deck, un raccourci tape dans la fenêtre active du PC. La protection repose sur l'appairage : seul un appareil autorisé peut envoyer des actions.

## Fonctionnalités (version 1.1)

| Domaine | Détail |
|---|---|
| Éditeur ultra simple | « Que doit faire ce bouton ? » : 14 grandes tuiles. Le nom et le vrai logo se remplissent tout seuls. Bouton « Essayer » avant d'enregistrer. Apparence facultative (repliée) |
| Vrais logos | Icône HD (jusqu'à 256 px) de chaque application installée, lue dans Windows ; logo officiel des sites (récupéré sur le site lui-même) ; icônes Windows des dossiers ; jaquettes des jeux Steam ; pictogrammes nets pour les actions sans logo (son, verrouiller…). Autres choix : pictogramme, emoji, photo, texte |
| Applications | Ouvrir une application, lancer un jeu (Steam, Epic, Xbox…), fermer une application |
| Sites web | 12 sites populaires en un clic, ou n'importe quelle adresse ; navigateur au choix (Chrome, Edge, Firefox…) |
| Son et médias | Volume +/−, muet, **régler à X %** ; lecture/pause, suivant, précédent, stop |
| Écrire un texte | Tape un message tout fait (accents et emojis) là où est le curseur, avec « Entrée » en option |
| Dossiers et fichiers | Téléchargements, Documents, Bureau, Images, Vidéos, Musique, Ce PC, Corbeille… + tes propres dossiers/fichiers choisis sur le PC avec « Parcourir » |
| Windows | Verrouiller, veille, éteindre, redémarrer, se déconnecter (**deux appuis pour confirmer**), éteindre l'écran, afficher le bureau, voir les fenêtres, captures d'écran, explorateur, gestionnaire des tâches, 13 pages des Paramètres |
| OBS Studio | Live, enregistrement, pause, changer de scène (liste de tes scènes), couper un micro/son (liste de tes sources), replay, caméra virtuelle — via le serveur WebSocket intégré à OBS |
| Autres | Raccourcis clavier, plusieurs actions d'un coup (macro, 20 étapes), groupes de boutons, pages, profils |
| Détection des applications | Toutes les applis du menu Démarrer (dont Microsoft Store et Xbox), raccourcis du menu Démarrer, du Bureau et de la barre des tâches, programmes portables posés sur le Bureau, **jeux Steam** (toutes bibliothèques) et **Epic Games**, registre (applis installées et enregistrées), AppData\Programs, Program Files, **applis que tu ouvres** pendant que NEXUS DECK tourne, et **ajout manuel** (« Ajouter une application » › Parcourir). Liste des éléments ignorés avec la raison et « Ajouter quand même » |
| Connexion | Code 6 chiffres, QR code, reconnexion automatique, déconnexion depuis l'iPhone ou le PC, anti force brute |
| Synchronisation | Boutons modifiables sur le téléphone ET sur le PC, en direct |
| Windows (programme) | Icône près de l'horloge, arrière-plan, démarrage automatique (option), installateur avec règle de pare-feu |
| Écran allumé | API officielle Screen Wake Lock, explications https et réglage iOS |
| Mode Web | Préparation des boutons sans installation, export, envoi vers le compagnon |

## Tests

Lancer : `pip install -r companion/requirements.txt pytest pytest-asyncio playwright` puis `python -m pytest -q`.

**Ce qui a été réellement testé** (23 tests automatisés, tous réussis, dont un faux serveur OBS conforme au protocole obs-websocket 5 et un faux site web pour les logos) sur un serveur NEXUS DECK démarré pour de vrai, avec Google Chrome piloté par Playwright, un PC (`localhost`) et un « iPhone » simulé (écran 390×844, tactile, user-agent Safari iOS) qui se connecte **par l'adresse IP réseau**, comme un vrai téléphone. Les actions Windows y sont enregistrées au lieu d'être exécutées (environnement Linux).

| # | Test obligatoire | Statut |
|---|---|---|
| 1 | Démarrage du serveur | ✅ testé (HTTP, HTTPS, fichiers web, en-têtes de sécurité, redémarrage) |
| 2 | Génération du code | ✅ testé (6 chiffres, aléatoire, usage unique, expiration, nouveau code) |
| 3 | Connexion depuis le téléphone | ✅ testé dans Chrome en mode iPhone via l'IP réseau ; ⏳ **à confirmer sur ton iPhone dans Safari** |
| 4 | Envoi d'une commande | ✅ testé (Volume +, Chrome, raccourci, médias, URL, macro, refus des actions interdites) |
| 5 | Ouverture réelle de Chrome sur Windows | ⚙️ logique testée (le bon raccourci / exécutable est choisi) ; ⏳ **à confirmer sur ton PC** |
| 6 | Déconnexion | ✅ testé (depuis le PC et depuis le téléphone ; l'ancien jeton est refusé) |
| 7 | Reconnexion | ✅ testé (rechargement de la page, coupure puis redémarrage du compagnon) |
| 8 | Persistance des configurations | ✅ testé (édition iPhone → PC et PC → iPhone en direct, redémarrage, conflit, mode Web) |
| 9 | Écran allumé quand pris en charge | ✅ https : verrou obtenu dans Chrome ; http : indisponibilité expliquée ; ⏳ **à confirmer sur ton iPhone** |

**Pas encore testé (impossible ici, il faut Windows et un iPhone réels)** :
- l'analyse PowerShell (raccourcis, liste Get-StartApps, applis ouvertes) et l'extraction des logos HD Windows ;
- le vrai OBS, la fenêtre « Parcourir », le texte tapé, verrouiller/éteindre/veille ;
- la récupération des logos de vrais sites (YouTube, Netflix…) : testée avec un faux site local ;
- le lancement réel des logiciels, l'envoi réel des touches, volume et médias ;
- l'icône de notification, le démarrage automatique, la construction du `.exe` et de l'installateur ;
- Safari sur iPhone (Wake Lock, certificat local en https).

### Liste de vérification sur ton PC et ton iPhone (15 minutes)

1. Installer, lancer : l'icône apparaît, le panneau s'ouvre avec un code.
2. Onglet « Mes applications » : tes vraies applications apparaissent avec leurs logos (Chrome, Discord, jeux Steam…). S'il en manque une : « Ajouter une application ».
3. iPhone : scanner le QR code, saisir un mauvais code (refusé), puis le bon (connecté).
4. Toucher **Chrome** : Chrome s'ouvre sur le PC. Toucher **Volume +**, **Lecture / Pause**.
5. Sur l'iPhone, créer un bouton « Ouvrir une application » › Discord : l'icône réelle apparaît ; il lance Discord.
6. Sur le PC, onglet « Mes boutons » : le bouton est là ; le renommer : l'iPhone se met à jour.
7. Fermer Safari, le rouvrir : reconnexion sans code. Redémarrer le PC : (avec démarrage auto) l'iPhone se reconnecte.
8. PC › Connexion › « Déconnecter » : l'iPhone revient à l'écran du code.
9. Ouvrir l'adresse https sur l'iPhone, activer « Garder l'écran allumé », attendre plus que le délai de verrouillage.

Si un point échoue, envoie-moi le fichier `%APPDATA%\NexusDeck\nexus.log` et ce que tu as vu.

## Évolutions prévues

- **Accès par Internet** : ajouter un transport chiffré (relais WebSocket auto-hébergé ou tunnel) derrière la même interface `Conn` / `server.py`.
- **Bluetooth** : possible seulement via une application iOS native (Safari n'expose pas le Web Bluetooth).
- Signature du `.exe` (supprime l'avertissement SmartScreen, mais nécessite un certificat payant).
