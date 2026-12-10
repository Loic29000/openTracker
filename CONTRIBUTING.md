# Contribuer à openTracker

Merci de vouloir améliorer openTracker ! Toute aide est bienvenue : signaler un bug,
proposer une idée, corriger une stat, améliorer la doc ou le code.

## Signaler un bug

1. Vérifie qu'il n'existe pas déjà un [ticket](https://github.com/loic29000/openTracker/issues).
2. Crée le rapport de diagnostic : clic droit sur l'icône → « Créer un rapport
   de diagnostic » (ou `openTracker.exe diagnostic`). Il est anonymisé (pseudos
   remplacés par `Hero`, `Joueur1`…), mais **relis-le avant de le joindre**.
3. Ouvre un ticket « Bug » et décris ce que tu attendais et ce qui s'est passé.

**Ne publie jamais d'historiques bruts** : ils contiennent ton pseudo et celui de
tes adversaires. Si une main pose problème, remplace les pseudos (`Hero`,
`Joueur1`…) avant de la coller.

## Proposer du code

```bat
git clone https://github.com/loic29000/openTracker.git
cd openTracker
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest
```

- Une modification = une pull request ciblée, avec des tests (`tests/`).
- Les tests doivent passer sous Windows et Linux (`QT_QPA_PLATFORM=offscreen`
  pour Qt sans écran) ; ils tournent automatiquement sur chaque pull request.
- Une nouvelle main d'exemple va dans `tests/fixtures/`, **anonymisée**.
- Code, commentaires et interface en français.
- Une nouvelle option de configuration a toujours une valeur par défaut dans
  `opentracker/config.py`, pour que les anciennes configurations restent valables.

## Ce que openTracker ne fera pas

openTracker reste un outil d'**analyse** : il lit les historiques déjà écrits par le
client Winamax. Les contributions qui donnent une aide à la décision pendant
une main (conseils d'action, solveur en direct, outils d'étude utilisables
table ouverte), lisent l'écran ou interagissent avec le logiciel Winamax ne
seront pas acceptées : elles enfreindraient les règles de Winamax et mettraient
les comptes des utilisateurs en danger.

## Publier une version (mainteneur)

Mettre à jour `__version__` dans `opentracker/__init__.py`, puis :

```bash
git tag v1.0.0
git push origin v1.0.0
```

Le workflow « Version Windows » lance les tests, construit `openTracker.exe` et publie
`openTracker-v1.0.0-windows.zip` dans les Releases.

## Licence

En contribuant, tu acceptes que ta contribution soit distribuée sous la licence
[GNU GPL v3](LICENSE) du projet.
