# Guide de connexion iPhone ↔ PC

## Avant de commencer

- NEXUS DECK est lancé sur le PC (icône dans la zone de notification).
- L'iPhone et le PC sont sur **le même réseau Wi-Fi** (ou le PC est branché en câble sur la même box).
- Le réseau du PC est réglé sur **Privé** (voir le guide d'installation, étape 3).

## 1. Sur le PC

Ouvre le panneau (clic droit sur l'icône › **Ouvrir le panneau NEXUS DECK**) › onglet **Connexion**.
Tu vois :
- le **code à 6 chiffres** (valable 10 minutes, utilisable une seule fois) ;
- l'**adresse** à ouvrir sur l'iPhone, par exemple `http://192.168.1.20:8765`, avec un **QR code**.

## 2. Sur l'iPhone

1. Ouvre l'**appareil photo** et vise le QR code, puis touche le lien jaune.
   (Ou ouvre **Safari** et tape l'adresse affichée.)
2. Touche **« Je suis sur mon téléphone »**.
3. Saisis le **code à 6 chiffres**. La connexion se fait automatiquement.
4. Le tableau de boutons s'affiche. Sur le PC, l'état passe à **« 1 téléphone connecté »** et un nouveau code est généré.

La prochaine fois, ouvre simplement la même adresse (ou l'icône de l'écran d'accueil) : l'iPhone **se reconnecte tout seul**, sans code.

## 3. Plein écran (recommandé)

Dans Safari : bouton **Partager** › **Sur l'écran d'accueil**. NEXUS DECK s'ouvre alors comme une application, sans barre d'adresse.

## 4. Garder l'écran allumé

Touche l'icône 🌙 en haut du tableau de bord, puis **« Garder l'écran allumé »**.

- Safari n'autorise cette fonction que sur une adresse **sécurisée (https)**. Si NEXUS DECK indique « Indisponible sur cette adresse », ouvre l'adresse **https** affichée sur le PC (ex. `https://192.168.1.20:8766`).
  Safari affiche « Cette connexion n'est pas privée » : touche **Afficher les détails** › **visiter ce site web**. Le certificat a été créé par ton PC pour ton réseau local. Saisis ensuite un nouveau code (c'est une adresse différente pour Safari).
- iOS peut quand même libérer ou refuser cette fonction (mode **Économie d'énergie**, batterie faible, passage par l'écran d'accueil, ou selon la version d'iOS depuis l'icône de l'écran d'accueil). Quand l'écran redevient visible, NEXUS DECK redemande automatiquement le maintien, et au besoin dès que tu touches l'écran.
- **Solution 100 % fiable** : **Réglages › Luminosité et affichage › Verrouillage automatique › Jamais** (remets-le ensuite).

## 5. Ajouter ou modifier un bouton (iPhone **ou** PC)

1. Touche **✏️ Modifier** en haut (sur le PC : onglet **Mes boutons**, puis ✏️ Modifier).
2. Touche une case **+** (ou un bouton existant).
3. Réponds à **« Que doit faire ce bouton ? »** en touchant une grande tuile :
   ouvrir une application, un site web, un jeu, régler le son, musique et vidéos, écrire un texte,
   ouvrir un dossier, Windows (verrouiller, éteindre…), fermer une application, OBS, raccourci clavier,
   plusieurs actions d'un coup, groupe de boutons, changer de page.
4. Choisis (par exemple l'application dans la liste). **Le nom et le vrai logo se mettent tout seuls.**
5. Touche **✓ Enregistrer**. C'est tout. (« ▶ Essayer » permet de tester avant.)

Le téléphone et le PC sont synchronisés : un bouton créé sur l'un apparaît tout de suite sur l'autre.

- Pour **Éteindre, Redémarrer, Veille, Se déconnecter** : il faut appuyer **deux fois** (sécurité).
- **Une application manque ?** Sur le PC : **Mes applications › ＋ Ajouter une application**, puis choisis-la dans la fenêtre Windows. Tu peux aussi ouvrir l'application une fois : NEXUS DECK la retient.
- **Un dossier précis ?** Sur le PC : **Paramètres › Dossiers et fichiers › Ajouter un dossier…**
- **OBS** : une seule fois sur le PC, **Paramètres › OBS Studio** (les 3 étapes sont écrites à l'écran).

## 6. Déconnecter

- **Depuis l'iPhone** : menu ☰ › **Déconnecter cet iPhone du PC**.
- **Depuis le PC** : onglet **Connexion** › **Appareils autorisés** › **Déconnecter** (ou **Tout déconnecter**).
Un appareil déconnecté doit saisir un nouveau code pour revenir.

## Si ça ne marche pas

| Ce que tu vois | Que faire |
|---|---|
| Safari ne charge pas l'adresse | Même Wi-Fi ? Réseau du PC en **Privé** ? NEXUS DECK lancé ? Essaie une autre adresse si le PC en affiche plusieurs |
| « Code incorrect » | Vérifie le code sur le PC. Après 5 erreurs, attends le délai affiché (protection contre les essais au hasard) |
| « Ce code a expiré » | Sur le PC : **Générer un nouveau code** |
| Pastille rouge « PC déconnecté » | Le PC est en veille, éteint ou NEXUS DECK est arrêté. La reconnexion est automatique dès qu'il revient |
| L'adresse du PC a changé | La box a donné une nouvelle IP au PC : ouvre la nouvelle adresse affichée dans le panneau. Astuce : réserve une IP fixe au PC dans les réglages de ta box |
