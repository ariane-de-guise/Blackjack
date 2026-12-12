# ESC Blackjack — README d'exécution

Ce README donne les commandes exactes pour tester, entraîner, mesurer et recalculer, ainsi que l'endroit
où trouver chaque résultat. Les questions, décisions et résultats commentés sont dans
[Journal.md](Journal.md).

## 1. Préparer le terminal

- CPython 3.13 Windows x64, lancé avec `py -3.13` (version utilisée : 3.13.15). Bibliothèque standard
  seulement, sauf pour le graphique (matplotlib).
- Ouvrir PowerShell **à la racine du projet** (le dossier qui contient `agent.py` et `jeu-fourni`).
- Rendre le moteur fourni accessible, dans chaque nouveau terminal :

```powershell
$env:PYTHONPATH = (Resolve-Path .\jeu-fourni\src).Path
```

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

Le moteur fourni (`jeu-fourni/`) n'est pas modifié. Le code développé est dans `agent.py` (joueur,
apprentissage, expériences et protocole), `affichage.py` (affichage du terminal), `mesurer.py` (mesures
longues), `graphique.py` (courbes) et, hors ESC, `concours.py` et `mises.py`.

## 2. Tester

```powershell
py -3.13 -m unittest discover -s tests
```

Sortie attendue : `Ran 83 tests` puis `OK`. Les tests du protocole officiel sont dans
[tests/test_protocole.py](tests/test_protocole.py).

## 3. Protocole officiel `esc-a26-protocole-v2` (comparaison finale)

Paramètres dans [configs/protocole.json](configs/protocole.json) :
- 5 répétitions neuves par configuration;
- chaque répétition : 80 séances d'entraînement d'au plus 100 mains, puis un lot de mesure de
  24 séances d'au plus 300 mains (modèle figé, epsilon = 0);
- bornes de temps 120 s, inactivité 30 s, rétention 60 s;
- graines avec B = 2026 :
  - entraînement moteur B + 100 000 r + i;
  - entraînement politique : même formule + 10 000 000;
  - mesure moteur : même formule + 20 000 000;
  - mesure politique : même formule + 30 000 000.

Lancer une configuration apprenante (environ 70 s chacune) :

```powershell
py -3.13 .\agent.py --protocole configs\protocole.json --config configs\A1.json
```

```powershell
py -3.13 .\agent.py --protocole configs\protocole.json --config configs\A2.json
```

```powershell
py -3.13 .\agent.py --protocole configs\protocole.json --config configs\B1.json
```

```powershell
py -3.13 .\agent.py --protocole configs\protocole.json --config configs\B2.json
```

Mesurer les deux références (aléatoire et fixe-17, 5 blocs de 24 séances sur les mêmes graines de
mesure), puis calculer les contrastes :

```powershell
py -3.13 .\agent.py --protocole configs\protocole.json --references
```

```powershell
py -3.13 .\agent.py --protocole configs\protocole.json --comparer
```

`--comparer` relit seulement les `resume.json` déjà écrits. Il recalcule le tableau des joueurs et les
contrastes B1 − A1, A2 − A1 et B2 − B1 (par répétition, moyenne, écart-type n − 1) sans rejouer de main.
L'option `--resultats-protocole DOSSIER` écrit ailleurs que dans `protocole/`. Un nouveau passage
n'efface rien : l'ancien dossier du même joueur est déplacé dans `protocole/historique/`.

**Sorties** dans [protocole/](protocole/) :

| Fichier | Contenu |
|---|---|
| `<joueur>/seances.jsonl` | une ligne par séance : phase, répétition, graines, fin, comptes, réserve, chaque main réglée |
| `<joueur>/resume.json` | mesures par lot, agrégat, empreintes SHA-256 (code, configuration, protocole, modèle avant/après lot) |
| `<joueur>/modele-r0.json` à `modele-r4.json` | modèle figé (N et S de chaque couple) mesuré dans chaque répétition |
| `<joueur>/sortie.txt` (B2), `sortie.txt` (A1, A2, B1, références) | sortie du terminal |
| `comparaison.json`, `comparaison.csv`, `comparaison-sortie.txt` | tableau des joueurs et contrastes |

Les joueurs sont A1, A2, B1, B2, ref-aleatoire et ref-fixe17.

## 4. Mode habituel (courbe d'apprentissage, J1 et J2)

Un entraînement de 10 000 mains, avec une mesure de 500 mains (epsilon = 0, sans apprentissage) à
chaque point :

```powershell
py -3.13 .\agent.py --config configs\B1.json
```

Remplacer `B1` par `A1`, `A2` ou `B2`. Options utiles : `--details` (mises à jour N,S de chaque main),
`--verbose` (chaque main), `--csv FICHIER` et `--preuves DOSSIER` pour écrire ailleurs. Les essais
courts du jalon J2 utilisent `configs\B1-court.json` et `configs\B2-court.json` avec `--details`.

Sorties :
- lignes ajoutées à [mes-resultats.csv](mes-resultats.csv) (les lignes de la même configuration sont
  remplacées);
- `preuves/<configuration>-sortie.txt`, `-trace.json` et `-table.json`.

Graphique : écrit [mes-resultats.png](mes-resultats.png) à côté du CSV. Il demande matplotlib, absent de
l'installation `py -3.13` de base. Sur notre poste, nous l'avons lancé avec le Python de l'environnement
virtuel du dossier « Cours 10 - Demonstrations », qui a matplotlib :

```powershell
& "..\Cours 10 - Demonstrations\.venv\Scripts\python.exe" .\graphique.py --sans-affichage
```

Sans cet environnement, installer d'abord matplotlib (`py -3.13 -m pip install matplotlib`), puis lancer
`py -3.13 .\graphique.py --sans-affichage`. Sans `--sans-affichage`, la fenêtre de la figure reste
ouverte jusqu'à sa fermeture.

## 5. Remise finale (cours 15) : A1, A2, B1 et B2 sur 100 000 mains

`finale.py` entraîne chaque configuration à partir d'une table vide sur 100 000 mains réglées et la
mesure à 0 puis toutes les 2 000 mains (500 mains sur une copie figée, epsilon = 0). Graines : moteur
`count(30_261_116)` à l'entraînement et `count(40_261_116)` en mesure (recréé à chaque palier);
politique `count(50_261_116)` et `count(60_261_116)`. Environ 160 s par configuration.

```powershell
py -3.13 .\finale.py A1 A2 B1 B2
```

CSV commun et les deux graphiques (demande matplotlib, voir la section 4) :

```powershell
& "..\Cours 10 - Demonstrations\.venv\Scripts\python.exe" .\finale.py --graphiques
```

Sorties dans [finale/](finale/) : `<configuration>/modele-100000.json` (modèle sauvegardé),
`<configuration>/resume.json` (comptes, gains nets et graines de chaque palier), `resultats.csv`,
`taux-victoire.png` et `gain-net.png`. Une nouvelle exécution remplace les fichiers de la configuration.

## 6. Configuration → code → modèle → résultats

| Configuration | Changement | Fichier | Modèles (protocole) | Résultats |
|---|---|---|---|---|
| A1 | Monte-Carlo, état (total, croupier), epsilon 0,25 | [configs/A1.json](configs/A1.json) | `protocole/A1/modele-r*.json` | `protocole/A1/resume.json`, `preuves/A1-*` |
| A2 | A1 avec epsilon 0,10 (abandonné) | [configs/A2.json](configs/A2.json) | `protocole/A2/modele-r*.json` | `protocole/A2/resume.json`, `preuves/A2-*` |
| B1 | A1 avec attribution Q-learning (retenu) | [configs/B1.json](configs/B1.json) | `protocole/B1/modele-r*.json` | `protocole/B1/resume.json`, `preuves/B1-*` |
| B2 | B1 avec l'as utilisable dans l'état | [configs/B2.json](configs/B2.json) | `protocole/B2/modele-r*.json` | `protocole/B2/resume.json`, `preuves/B2-*` |
| Références | aléatoire, fixe-17 | `agent.py` (`POLITIQUES_PROTOCOLE`) | aucun | `protocole/ref-aleatoire/`, `protocole/ref-fixe17/` |

Code utilisé pour tous les résultats du protocole : `agent.py` SHA-256 `d89c445c147d…`, inscrit au
complet dans chaque `resume.json`.
