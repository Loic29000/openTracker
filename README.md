# openTracker — HUD de poker gratuit pour Winamax

[![Tests](https://github.com/loic29000/openTracker/actions/workflows/tests.yml/badge.svg)](https://github.com/loic29000/openTracker/actions/workflows/tests.yml)
[![Licence : GPL v3](https://img.shields.io/badge/licence-GPL--3.0-blue.svg)](LICENSE)

openTracker affiche les statistiques de tes adversaires directement sur les tables
Winamax, comme un tracker payant façon PokerTracker 4 ou Hand2Note, et t'aide à
analyser ton jeu après coup. Il est **gratuit, open source, sans compte et sans
abonnement** : chacun l'installe chez soi et garde ses données sur son PC.

openTracker lit uniquement les **historiques de mains** que le client Winamax écrit sur
ton disque : aucune lecture d'écran, aucune interaction avec le logiciel Winamax,
aucun conseil pendant une main.

![aperçu](docs/hud_preview.png)

## Fonctionnalités

- **HUD sur les tables** : un panneau par adversaire (VPIP, PFR, 3-bet, AF, vol,
  c-bet, WTSD, BB/100…), coloré selon le profil, déplaçable, avec un popup détaillé
  (stats par position et par street, dernières mains montrées), des notes, des
  étiquettes et un badge de profil automatique (fish, nit, TAG, LAG, maniaque).
- **Plus de 30 stats** façon PokerTracker, filtrables par format de table et par
  limite, et des **stats personnalisées** par formules.
- **Analyse après coup** : tableau de bord (courbes de gains, all-in EV, résultats
  par position, limite, session), revue de mains avec rejoueur, ranges 13×13,
  détection de fuites et suivi d'objectifs, adversaires réguliers.
- **Étude hors partie** : ranges de référence et calculateur d'équité, **bloqués
  automatiquement tant qu'une table Winamax est ouverte**.
- **Fiable** : chaque main est vérifiée (gains et pot recalculés) et les anomalies
  sont signalées ; base sauvegardée automatiquement chaque jour.

## Installation (Windows)

1. Télécharger `openTracker-vX.Y.Z-windows.zip` dans la page
   [**Releases**](https://github.com/loic29000/openTracker/releases/latest).
2. Le décompresser où tu veux (par ex. `Documents\openTracker`) et lancer
   `openTracker\openTracker.exe`. Python n'est pas nécessaire.
3. Au premier lancement, Windows SmartScreen peut afficher « Windows a protégé
   votre ordinateur » (le programme n'est pas signé) : *Informations
   complémentaires* → *Exécuter quand même*. Le code source est entièrement
   lisible ici et la version est construite automatiquement par GitHub
   ([workflow](.github/workflows/release.yml)).
4. Dans les options du client Winamax, vérifier que l'enregistrement de
   l'historique des mains est activé. openTracker trouve tout seul le dossier et
   importe tes mains passées.
5. Ouvre une table : le HUD apparaît après la première main. Tout se pilote par
   l'icône openTracker (un jeton vert) près de l'horloge (clic droit). Le menu
   « Installation » crée les raccourcis et peut lancer openTracker au démarrage de Windows.

Pour mettre à jour : télécharger la nouvelle version et remplacer le dossier.
Tes données (base, réglages, notes) sont ailleurs et sont conservées.

**Tu utilisais Fleur (l'ancien nom du projet) ?** Quitte Fleur (icône → Quitter),
puis lance openTracker : ta base, tes réglages, tes notes, tes sauvegardes et tes
raccourcis (y compris le lancement au démarrage de Windows) sont repris
automatiquement. Tu peux ensuite supprimer l'ancien dossier du programme Fleur.

## Confidentialité : tout reste chez toi

- Aucune connexion à internet, aucun compte, aucune télémétrie.
- Base de mains, réglages et journaux : `%APPDATA%\openTracker\` ; sauvegardes :
  `Documents\openTracker\sauvegardes\`. Supprimer ces dossiers efface tout.
- L'application d'analyse s'affiche via un mini serveur accessible uniquement
  depuis ton PC (`127.0.0.1`, protégé par un jeton aléatoire).

## Règles Winamax et jeu responsable

- Un HUD alimenté par ses propres historiques est en principe autorisé chez
  Winamax ; les outils d'aide à la décision en temps réel (solveurs, conseils) ne
  le sont pas. openTracker ne donne **aucun conseil pendant une main** et verrouille ses
  outils d'étude tant qu'une table est ouverte. Vérifie quand même les conditions
  générales en vigueur avant de jouer en argent réel : tu restes responsable de
  ton utilisation.
- openTracker est un projet indépendant, **sans lien avec Winamax**.
- Le jeu est réservé aux majeurs. Jouer comporte des risques : endettement,
  isolement, dépendance. Pour être aidé : Joueurs Info Service, 09 74 75 13 13
  (appel non surtaxé).

## Signaler un problème ou proposer une idée

Ouvre un [ticket](https://github.com/loic29000/openTracker/issues/new/choose). Pour un
bug, joins le rapport de diagnostic (icône → « Créer un rapport de diagnostic »,
ou `openTracker.exe diagnostic`) : il est anonymisé, mais jette un œil à son contenu
avant de le publier. Pour contribuer au code, lis [CONTRIBUTING.md](CONTRIBUTING.md).

## Guide d'utilisation

### En ligne de commande (installation depuis les sources)

```bat
python -m opentracker              :: importe l'historique existant puis lance le HUD
python -m opentracker import       :: importe seulement
python -m opentracker stats        :: joueurs les plus rencontrés
python -m opentracker stats Pseudo :: toutes les stats d'un joueur
python -m opentracker stats --list :: liste des stats disponibles
python -m opentracker config       :: emplacements de la config, de la base, des historiques
python -m opentracker windows      :: titres des fenêtres ouvertes (diagnostic)
python -m opentracker diagnostic   :: crée un rapport zip sur le bureau
```

Avec la version téléchargée, remplacer `python -m opentracker` par `openTracker.exe`
(ex. `openTracker.exe diagnostic`). Depuis les sources, on peut aussi double-cliquer
sur `lancer_hud.bat` (avec console) ou `lancer_hud_silencieux.bat` (sans console,
tout passe par l'icône).

### Icône dans la barre des tâches

L'icône openTracker (un jeton de poker vert) apparaît près de l'horloge. Clic droit :

- état (tables suivies, mains de la session, problèmes de lecture) ;
- **Masquer / Afficher le HUD** (ou double-clic sur l'icône) ;
- **Recharger la configuration** après avoir modifié `config.json` ;
- **Réinitialiser la position des panneaux** ;
- ouvrir le dossier de configuration ou celui des historiques ;
- **Créer un rapport de diagnostic** ;
- quitter.

### Diagnostic

openTracker contrôle chaque main lue : lignes non reconnues, joueurs inconnus, et
surtout **cohérence des gains** (la somme des gains et pertes doit égaler le
rake, et le pot recalculé doit égaler le « Total pot » de Winamax). Tout écart
est consigné dans `%APPDATA%\openTracker\diagnostic\` avec la main concernée, ainsi
que les titres de fenêtres vus quand une table est introuvable. Une
notification prévient en cas de problème.

Le rapport (`opentracker_diagnostic_<date>.zip`, sur le bureau) contient le journal,
ces fichiers, la configuration et la liste des fenêtres ouvertes. Il est
**anonymisé** : les pseudos deviennent `Hero`, `Joueur1`, `Joueur2`… et le nom
d'utilisateur Windows est masqué, pour pouvoir le joindre à un ticket public.
`python -m opentracker diagnostic --brut` garde les pseudos (à n'envoyer qu'en privé).

Le dossier d'historiques est détecté automatiquement
(`%APPDATA%\winamax\documents\accounts\<pseudo>\history` pour le client actuel,
`Documents\Winamax Poker\accounts\<pseudo>\history` pour les anciens). Sinon :
`python -m opentracker --history "C:\chemin\vers\history"`.

Seules les mains de cash game (tables classiques et ESCAPE) sont importées.
Les mains de tournoi (jetons) sont ignorées sauf si `include_tournaments`
vaut `true` dans la configuration.

### Sur la table

- Un panneau par adversaire, qui suit la fenêtre de la table et se met à jour à chaque main.
- **Glisser** un panneau pour le déplacer : la position est mémorisée pour toutes
  les tables du même format (6-max, 9-max…).
- **Double-clic** : popup avec toutes les stats et les échantillons (ex. `3/12`).
- **Clic droit** : étiquette (fish, reg, nit, LAG, maniaque) ou « Étiquette perso et
  note… » pour choisir un texte, une couleur et écrire une note libre. Le panneau
  affiche une pastille de couleur et ✎ quand une note existe (survol = la note).
  Notes et étiquettes sont stockées en base (table `player_notes`) ; la liste des
  étiquettes se règle dans `player_tags`.
- Le popup liste aussi les dernières mains montrées à l'abattage (`shown_hands_count`, 8 par défaut) :
  cartes, board, ligne d'action résumée et résultat.
- Les couleurs s'activent à partir de 10 mains (`min_hands_for_colors`).

### Installation et entretien

Menu de l'icône → « Installation » : créer le raccourci « openTracker » (bureau et
menu Démarrer), et lancer le HUD au démarrage de Windows
(aussi : `openTracker.exe installer --demarrage oui`). La base est sauvegardée
automatiquement une fois par jour dans `Documents\openTracker\sauvegardes` (10 copies
gardées ; `auto_backup`, `backup_interval_hours`, `backup_keep`). Menu
« Apparence » : thème sombre ou clair, taille de police, opacité. L'onglet
« Réglages » de l'analyse choisit les stats du panneau et du popup et leurs
couleurs ; le HUD se met à jour seul quand la configuration change.

### Analyse après coup

**Fenêtre d'analyse** (menu de l'icône, raccourci « openTracker » ou `openTracker.exe analyse`) :
fenêtre Windows qui regroupe le tableau de bord du héros (toutes les stats, courbes,
fuites, résultats par position, limite et format) et toute l'analyse ci-dessous. Elle
importe les nouvelles mains et se met à jour toute seule ; depuis le HUD, l'entrée
« Analyse et tableau de bord du héros » du menu de l'icône l'ouvre directement.

**Application d'analyse** (menu de l'icône → « Analyse : revue de mains, ranges,
sessions… », ou `python -m opentracker analyse`) : un petit serveur local
(`127.0.0.1`, jeton aléatoire par session) ouvre dans le navigateur :

- **Revue de mains** : liste filtrable (position, gagnées/perdues, abattage, taille
  du pot, limite, main de départ, tri par gros pots ou grosses pertes) et rejoueur
  street par street (flèches ← →), export en texte (brut ou anonymisé) et en image.
- **Ranges** : grille 13×13 des mains de départ, colorée selon les BB/100, la
  fréquence jouée ou relancée, par position et par limite.
- **All-in EV** : courbe de gains réels et à la régulière (équité au moment du
  tapis quand toutes les cartes sont montrées avant la river).
- **Sessions** : durée, mains par heure, résultats par table, par heure de la
  journée et par jour.
- **Stats perso** : éditeur de stats par formules sur les compteurs
  (`+ - * /`, parenthèses), testables sur ses propres mains, enregistrées dans
  `custom_stats` et utilisables dans `hud_lines` et `popup_stats`.
- **Équité** : calculateur pour réviser des mains, **refusé tant qu'une table
  Winamax est ouverte**.
- **Outils** : sauvegarde de la base dans `Documents\openTracker\sauvegardes` (aussi
  dans le menu de l'icône et avec `python -m opentracker sauvegarde`).

Le popup du HUD montre aussi les stats par street (mise, fold et relance face à une
mise au flop, turn et river), le fold selon la taille de mise et la part d'overbets.

- `python -m opentracker dashboard` (ou menu de l'icône → « Tableau de bord du héros ») :
  page HTML locale avec la courbe de gains en € et en big blinds (avec et sans
  abattage), BB/100 par position, par limite et par format, résultats par session
  et liste des fuites possibles.
- `python -m opentracker fuites` : la même liste de fuites dans la console, comparée à des
  fourchettes indicatives de cash game 6-max et triée par importance.
- `python -m opentracker stats <pseudo> --seats 6 --bb 0.02` : stats filtrées.

Dans le HUD : badge de profil automatique (fish, nit, TAG, LAG, maniaque) à partir
de 50 mains (`profile_min_hands`), RFI / 3-bet / fold face au vol par position dans
le popup, et filtre des stats par format de table et par limite (menu de l'icône
→ « Filtre des stats », ou `stats_filter` dans la config).

openTracker n'analyse que les historiques déjà écrits : aucun conseil n'est donné pendant
une main.

### Panneau par défaut

```
Pseudo
VPIP / PFR / 3Bet / AF / (mains)
F3B  / ATS / FvS  / CB / FCB
WTSD / W$SD / WWSF / BB/100
```

## Stats disponibles

| Clé | Stat | Clé | Stat |
|---|---|---|---|
| `vpip` | VPIP | `cbet` | C-bet flop |
| `pfr` | PFR | `fcbet` | Fold au c-bet flop |
| `3bet` | 3-bet | `rcbet` | Relance du c-bet flop |
| `f3bet` | Fold au 3-bet | `cbet_t` / `fcbet_t` | C-bet / fold c-bet turn |
| `4bet` | 4-bet | `donk` | Donk bet flop |
| `rfi` | Raise first in | `xr` | Check-raise flop |
| `limp` | Limp | `af` / `afq` | Agression (facteur / fréquence) |
| `cc` | Cold call | `wtsd` | Went to showdown |
| `sqz` | Squeeze | `wsd` | W$SD |
| `steal` | Attempt to steal | `wwsf` | Won when saw flop |
| `fsteal` | Fold vs steal (blindes) | `bb100` | BB/100 |
| `3bsteal` | 3-bet vs steal | `hands` / `net` | Mains / gains |

## Configuration

`%APPDATA%\openTracker\config.json` (créé au premier lancement) :

- `hud_lines` : les stats de chaque ligne du panneau ;
- `popup_stats` : les stats du popup ;
- `colors` : seuils de couleur par stat ;
- `show_hero` : afficher son propre panneau ;
- `hero_at_bottom` : le héros est en bas de la table (réglage par défaut de Winamax) ;
- `font_size`, `opacity`, `min_hands_for_colors`, `history_dirs`.

Les positions des panneaux sont dans `%APPDATA%\openTracker\layouts.json`.

## Installation depuis les sources

```bat
git clone https://github.com/loic29000/openTracker.git
cd openTracker
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m opentracker
```

Construire l'exécutable : `pip install -r requirements-dev.txt` puis
`build_exe.bat` (résultat : `dist\openTracker\openTracker.exe`).

Tests : `pip install -r requirements-dev.txt` puis `python -m pytest`.

## Licence

openTracker est un logiciel libre distribué sous licence
[GNU GPL v3](LICENSE) : tu peux l'utiliser, l'étudier, le modifier et le
redistribuer gratuitement, à condition que toute version redistribuée reste
libre, sous la même licence et avec son code source.
