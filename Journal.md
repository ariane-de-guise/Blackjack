# Journal du binôme — ESC Blackjack

## J1 — Rencontres 09–10 (entrée unique, à compléter)

### 2026-10-29 · Démarrage (sections 2 et 3)

**Environnement.** CPython 3.13.15 Windows x64
(`C:\Users\arian\AppData\Local\Programs\Python\Python313\python.exe`), lancé avec `py -3.13`.
Préparation de chaque terminal, depuis la racine :

```powershell
$env:PYTHONPATH = (Resolve-Path .\jeu-fourni\src).Path
```

**Blocage résolu.** Au départ, `py -3.13` répondait « No suitable Python runtime found ».
Le poste avait seulement 3.14 et 3.11. Python 3.13 a été installé, puis toute la section 2 a été refaite.

**Vérification fournie (2.4).**
`py -3.13 .\jeu-fourni\examples\cycle_commandes.py --max-hands 1 --max-seconds 60 --idle-seconds 30 --retention-seconds 60 --actions hold`
→ `player_total` 7, `hold` imposé, croupier à 17, `outcome: loss` (`lower_total`), réserve 950,
`truncated/hand_limit`. Cette commande vérifie seulement le branchement : ce n'est pas encore Fixed-17.

**Fixed-17 (version : `agent.py`, construit sur le modèle de `examples/cycle_commandes.py`).**
Le programme joue tant que la séance est active : `act` avec Fixed-17 (`hit` sous 17, `hold` à
partir de 17) s'il y a des `legal_actions`, sinon `start_hand`. Un résultat n'apparaît que dans la
réponse qui règle la main, donc il est compté une seule fois.

| Essai | Commande | Résultat | Preuve |
|---|---|---|---|
| Une main | `py -3.13 .\agent.py --max-hands 1 --max-seconds 60 --idle-seconds 30 --retention-seconds 60` | 12 → hit → 22 : loss (dépassement); réserve 950; `truncated/hand_limit` | `preuves/fixed17-1main.txt` |
| Courte séance | même commande avec `--max-hands 5` | 5 mains dans une seule séance : 1 win, 4 loss; réserve 850; `truncated/hand_limit` après 5 mains réglées | `preuves/fixed17-5mains.txt` |

**Exemples à expliquer (courte séance).**
- Main 3 : 21 dès la distribution (naturel), la main est réglée par `start_hand`, donc aucun `act` n'est ajouté.
- Main 5 : 16 → `hit` (16 < 17) → 26, dépassement, donc défaite sans jeu du croupier.

**Tests du joueur.** `py -3.13 -m unittest discover -s tests -t .` → 5 tests OK
(`tests/test_agent.py`). Ils couvrent : seuil 16/17/20, une main hit puis hold, naturel sans `act`,
nouvelle main puis arrêt, interruption sans défaite inventée.

**Version sauvegardée.** Le projet tel qu'il était à la fin de Fixed-17 est copié dans
`C:\Users\arian\VSCodeProjects\Fixed-17` avant d'ajouter l'apprentissage.

### 2026-10-29 · Première mise à jour N/S/Q (section 4.1–4.2)

**État retenu.** `(player_total, valeur de dealer_upcard)`, avec as = 11 et figures = 10.
Ce sont seulement des informations publiques connues avant l'action.

**Récompenses (proposition à confirmer par le binôme).** Victoire = +1, nul = 0, défaite = −1.
Raison : même signe et même symétrie que le gain du jeu (+50/0/−50), mais sur une petite échelle
facile à recalculer à la main. Une victoire et une défaite pèsent autant.

**Méthode.** Au règlement, le retour terminal R est attribué à chaque couple (état, action) de la
trajectoire : N += 1 et S += R, puis Q = S/N. Un couple absent vaut 0 sans être ajouté.
Un naturel (aucune décision) et une main interrompue n'attribuent aucun retour.

**Question expérimentale provisoire.** Avec R = +1/0/−1, les bilans appris finiront-ils par préférer
`hold` aux totaux élevés (17 et plus) et `hit` aux totaux bas, comme Fixed-17 ?

**Version.** `agent.py` : ajout de `random_policy`, `state`, `q_value`, `update` et de l'option `--policy random`.

| Essai | Commande | Résultat | Preuve |
|---|---|---|---|
| Une main, 1er essai | `py -3.13 .\agent.py --policy random --max-hands 1 --max-seconds 60 --idle-seconds 30 --retention-seconds 60` | Naturel du croupier dès la distribution, aucune décision, donc aucune mise à jour | `preuves/random-1main-naturel.txt` |
| Une main, 2e essai | même commande | main `dd9d0056…` : état (13, 7) → hold; croupier 18 → loss; R = −1 | `preuves/random-1main.txt` |
| Collecte | `py -3.13 .\agent.py --policy random --sessions 3 --max-hands 5 --max-seconds 60 --idle-seconds 30 --retention-seconds 60` | 3 séances de 5 mains, 16 couples alimentés | `preuves/random-3x5mains.txt` |

**Première mise à jour, recalculée à la main.** Trajectoire `[((13, 7), hold)]`, défaite, R = −1.
Avant : couple absent (N = 0, S = 0). Après : N = 0 + 1 = 1, S = 0 + (−1) = −1, Q = −1/1 = −1.
Cela correspond à la sortie du programme.

**Couple visité deux fois (collecte).** `((17, 5), hold)` : séance 2, main `db30f4db…`, nul, R = 0,
donc N = 1, S = 0, Q = 0. Séance 3, main `1200d0da…`, victoire, R = 1, donc N = 2, S = 1, Q = 1/2 = 0,5.

**Tests.** `py -3.13 -m unittest discover -s tests -t .` → 11 tests OK. Ils ajoutent : état (as = 11,
figure = 10), couple inconnu à 0 sans insertion, exemple `visite-repetee` du guide (N = 4, S = 0;
(15, 9, hold) → N = 1, S = −1), nul qui augmente N, `premiere-main` publique, naturel et interruption
sans retour.

**Bilan.** Trajectoire réelle et première mise à jour obtenues et vérifiées. Les choix restent
aléatoires : cette table ne prouve pas encore que le joueur utilise ses estimations.

**Limite connue.** La table vit en mémoire pendant une exécution; elle n'est pas encore sauvegardée.

**Prochaine vérification (R10, section 4.3).** Chaque membre recalcule un couple de
`preuves/random-3x5mains.txt`. Ensuite : choisir l'action de Q maximal (égalités au hasard),
explorer avec epsilon = 0,15, puis vérifier le gel (epsilon = 0, aucune mise à jour) en mesure.

### 2026-11-05 · Faire jouer le modèle appris (atelier C09)

**Correction.** L'atelier fixe epsilon = 0,25 en entraînement (et non 0,15 comme prévu ci-dessus).

**Changements dans `agent.py`.**
- Fixed-17 et `--policy` sont retirés : le joueur utilise toujours sa table.
- `machineLearning(table, epsilon)` : avec une probabilité epsilon, explore (`random_policy`, au hasard
  parmi les actions légales); sinon, exploite : calcule Q pour chaque action légale, garde toutes les
  actions de Q maximal et en tire une au hasard. Un couple absent vaut 0 sans être ajouté (`q_value`).
- `play_session(..., apprentissage)` : la mise à jour N/S n'a lieu que si la trajectoire n'est pas vide
  **et** que l'apprentissage est activé.
- Nouvelles options : `--epsilon` (0,25 par défaut), `--measure-sessions` (séances de mesure jouées après
  l'entraînement, avec la même table, epsilon = 0 et apprentissage désactivé) et `--details` (affiche
  N,S avant → après pour chaque couple mis à jour).
- Vérification du gel : copie profonde de la table avant la mesure, comparée avec `==` après.

**Aide de l'IA (Claude).**
- `affichage.py` est 100 % généré par IA : il ne contient que l'affichage dans le terminal, aucune
  logique d'apprentissage.
- Dans `agent.py`, la fonction interne `calculerObservation` (exploitation) a été donnée par l'IA à
  notre demande, et l'IA a regroupé les deux boucles de `main()` dans `jouer_seances`.

**Tests.** Les tests unitaires (`tests/`) ont été retirés en même temps que Fixed-17 : les 11 tests
mentionnés plus haut ne sont plus présents. La vérification se fait par les essais ci-dessous.

| Essai | Commande | Résultat | Preuve |
|---|---|---|---|
| Court, détaillé | `py -3.13 .\agent.py --sessions 3 --measure-sessions 1 --max-hands 5 --max-seconds 60 --idle-seconds 30 --retention-seconds 60 --details` | Entraînement : 15 mains, 21 couples dans la table; mesure : 5 mains (2 V, 1 N, 2 D), aucune ligne N,S; `Table identique après la mesure : True` | `preuves/learn-3x5-mesure-1x5.txt` |
| Long | `py -3.13 .\agent.py --sessions 20 --measure-sessions 2 --max-hands 50 --max-seconds 60 --idle-seconds 30 --retention-seconds 60` | Entraînement : 961 mains (348 V, 54 N, 559 D; 16 séances `hand_limit`, 4 `ruin`), 265 couples; mesure : 100 mains (41 V, 2 N, 57 D); `Table identique après la mesure : True` | `preuves/learn-20x50-mesure-2x50.txt` |

**Exemple à expliquer (essai court).** Séance 3, main 3 : `16 hit → 16 hit` face à 10, puis défaite.
Le couple `((16, 10), hit)` est visité deux fois dans la même main, donc il reçoit R = −1 deux fois :
N,S (0, 0) → (2, −2), Q = −1. C'est la même règle que l'exemple `visite-repetee`.

**Réponse provisoire à la question expérimentale (essai long).** Moyenne de Q par total du joueur,
toutes cartes du croupier confondues :

| Total | Q `hit` | Q `hold` |
|---|---|---|
| 12 | −0,22 (N = 59) | −0,39 (N = 46) |
| 14 | −0,19 (N = 54) | −0,31 (N = 67) |
| 16 | −0,63 (N = 59) | −0,64 (N = 45) |
| 17 | −0,29 (N = 35) | −0,11 (N = 56) |
| 18 | −0,55 (N = 33) | +0,11 (N = 63) |
| 20 | −0,73 (N = 30) | +0,72 (N = 109) |

Parmi les états où les deux actions ont été essayées, la table préfère `hold` dans 30 états sur 36 à
17 et plus, et `hit` (ou égalité) dans 61 états sur 79 à 16 et moins. Elle commence donc à ressembler à
Fixed-17. À 16, les deux actions sont presque égales. Beaucoup de couples n'ont encore que N = 1 ou 2 :
ces estimations restent bruitées.

**Limite connue.** La table n'est toujours pas sauvegardée : l'entraînement et la mesure doivent se
faire dans la même exécution.

## Cours 10 — Premier jalon : observer A1, ajuster A2

### 2026-11-16 · A1 : observer le modèle actuel

**Intention.** Mesurer le joueur du cours 9 **sans rien changer** au modèle, pour avoir une référence.
A2 sera comparé à cette courbe.

**Modification (A1 → A2).** Facteur : taux d'exploration à l'entraînement, epsilon = 0,25 → **0,10**
(`configs/A2.json`). Tout le reste est identique à A1 : récompenses, budgets, graines, bornes de séance et
mode de mesure.

*Rédigé après le lancement d'A2 et après avoir vu ses résultats : ce n'est donc pas une prédiction faite
avant l'essai.*

- **Raison.** Avec epsilon = 0,25, une décision d'entraînement sur quatre est tirée au hasard, par exemple
  `hit` à 20. Ces mains donnent surtout des retours négatifs et ajoutent du bruit aux estimations des couples
  visités dans la même trajectoire. Avec epsilon = 0,10, plus de mains sont jouées avec la meilleure action
  connue, tout en gardant un peu d'exploration pour essayer les deux actions.
- **Effet attendu.** Un taux de victoire en mesure qui monte plus vite au début (vers 2 000 mains). Le risque
  est que certains couples soient moins essayés et restent mal estimés : à long terme (10 000 mains), A2
  pourrait plafonner au même niveau que A1, ou un peu plus bas.

**Copie de sauvegarde.** Le projet tel qu'il était avant les changements du cours 10 est copié dans
`C:\Users\arian\VSCodeProjects\ESC Blackjack - avant-A1`.

**Changements dans `agent.py` (protocole A1/A2).** Les fonctions d'apprentissage (`machineLearning`,
`state`, `q_value`, `update`) sont inchangées.
- Les réglages sont lus dans un fichier de configuration (`--config configs/A1.json`) : epsilon,
  récompenses, points de mesure, mains par mesure, graines et bornes de séance.
- Le budget est compté en **mains réglées**, pas en séances. Le programme relance des séances jusqu'à
  atteindre exactement chaque point (2 000, 4 000, …). Quand un point est atteint entre deux mains, la séance
  est fermée avec `close_session` (aucune main en cours).
- À chaque point (0, 2 000, …, 10 000), 500 mains de mesure sont jouées sur une **copie** de la table
  (`copy.deepcopy`), avec epsilon = 0 et l'apprentissage désactivé. Ensuite, le programme vérifie que la
  copie est identique à la table. Ces mains ne comptent pas dans le budget d'entraînement.
- Une main interrompue (séance terminée pendant une décision) est comptée à part, jamais comme une défaite.
- **Correction de bogue.** Si une séance expirait juste avant `start_hand`, la réponse contenait encore le
  résultat de la main précédente, qui était alors compté deux fois. Un résultat n'est maintenant traité
  qu'une fois par main (`hand_id`).
- Une récompense peut aussi être définie par raison de fin (ex. `player_bust`); sinon, c'est la récompense
  win/tie/loss qui s'applique. A1 n'utilise que win/tie/loss.
- Sorties : `mes-resultats.csv` (même format que `resultats-fictifs.csv`), `preuves/<config>-trace.json`
  et `preuves/<config>-table.json`. Graphique : `graphique.py`, repris de `demo.py` (38-Graphique-ESC).

**Aide de l'IA (Claude).** L'IA a fait ces changements à notre demande : boucle par budget de mains,
mesures sur copie, graines, fichier de configuration, écriture du CSV et des preuves, correction du double
comptage, `graphique.py` (adapté de `demo.py`) et les nouvelles fonctions d'affichage (`afficher_titre`,
`afficher_point`). L'IA a aussi lancé l'expérience A1 ci-dessous.

**Conditions.**

| Élément | Valeur |
|---|---|
| Version du code | `agent.py`, empreinte SHA-256 `c5a1fa975235…` (enregistrée dans la trace) |
| Règles | `esc-blackjack-a26-v1` (jeu fourni, client local) |
| Configuration | `configs/A1.json` : epsilon = 0,25 en entraînement; R = +1 / 0 / −1 |
| État | `(player_total, valeur de dealer_upcard)`; retour terminal attribué à chaque visite |
| Budget | 10 000 mains réglées d'entraînement, table vide au départ, conservée entre les séances |
| Mesures | à 0, 2 000, 4 000, 6 000, 8 000, 10 000 mains; 500 mains chacune, epsilon = 0, sans apprentissage, sur une copie |
| Bornes de séance | `max_hands` 50, `max_seconds` 60, `idle_seconds` 30, `retention_seconds` 60 (identiques pour A2) |
| Graines | `graine` = 2026 (exploration, égalités, paquets d'entraînement); `graine_mesure` = 1116 (paquets de mesure, selon le point : A1 et A2 jouent les mêmes séances de mesure) |
| Environnement | CPython 3.13 (`py -3.13`), `PYTHONPATH` = `jeu-fourni/src`; graphique avec le Python du dossier `Cours 10 - Demonstrations\.venv` (Matplotlib) |

Commande : `py -3.13 .\agent.py --config configs\A1.json`

**Preuves.**
- Comptes réels : [mes-resultats.csv](mes-resultats.csv)
- Graphique : [mes-resultats.png](mes-resultats.png)
- Configuration : [configs/A1.json](configs/A1.json)
- Trace (comptes par point, fins de séance, interruptions, version) : [preuves/A1-trace.json](preuves/A1-trace.json)
- Table finale : [preuves/A1-table.json](preuves/A1-table.json)
- Sortie du terminal : [preuves/A1-sortie.txt](preuves/A1-sortie.txt)

**Résultats A1** (taux = victoires / (victoires + nulles + défaites)).

| Mains d'entraînement | Victoires | Nulles | Défaites | Taux | Couples dans la table |
|---|---|---|---|---|---|
| 0 | 165 | 18 | 317 | 33,0 % | 0 |
| 2 000 | 197 | 29 | 274 | 39,4 % | 306 |
| 4 000 | 217 | 36 | 247 | 43,4 % | 326 |
| 6 000 | 188 | 41 | 271 | 37,6 % | 334 |
| 8 000 | 210 | 49 | 241 | 42,0 % | 335 |
| 10 000 | 209 | 44 | 247 | 41,8 % | 336 |

Aucune main interrompue, à l'entraînement comme en mesure. La table était identique après chacune des six
mesures. Chaque bloc de 2 000 mains a demandé 40 à 42 séances, la plupart terminées par `hand_limit` et
quelques-unes par `ruin`.

**Constat (A1 seul).** Le taux passe de 33,0 % (table vide, égalités tirées au hasard) à 41,8 % après
10 000 mains, soit +8,8 points. Presque tout le gain arrive dans les 2 000 premières mains. Ensuite, le
taux oscille entre 37,6 % et 43,4 % sans tendance claire. Avec 500 mains par point, l'incertitude est
d'environ ±4 points : la baisse à 6 000 mains peut être du bruit. La table cesse presque de grandir après
2 000 mains (306 → 336 couples). Un seul entraînement ne suffit pas à conclure.

### 2026-11-16 · A2 : epsilon = 0,10 en entraînement

**Conditions.** Mêmes que A1 (voir le tableau ci-dessus), sauf `configs/A2.json` : epsilon = 0,10 en
entraînement. Même version de `agent.py` (`c5a1fa975235…`), mêmes graines (2026 / 1116), table vide au
départ : A2 ne reprend pas la table apprise par A1.

Commande : `py -3.13 .\agent.py --config configs\A2.json`

**Ordre réel.** A2 a été lancé avant que la raison et l'effet attendu soient notés dans ce journal.

**Preuves.**
- Comptes réels (A1 et A2) : [mes-resultats.csv](mes-resultats.csv)
- Graphique A1/A2 : [mes-resultats.png](mes-resultats.png), produit par `graphique.py`
- Configuration : [configs/A2.json](configs/A2.json)
- Trace : [preuves/A2-trace.json](preuves/A2-trace.json)
- Table finale : [preuves/A2-table.json](preuves/A2-table.json)
- Sortie du terminal : [preuves/A2-sortie.txt](preuves/A2-sortie.txt)

**Résultats A2.**

| Mains d'entraînement | Victoires | Nulles | Défaites | Taux | Couples dans la table |
|---|---|---|---|---|---|
| 0 | 165 | 18 | 317 | 33,0 % | 0 |
| 2 000 | 215 | 35 | 250 | 43,0 % | 301 |
| 4 000 | 216 | 41 | 243 | 43,2 % | 319 |
| 6 000 | 197 | 42 | 261 | 39,4 % | 329 |
| 8 000 | 217 | 42 | 241 | 43,4 % | 332 |
| 10 000 | 206 | 44 | 250 | 41,2 % | 334 |

Aucune main interrompue, à l'entraînement comme en mesure. La table était identique après chacune des six
mesures. Chaque bloc de 2 000 mains a demandé 40 ou 41 séances (37 à 39 `hand_limit`, 1 à 3 `ruin`).

### Constat et décision A1/A2

| Mains d'entraînement | A1 (ε = 0,25) | A2 (ε = 0,10) | Écart A2 − A1 |
|---|---|---|---|
| 0 | 33,0 % | 33,0 % | 0,0 pt |
| 2 000 | 39,4 % | 43,0 % | +3,6 pts |
| 4 000 | 43,4 % | 43,2 % | −0,2 pt |
| 6 000 | 37,6 % | 39,4 % | +1,8 pt |
| 8 000 | 42,0 % | 43,4 % | +1,4 pt |
| 10 000 | 41,8 % | 41,2 % | **−0,6 pt** |

**Constat.**
- À 0 mains, A1 et A2 ont exactement les mêmes comptes : même table vide, mêmes graines, mêmes paquets de
  mesure. Cela confirme que la mesure est comparable entre les deux configurations.
- **Écart final : −0,6 point** (A2 41,2 % contre A1 41,8 %), donc pratiquement une égalité.
- A2 monte plus vite au début : +3,6 points à 2 000 mains. Avec moins d'exploration, plus de mains
  d'entraînement sont jouées avec la meilleure action connue. A2 est devant ou égal à 4 points sur 5.
- A2 finit avec un peu moins de couples dans sa table (334 contre 336) : il essaie un peu moins d'actions.
- Les deux courbes plafonnent autour de 40–43 % après 2 000 mains, avec la même baisse à 6 000 mains.
- Tous les écarts sont plus petits que l'incertitude d'une mesure de 500 mains (environ ±4 points).
  Un seul entraînement par configuration ne permet pas de conclure qu'une configuration est meilleure.

**Décision : retester.** A2 n'est ni clairement meilleur ni clairement moins
bon. Son avance au début est intéressante mais pourrait venir du hasard. Il faut répéter A1 et A2 avec
plusieurs graines d'entraînement (comparaison finale à plusieurs répétitions) avant de décider de garder
epsilon = 0,10. Les résultats défavorables (−0,2 à 4 000 mains, −0,6 à 10 000) sont conservés.

**Ma décision ou ma vérification pendant A1/A2 (ajout après la rétroaction du premier jalon).**

J'ai choisi moi-même l'ajustement d'A2 : réduire epsilon de 0,25 à 0,10 à l'entraînement, sans
changer les récompenses, les graines ou les budgets.

Ma raison au moment de l'essai : avec moins de coups joués au hasard, je pensais que la table
apprendrait à partir de meilleures mains. (La raison détaillée plus haut a été rédigée après l'essai A2.)

## Après le cours 10 — Prolongement hors protocole

### 2026-11-18 · Reprendre une table et ne plus l'écraser

**Intention.** Pouvoir continuer l'entraînement d'une table déjà apprise, sans jamais perdre l'ancienne,
et laisser le modèle apprendre pendant le concours.

**Changements dans `agent.py`.** Les fonctions d'apprentissage (`machineLearning`, `state`, `q_value`,
`update`) sont inchangées.
- Nouvelle option `--reprendre [TABLE]` : l'entraînement part d'une table sauvegardée (par défaut
  `preuves/<configuration>-table.json`) au lieu d'une table vide. Sans l'option, la table part de zéro,
  comme le demandent les consignes (p. 3) : A2 ne poursuit pas A1.
- La table sauvegardée n'est plus jamais écrasée. L'ancienne version est d'abord copiée dans
  `preuves/historique/` (nom horodaté), puis ce que l'exécution a appris (N et S) est **ajouté** aux
  compteurs du fichier (`ajouter_au_fichier`).
- En reprise, la graine d'entraînement dépend aussi du nombre de visites déjà apprises : une reprise voit de
  nouveaux paquets au lieu de rejouer ceux de l'entraînement précédent.
- Une reprise écrit sa trace à part (`<configuration>-reprise-<date>-trace.json`) et ne modifie pas
  `mes-resultats.csv`.

**Changements dans `concours.py`.** Par défaut, l'agent apprend pendant la run : après chaque main réglée,
la trajectoire reçoit sa récompense (+1 / 0 / −1, comme A1/A2) et ses visites sont ajoutées au fichier de la
table. Epsilon reste à 0. Une copie de sécurité est faite au début de la run. `--fige` joue sans apprendre.
Après une reprise réseau, la main en cours n'a pas de trajectoire connue : elle ne produit aucune mise à
jour.

**Tests (sur une copie du projet).** Trois entraînements de suite ont fait passer la table de 12 124 à
12 503, 12 880 puis 13 223 visites, avec une archive à chaque écriture; le CSV n'a pas été modifié par les
reprises. Une run de concours simulée avec le moteur local a ajouté ses visites au fichier après chaque main
(fichier et table en mémoire identiques à la fin); avec `--fige`, le fichier est resté identique.

**Limite connue.** Relancer une configuration sans `--reprendre` ajoute aussi au fichier, mais avec les
mêmes graines : ce sont les mêmes parties rejouées, pas de nouveaux cas.

**Ma décision.** J'ai demandé de pouvoir reprendre l'entraînement d'une table déjà apprise, sans jamais écraser l'ancienne.

**Aide de l'IA (Claude).** L'IA a écrit ces changements et les tests ci-dessus à notre demande.

### 2026-11-18 · A1-1M et A2-1M : 1 000 000 de mains d'entraînement

**Intention.** Vérifier si un entraînement beaucoup plus long améliore le modèle, et si un écart entre A1
et A2 apparaît avec des mesures plus précises.

**Effet attendu.** Peu de gain : les courbes A1 et A2 plafonnaient déjà autour de 40–43 % après
2 000 mains. L'état (total, carte du croupier) limite probablement ce que le modèle peut apprendre.

**Conditions.** Hors protocole des consignes : un seul entraînement par configuration, pas cinq
répétitions. A1 et A2 ne sont pas modifiés.

| Élément | Valeur |
|---|---|
| Version du code | `agent.py`, empreinte SHA-256 `c5923c002d1b…` (enregistrée dans la trace) |
| Configurations | `configs/A1-1M.json` (epsilon = 0,25) et `configs/A2-1M.json` (epsilon = 0,10); R = +1 / 0 / −1 |
| Budget | 1 000 000 de mains réglées d'entraînement, table vide au départ (sans `--reprendre`) |
| Mesures | à 0, 10 000, 50 000, 100 000, 250 000, 500 000, 750 000 et 1 000 000 mains; **2 000 mains** chacune (environ ±2 points au lieu de ±4), epsilon = 0, sans apprentissage, sur une copie |
| Bornes de séance | identiques à A1/A2 (`max_hands` 50, 60 s, 30 s, 60 s) |
| Graines | `graine` = 2026, `graine_mesure` = 1116 : A1-1M et A2-1M jouent les mêmes séances de mesure |
| Environnement | CPython 3.13.15, `PYTHONPATH` = `jeu-fourni/src`; les deux configurations en parallèle, environ 30 minutes chacune |

Commandes : `python agent.py --config configs/A1-1M.json` et `python agent.py --config configs/A2-1M.json`

**Incident.** Le premier lancement des deux configurations s'est arrêté dès l'import
(`ModuleNotFoundError: No module named 'blackjack'`) : `PYTHONPATH` n'était pas défini dans le terminal.
Aucune main n'a été jouée et aucun fichier n'a été écrit. Les deux configurations ont été relancées avec
`PYTHONPATH`.

**Preuves.**
- Comptes réels : [mes-resultats.csv](mes-resultats.csv) (lignes `A1-1M` et `A2-1M`)
- Configurations : [configs/A1-1M.json](configs/A1-1M.json), [configs/A2-1M.json](configs/A2-1M.json)
- Traces : [preuves/A1-1M-trace.json](preuves/A1-1M-trace.json), [preuves/A2-1M-trace.json](preuves/A2-1M-trace.json)
- Tables finales : [preuves/A1-1M-table.json](preuves/A1-1M-table.json), [preuves/A2-1M-table.json](preuves/A2-1M-table.json)
- Sorties du terminal : [preuves/A1-1M-sortie.txt](preuves/A1-1M-sortie.txt), [preuves/A2-1M-sortie.txt](preuves/A2-1M-sortie.txt)

**Résultats** (taux = victoires / (victoires + nulles + défaites); 2 000 mains par point).

| Mains d'entraînement | A1-1M V / N / D | A1-1M taux | A2-1M V / N / D | A2-1M taux | Écart A2 − A1 |
|---|---|---|---|---|---|
| 0 | 660 / 85 / 1 255 | 33,0 % | 660 / 85 / 1 255 | 33,0 % | 0,0 pt |
| 10 000 | 821 / 163 / 1 016 | 41,0 % | 815 / 166 / 1 019 | 40,8 % | −0,2 pt |
| 50 000 | 842 / 167 / 991 | 42,1 % | 829 / 174 / 997 | 41,5 % | −0,6 pt |
| 100 000 | 877 / 166 / 957 | 43,9 % | 865 / 159 / 976 | 43,2 % | −0,7 pt |
| 250 000 | 886 / 157 / 957 | 44,3 % | 872 / 148 / 980 | 43,6 % | −0,7 pt |
| 500 000 | 882 / 156 / 962 | 44,1 % | 886 / 155 / 959 | 44,3 % | +0,2 pt |
| 750 000 | 867 / 181 / 952 | 43,4 % | 874 / 182 / 944 | 43,7 % | +0,3 pt |
| 1 000 000 | 839 / 206 / 955 | 42,0 % | 851 / 212 / 937 | 42,5 % | +0,5 pt |

Aucune main interrompue, à l'entraînement comme en mesure. La table était identique après chacune des huit
mesures. Entraînement : 20 100 séances pour A1-1M (19 432 `hand_limit`, 660 `ruin`, 1 `goal_reached`) et
20 044 pour A2-1M (19 724 `hand_limit`, 305 `ruin`, 8 `goal_reached`); 7 fermetures explicites chacun aux
points de mesure. Tables finales : 340 couples chacune, 1 265 062 visites (A1-1M) et 1 293 634 (A2-1M).

**Constat.**
- Le taux plafonne autour de 43–44 % dès 100 000 mains. Les 900 000 mains suivantes n'apportent rien de
  mesurable. La table est complète (340 couples) dès 50 000 mains.
- La baisse à 1 000 000 mains vient surtout des nulles (206 et 212 contre environ 155 aux points
  précédents); les défaites restent stables (environ 950). Chaque point utilise des paquets de mesure
  différents : cette baisse est probablement due aux cartes de ce point, pas à un recul du modèle.
- A1 et A2 restent à égalité : l'écart le plus grand est de 0,7 point, sous l'incertitude d'environ
  ±2 points. A1 est légèrement devant jusqu'à 250 000 mains, A2 à partir de 500 000.
- Plus de mains d'entraînement ne suffit pas : pour dépasser ce plafond, il faudrait changer la
  représentation de l'état (par exemple l'as utilisable, facultatif dans les consignes).

**Décision.** Ne pas prolonger l'entraînement au-delà de 100 000 mains : le coût augmente sans gain mesurable.
La comparaison A1/A2 reste à faire selon le protocole des consignes (cinq répétitions). Pour le concours, la
table `preuves/A2-1M-table.json` est retenue : ses estimations reposent sur beaucoup plus de visites que
celles de la table à 10 000 mains.

**Ma décision.** J'ai demandé cet essai : voir si un entraînement beaucoup plus long (1 000 000 de mains) améliorait A1 et A2.

**Aide de l'IA (Claude).** L'IA a créé les deux configurations, lancé les entraînements et rédigé cette
entrée à partir des traces.

### 2026-11-19 · A3 : as utilisable, comptage des cartes et epsilon décroissant

**Intention.** Dépasser le plafond d'environ 43–44 % de A1-1M/A2-1M. La politique apprise par A2-1M
reprend presque toute la stratégie de base : le plafond vient de l'état (total, carte du croupier), pas de
l'entraînement.

**Changements** (dans `agent.py`; toutes les clés sont facultatives, A1/A2 restent inchangés).
- État `as+compte` : (total, carte du croupier, as utilisable, niveau de comptage). Le niveau vient du
  comptage Hi-Lo des cartes **révélées** du paquet en cours (`MemoireCartes` : chaque `event_id` compté une
  seule fois, mémoire vidée quand `shoe_id` change), ramené à 52 cartes restantes et regroupé en
  5 niveaux de −2 à +2. La carte cachée n'est comptée qu'à sa révélation.
- Epsilon décroissant : 0,25 × 100 000 / (100 000 + k), k = mains déjà apprises. En Monte-Carlo
  « on-policy », Q estime la politique qui explore encore; un epsilon qui tend vers 0 la rapproche de la
  politique gloutonne mesurée.
- Paquets de mesure communs : tous les points et les deux références jouent les mêmes séances de mesure.
- Références sans apprentissage mesurées sur ces paquets : fixe-17 et stratégie de base (tirer/rester,
  croupier reste sur 17 souple).
- Arrêt au plateau : l'entraînement s'arrête quand deux points de suite n'améliorent pas le meilleur gain
  par main d'au moins 0,005 mise (0,25 crédit).
- Récompenses +1 / 0 / −1 inchangées : elles maximisent le gain net par main, la mesure commune des
  consignes.

**Conditions.** Hors protocole : un seul entraînement, trois facteurs changés ensemble par rapport à
A2-1M (l'effet de chacun n'est donc pas isolé).

| Élément | Valeur |
|---|---|
| Version du code | `agent.py`, empreinte SHA-256 `607817d7d2fc…` (enregistrée dans la trace) |
| Configuration | `configs/A3.json` |
| Budget | jusqu'à 4 000 000 de mains; **arrêt au plateau à 2 000 000** |
| Mesures | 5 000 mains par point, epsilon = 0, sans apprentissage, sur une copie; mêmes paquets à chaque point |
| Bornes de séance | identiques à A1/A2 (`max_hands` 50, 60 s, 30 s, 60 s) |
| Graines | `graine` = 2026, `graine_mesure` = 1116 |
| Environnement | CPython 3.13.15, `PYTHONPATH` = `jeu-fourni/src`; durée 58 min 47 s |

Commande : `python agent.py --config configs/A3.json`
Non-régression : A1 relancé avec ce code redonne exactement les mêmes comptes que dans le CSV.
Tests : `python -m unittest discover -s tests` (11 tests, tous réussis).

**Preuves.**
- Comptes réels : [mes-resultats.csv](mes-resultats.csv) (lignes `A3`)
- Trace : [preuves/A3-trace.json](preuves/A3-trace.json) (références, epsilon par tranche, raison de l'arrêt)
- Table finale : [preuves/A3-table.json](preuves/A3-table.json)
- Sortie du terminal : [preuves/A3-sortie.txt](preuves/A3-sortie.txt)

**Résultats** (5 000 mains par point; gain net en crédits par main, mise 50).

| Joueur | V / N / D | Taux de victoire | Gain net / main |
|---|---|---|---|
| Référence fixe-17 | 2 056 / 475 / 2 469 | 41,1 % | −4,13 |
| Référence stratégie de base | 2 181 / 430 / 2 389 | 43,6 % | −2,08 |
| A3 à 0 main | 1 602 / 210 / 3 188 | 32,0 % | −15,86 |
| A3 à 25 000 | 2 084 / 364 / 2 552 | 41,7 % | −4,68 |
| A3 à 50 000 | 2 111 / 344 / 2 545 | 42,2 % | −4,34 |
| A3 à 100 000 | 2 152 / 394 / 2 454 | 43,0 % | −3,02 |
| A3 à 200 000 | 2 158 / 408 / 2 434 | 43,2 % | −2,76 |
| A3 à 400 000 | 2 171 / 409 / 2 420 | 43,4 % | −2,49 |
| A3 à 700 000 | 2 177 / 417 / 2 406 | 43,5 % | −2,29 |
| A3 à 1 000 000 | 2 202 / 416 / 2 382 | 44,0 % | −1,80 |
| A3 à 1 500 000 | 2 196 / 408 / 2 396 | 43,9 % | −2,00 |
| A3 à 2 000 000 | 2 208 / 410 / 2 382 | 44,2 % | −1,74 |

Aucune main interrompue; table identique après chacune des dix mesures. Entraînement : 40 079 séances
(39 550 `hand_limit`, 489 `ruin`, 31 `goal_reached`, 9 fermetures aux points de mesure). Table finale :
2 600 couples, 2 618 447 visites. Epsilon : 0,25 au départ, 0,023 à 1 000 000, 0,012 à 2 000 000.

**Constat.**
- A3 apprend plus lentement que A1/A2 (2 600 couples au lieu de 340) : il faut environ 1 000 000 de mains
  pour rejoindre puis dépasser légèrement la stratégie de base.
- À partir de 1 000 000 de mains, A3 est au niveau de la stratégie de base ou un peu au-dessus
  (−1,74 contre −2,08 crédit/main). L'écart (environ 0,3 crédit/main) reste **sous l'incertitude d'une
  mesure de 5 000 mains** (écart-type d'environ 0,7 crédit/main, soit ±1,3 à 95 %) : les paquets communs réduisent le bruit, mais les
  cartes divergent dès que deux joueurs décident différemment. On ne peut pas conclure que A3 bat la
  stratégie de base.
- Les gains entre 1 000 000 et 2 000 000 mains sont sous le seuil de 0,25 crédit/main : l'arrêt au plateau
  a évité 2 000 000 de mains (environ une heure) sans gain attendu.
- Le gain par main reste négatif : avec seulement tirer/rester et une mise fixe, le jeu reste défavorable
  au joueur; le comptage ne sert qu'aux décisions, pas à la mise.

**Décision.** Conserver A3 comme extension facultative et `preuves/A3-table.json` comme meilleure table
pour le concours. Limites : trois facteurs changés ensemble; une seule répétition. Prochaine vérification
utile : isoler chaque facteur (état `as` seul, puis `as+compte` sans décroissance d'epsilon) et mesurer
A3 contre la stratégie de base sur plus de mains.

**Ma décision.** J'ai choisi les trois facteurs essayés ensemble dans A3 : as utilisable, comptage des cartes et epsilon décroissant.

**Aide de l'IA (Claude).** L'IA a écrit les changements de `agent.py` et `concours.py`, les tests de
`tests/test_agent_a3.py`, la configuration A3, lancé l'entraînement et rédigé cette entrée à partir de la
trace. Vérifications : tests unitaires, non-régression de A1, comptes relus dans le CSV et la trace.

### 2026-11-19 · Isolation des facteurs de A3 et mesure longue des tables finales

**Intention.** A3 change trois facteurs ensemble. Mesurer l'effet de chacun : comptage, as utilisable,
décroissance d'epsilon.

**Changement.** Trois configurations identiques à `configs/A3.json` sauf un facteur, budget maximal de
2 000 000 de mains (celui de A3), même règle d'arrêt au plateau :

| Configuration | État | Epsilon | Contraste |
|---|---|---|---|
| `configs/A3-eps-fixe.json` | as + comptage | 0,25 constant | A3 − A3-eps-fixe = décroissance d'epsilon |
| `configs/A3-as.json` | as, sans comptage | décroissant | A3 − A3-as = comptage |
| `configs/A3-base.json` | total, croupier | décroissant | A3-as − A3-base = as utilisable |

Nouveau script `mesurer.py` : mesure longue d'une table figée ou d'une référence, sans entraînement,
sur les mêmes paquets (graine `mesure-1116`), table comparée avant/après.

**Conditions.** Version `agent.py` `607817d7d2fc…`; trois entraînements en parallèle (29 à 45 min).
Mesures longues : **100 000 mains par joueur** (erreur type ±0,15 crédit/main au lieu d'environ ±0,7),
six mesures en parallèle (environ 6 min). Pour A3, la table mesurée est celle de la fin de
l'entraînement (`preuves/A3-table-fin-entrainement.json`, 2 618 447 visites, copiée de l'archive
`historique/A3-table-20261119-153813-185444.json`) : la table `A3-table.json` a depuis reçu 3 142 visites
d'une partie de concours jouée sans `--fige`.

**Résultats des entraînements** (5 000 mains par point; gain net en crédits par main).

| Mains | A3 | A3-eps-fixe | A3-as | A3-base |
|---|---|---|---|---|
| 25 000 | −4,68 | −4,55 | −4,36 | −3,50 |
| 100 000 | −3,02 | −3,80 | −3,24 | −2,80 |
| 400 000 | −2,49 | −2,03 | −2,43 | −2,34 |
| 700 000 | −2,29 | −2,14 | −2,81 | −2,35 (arrêt) |
| 1 000 000 | −1,80 | −2,50 (arrêt) | −2,87 (arrêt) | |
| 2 000 000 | −1,74 (arrêt) | | | |

Aucune main interrompue; table identique après chaque mesure. Couples : 2 600 (A3, A3-eps-fixe),
520 (A3-as), 340 (A3-base).

**Mesure longue des modèles finaux** (100 000 mains chacun, mêmes paquets, epsilon = 0, tables identiques
avant/après). Preuves : `preuves/mesure-longue-*.json`.

| Joueur | V / N / D | Gain net / main |
|---|---|---|
| Référence stratégie de base | 43 496 / 8 445 / 48 059 | **−2,28** ± 0,15 |
| A3-eps-fixe | 43 509 / 8 104 / 48 387 | −2,44 ± 0,15 |
| A3-as | 43 399 / 8 181 / 48 420 | −2,51 ± 0,15 |
| A3 | 43 254 / 8 278 / 48 468 | −2,61 ± 0,15 |
| A3-base | 42 980 / 8 329 / 48 691 | −2,86 ± 0,15 |
| Référence fixe-17 | 41 324 / 9 418 / 49 258 | −3,97 ± 0,15 |

Contrastes (modèles finaux) :
- **As utilisable** : A3-as − A3-base = **+0,35** crédit/main. Seul effet positif, d'environ deux
  erreurs types : probable, mais non prouvé par une seule répétition.
- **Comptage** : A3 − A3-as = **−0,10**. Aucun effet mesurable.
- **Décroissance d'epsilon** : A3 − A3-eps-fixe = **−0,17**. Aucun effet mesurable.

**Constat.**
- **Correction de l'entrée A3.** A3 ne fait pas mieux que la stratégie de base : mesuré sur 100 000 mains,
  il est à −2,61 contre −2,28. Le −1,74 du point à 2 000 000 mains (5 000 mains) était un écart dû aux cartes
  de cette mesure. Les quatre agents appris restent sous la stratégie de base.
- Le comptage n'apporte rien ici. Explications probables : avec seulement tirer/rester et une mise fixe,
  le gain théorique du comptage est faible; et il multiplie les états par 5 (2 600 couples), donc chaque
  moyenne Q = S/N repose sur moins de visites, avec des issues très bruitées (+1/−1).
- L'as utilisable est le seul ajout qui semble utile, et il coûte peu (520 couples).
- Points de mesure de 5 000 mains : suffisants pour voir la courbe d'apprentissage, trop bruités pour
  départager des modèles proches. L'arrêt au plateau s'est donc parfois déclenché sur du bruit.

**Décision.** Abandonner le comptage et la décroissance d'epsilon : coût plus élevé (jusqu'à 2 000 000
de mains, 2 600 couples) sans gain mesurable. Garder l'as utilisable comme seul ajout justifié. Pour le
concours, aucune table apprise n'est nettement meilleure qu'une autre; A3-as (−2,51, 520 couples) est
le choix le plus simple parmi les meilleures. Limites : une seule répétition par configuration; les
budgets d'entraînement diffèrent (arrêts au plateau à 700 000, 1 000 000 et 2 000 000 mains).

**Ma décision.** J'ai demandé d'isoler chaque facteur de A3 et de mesurer l'effet de chacun séparément.

**Aide de l'IA (Claude).** L'IA a créé les trois configurations et `mesurer.py`, lancé les essais et rédigé
cette entrée à partir des traces et des mesures longues. Vérifications : tables identiques avant/après
chaque mesure, comptes relus dans les fichiers JSON.

### 2026-11-22 · A4 : Q-learning et exploration dirigée

**Intention.** Corriger la cause des écarts entre A3-as et la stratégie de base. La table A3-as choisissait
une autre action que la stratégie de base dans 12 états, presque tous des couples dont l'action écartée
n'avait que 21 à 150 visites (ex. 15 souple contre 6 : 39 visites de hit). Deux causes : (1) Q = S/N garde
pour toujours les retours de la politique qui explore (Monte-Carlo « on-policy »); (2) avec epsilon seul,
une action jugée mauvaise tôt n'est presque plus essayée, et son estimation reste fausse.

**Changement** (système B : l'attribution change, plus seulement son nom).
- `update_q_learning` : à la fin de la main, de la dernière décision vers la première,
  Q(s,a) ← Q(s,a) + (cible − Q(s,a))/N. Dernière décision : cible = récompense terminale. Hit suivi d'une
  décision s' : cible = max Q(s', ·), sans escompte. La cible ne dépend pas de l'action jouée ensuite :
  Q estime la politique gloutonne pendant l'exploration (hors politique). Avec α = 1/N, la table garde le
  format N, S de A1–A3. Si s' n'a encore aucune action essayée, la cible est la récompense (aucune valeur
  inventée).
- `action_moins_visitee` : à l'entraînement, si une action légale de l'état a moins de 2 000 visites, on
  joue la moins visitée; sinon epsilon-greedy (epsilon = 0,25 constant).
- Deux états facultatifs testés : `as+cartes` (main de plus de deux cartes, paquet unique de 52 cartes) et
  `as+compte` (déjà présent).
- Cinq configurations, budget fixe de 2 000 000 de mains (sans arrêt au plateau, pour des budgets égaux) :

| Configuration | Méthode | Exploration dirigée | État | Contraste |
|---|---|---|---|---|
| `configs/A4.json` | Q-learning | oui | as | modèle retenu |
| `configs/A4-mc.json` | Monte-Carlo | oui | as | A4 − A4-mc = Q-learning |
| `configs/A4-sans-dirigee.json` | Q-learning | non | as | A4 − A4-sans-dirigee = exploration dirigée |
| `configs/A4-cartes.json` | Q-learning | oui | as + cartes | A4-cartes − A4 = indicateur de cartes |
| `configs/A4-compte.json` | Q-learning | oui | as + compte | A4-compte − A4 = comptage |

**Conditions.** Version `agent.py` `3a0e0a1797e0` (dans les traces); CPython 3.13.15, `PYTHONPATH` =
`jeu-fourni/src`. Cinq entraînements en parallèle (71 min). Points de mesure de 5 000 mains sur paquets
communs. Mesures longues : `mesurer.py`, 100 000 mains par joueur sur **deux jeux de paquets** (graines de
mesure 1116 et 2027), epsilon = 0, tables identiques avant/après dans les douze mesures.
Non-régression : A1 relancé avec ce code redonne exactement ses comptes du CSV. Tests :
`python -m unittest discover -s tests` (21 tests, dont 10 nouveaux dans `tests/test_agent_a4.py`, tous réussis).

**Résultats des entraînements** (5 000 mains par point, gain net en crédits par main; stratégie de base sur
les mêmes paquets : −2,08).

| Mains | A4 | A4-mc | A4-sans-dirigee | A4-cartes | A4-compte |
|---|---|---|---|---|---|
| 100 000 | −2,17 | −4,78 | −2,35 | −2,37 | −2,61 |
| 500 000 | −2,08 | −4,11 | −1,95 | −1,98 | −1,83 |
| 1 000 000 | −2,08 | −3,81 | −1,95 | −1,81 | −1,62 |
| 2 000 000 | −2,08 | −2,78 | −1,91 | −1,91 | −2,12 |

**Mesures longues** (100 000 mains par graine; erreur type d'environ 0,15 crédit/main par mesure, 0,11 pour
la moyenne des deux). Preuves : `preuves/mesures-A4/`.

| Joueur | Graine 1116 | Graine 2027 | Moyenne |
|---|---|---|---|
| A4-compte | −2,19 | −2,07 | −2,13 |
| A4-sans-dirigee | −2,28 | −2,07 | −2,17 |
| **A4** | −2,28 | −2,11 | **−2,20** |
| Référence stratégie de base | −2,28 | −2,11 | −2,20 |
| A4-cartes | −2,31 | −2,15 | −2,23 |
| A4-mc | −2,67 | −2,54 | −2,61 |
| (rappel) A3-as, graine 1116 | −2,51 | | |

**Constat.**
- **A4 a appris exactement la stratégie de base** : 0 désaccord sur ses 260 états, et des comptes
  identiques à la référence sur les 200 000 mains mesurées (43 496 / 8 445 / 48 059 et 43 721 / 8 337 / 47 942).
  C'est le premier modèle appris qui atteint ce niveau; A3-as en restait à −2,51 avec 12 désaccords.
- **Q-learning** : A4 − A4-mc = **+0,41** crédit/main (environ 3,7 erreurs types), sur les deux graines.
  Avec l'exploration dirigée, qui force par exemple des hits sur 20, Monte-Carlo attribue ces mauvais
  résultats aux décisions précédentes; le Q-learning les ignore puisqu'il vise le max de l'état suivant.
- **Exploration dirigée** : A4 − A4-sans-dirigee = −0,03. Aucun effet mesurable sur le modèle final : à
  epsilon = 0,25 constant, le Q-learning visite assez les deux actions. A4-sans-dirigee diffère de la
  stratégie de base sur un seul état (13 contre 2, Q à −0,316 contre −0,320 : quasi-égalité).
- **Cartes et comptage** : +0,07 et −0,03 par rapport à A4, sous l'erreur type. Aucun effet démontré; ils
  multiplient les états par 2 et par 5.
- Le gain reste négatif (environ −2,2 crédits par main) : avec seulement tirer/rester et une mise fixe,
  la stratégie de base est proche du plafond, et aucun agent ne peut rendre le jeu favorable.

**Décision.** Retenir **A4** (`preuves/A4-table.json`) pour le concours, joué avec `--fige` : c'est la
table la plus simple (520 couples) parmi les meilleures, et sa politique est vérifiée état par état.
A4-compte n'est pas retenu : son avance de 0,07 n'est pas significative et il a cinq fois plus d'états.
Limites : une seule répétition d'entraînement par configuration (deux graines de mesure, mais une seule
graine d'entraînement); le concours, avec 500 GP de départ et 1 000 mains, reste dominé par la variance.

**Ma décision.** J'ai demandé de comprendre pourquoi A3-as restait sous la stratégie de base. Ce diagnostic a mené aux changements de A4.

**Aide de l'IA (Claude).** L'IA a diagnostiqué les désaccords de A3-as, écrit `update_q_learning`,
`action_moins_visitee`, l'état `as+cartes`, les tests de `tests/test_agent_a4.py` et les cinq configurations,
lancé les entraînements et les mesures, et rédigé cette entrée à partir des traces. Vérifications : tests
unitaires, non-régression de A1, tables identiques avant/après chaque mesure, comparaison état par état
avec la stratégie de base.

### 2026-11-25 · A5 : anticipation avec la mémoire des cartes

**Intention.** A4 joue exactement la stratégie de base : pour faire mieux, il faut utiliser les cartes
déjà sorties du paquet. Le comptage par niveaux (A3, A4-compte) n'avait rien donné de mesurable. Question :
combien reste-t-il à gagner, et peut-on le récupérer sans multiplier les états ?

**Analyse préalable** (simulateur maison, hors moteur : `preuves/analyse-A5/`). Par rapport à un joueur
qui calculerait exactement la meilleure action avec toutes les cartes non vues, la stratégie de base perd
0,37 ± 0,03 crédit par main. Presque toute cette marge vient de la carte que le joueur va tirer (reste-t-il
des petites cartes ?), pas du croupier : un modèle qui apprend le croupier par carte visible seulement et
calcule le tirage avec les cartes non vues ne perd plus que 0,06 ± 0,01. Ajouter un niveau de comptage au
modèle du croupier ne change rien (0,07). D'où A5.

**Changement** (`agent.py`, méthode `anticipation`; A1–A4 inchangés).
- **Ce qui est appris.** La table ne contient que des couples ((total, croupier), `hold`), au même format
  N, S, Q = S/N. `update_hold_tous_totaux` : quand le croupier a joué sa main jusqu'au bout, son total final
  dit ce qu'aurait rapporté « rester » à chaque total de 4 à 21 contre cette carte visible; les 18 couples
  reçoivent une visite et la récompense de cette issue (+1 / 0 / −1). Si le joueur a dépassé ou s'il y a un
  naturel, le croupier n'a pas tiré : aucune mise à jour.
- **Ce qui est calculé.** Q(`hit`) n'est pas dans la table. `q_anticipation` le calcule à chaque décision :
  pour chaque valeur de carte encore non vue, probabilité = cartes non vues de cette valeur / cartes non
  vues; si le total dépasse 21, récompense de défaite; sinon valeur du nouvel état (Q(`hold`) à 21, sinon le
  maximum de Q(`hold`) et de Q(`hit`) calculé de la même façon). Les cartes non vues viennent de
  `MemoireCartes.restantes()` : 52 cartes moins les cartes révélées (`event_id` dédupliqués, mémoire vidée
  au changement de `shoe_id`). La carte cachée du croupier compte comme une carte non vue.
- **Raccourci.** `tirage_sans_risque` : à 11 ou moins, ou à 16 souple ou moins, tirer ne peut pas nuire
  (aucun dépassement possible, et rester à 16 ou moins rapporte la même chose quel que soit le total).
- **Exploration.** Epsilon = 0 : le total final du croupier ne dépend pas de l'action du joueur, donc aucune
  action au hasard n'est nécessaire pour apprendre Q(`hold`).
- `mesurer.py` et `concours.py` reconnaissent une table A5 (`methode_de_table` : que des couples `hold`).

**Écart avec la méthode commune des consignes.** A5 attribue une récompense à des couples qui n'ont pas été
joués (les 18 totaux), et une partie de la décision est un calcul, pas une valeur apprise. C'est une
extension facultative hors protocole, comme A3 et A4 : elle ne remplace pas A1/A2/B1/B2.

**Conditions.**

| Élément | Valeur |
|---|---|
| Version du code | `agent.py`, empreinte SHA-256 `bc6ac4c62853` (dans la trace) |
| Configuration | `configs/A5.json` : méthode `anticipation`, état `base`, epsilon = 0, R = +1 / 0 / −1 |
| Budget | 500 000 mains d'entraînement, table vide au départ (environ 20 min) |
| Points de mesure | 5 000 mains, paquets communs, sur une copie de la table |
| Mesures longues | `mesurer.py`, 100 000 mains par joueur et par graine, **quatre graines** (1116, 2027, 3033, 4044), epsilon = 0 |
| Table mesurée | `preuves/A5-table-fin-entrainement.json` (empreinte `a59469c01786`, copie de `A5-table.json`) |
| Bornes de séance | identiques à A1–A4 (`max_hands` 50, 60 s, 30 s, 60 s) |
| Environnement | CPython 3.13.15, `PYTHONPATH` = `jeu-fourni/src` |

Commande : `python agent.py --config configs/A5.json`
Non-régression : A1 relancé avec ce code redonne exactement ses comptes du CSV.
Tests : `python -m unittest discover -s tests` (74 tests, dont 21 dans `tests/test_agent_a5.py` et 32 dans
`tests/test_mises.py`, tous réussis).

**Résultats de l'entraînement** (5 000 mains par point; stratégie de base sur les mêmes paquets : −2,08;
fixe-17 : −4,13). Preuves : `preuves/A5-trace.json`, `preuves/A5-sortie.txt`, lignes `A5` du CSV.

| Mains d'entraînement | V / N / D | Gain net / main |
|---|---|---|
| 0 | 2 116 / 314 / 2 570 | −4,54 |
| 1 000 | 2 188 / 418 / 2 394 | −2,06 |
| 10 000 | 2 204 / 431 / 2 365 | −1,61 |
| 50 000 | 2 200 / 427 / 2 373 | −1,73 |
| 100 000 | 2 201 / 425 / 2 374 | −1,73 |
| 250 000 | 2 211 / 426 / 2 363 | −1,52 |
| 500 000 | 2 212 / 427 / 2 361 | −1,49 |

Aucune main interrompue; table identique après chacune des sept mesures. Entraînement : 10 014 séances
(9 928 `hand_limit`, 69 `ruin`, 11 `goal_reached`, 6 fermetures aux points de mesure). Table finale :
180 couples, 6 825 744 visites (une main où le croupier joue renseigne 18 couples).

**Mesures longues** (100 000 mains par graine, gain net en crédits par main, erreur type 0,15 par mesure;
tables identiques avant/après). Preuves : `preuves/mesures-A5/`, et `preuves/mesures-A4/` pour A4 et la
stratégie de base sur les graines 1116 et 2027.

| Graine | A4 (= stratégie de base) | A5 | Écart A5 − A4 |
|---|---|---|---|
| 1116 | −2,28 | −1,91 | +0,38 |
| 2027 | −2,11 | −1,89 | +0,22 |
| 3033 | −2,12 | −1,86 | +0,25 |
| 4044 | −2,14 | −1,93 | +0,20 |
| Moyenne | −2,16 | **−1,90** | **+0,26** |

**Constat.**
- **A5 fait mieux que la stratégie de base sur les quatre graines**, de 0,26 crédit par main en moyenne
  (400 000 mains par joueur). C'est le premier modèle du projet à dépasser cette référence. L'écart est
  proche de la prévision de l'analyse préalable (0,37 − 0,06 = 0,31).
- Incertitude : si les quatre écarts étaient indépendants, l'erreur type de leur moyenne serait d'environ
  0,11 (écart à 2,4 erreurs types). Les paquets communs réduisent le bruit : la dispersion observée entre
  graines donne 0,04. La vraie valeur est entre les deux.
- A5 apprend beaucoup plus vite : il rejoint la stratégie de base en 1 000 mains (A4 : environ 100 000) et
  ne progresse plus de façon mesurable après 10 000 mains. Raisons : 180 couples seulement, 18 couples mis à
  jour par main, et la partie la plus difficile (la valeur de tirer) est calculée au lieu d'être estimée.
- Avec une table vide, A5 joue déjà à −4,54 (table vide de A3 : −15,86) : le calcul du tirage évite
  les dépassements même sans rien savoir du croupier.
- Le gain reste négatif (environ −1,9 crédit par main, soit −3,8 % de la mise).

**Décision.** Retenir **A5** (`preuves/A5-table-fin-entrainement.json`) comme meilleur modèle et pour le
concours. Limites : une seule répétition d'entraînement; la marge restante (environ 0,06 crédit par main)
demanderait un modèle du croupier qui dépend des cartes sorties; l'analyse préalable repose sur un
simulateur maison, seules les mesures de `mesurer.py` sont des preuves faites avec le moteur fourni.

**Ma décision.** J'ai fixé l'objectif de faire mieux que la stratégie de base en utilisant les cartes déjà sorties. Après les mesures longues, j'ai décidé de retenir A5 comme meilleur modèle et pour le concours.

**Aide de l'IA (Claude).** L'IA a fait l'analyse préalable, écrit les ajouts A5 de `agent.py`, les tests,
la configuration, lancé l'entraînement et les mesures, et rédigé cette entrée à partir des traces.
Vérifications : tests unitaires (calculs de `q_anticipation` refaits à la main dans les tests),
non-régression de A1, tables identiques avant/après chaque mesure.

### 2026-11-25 · Concours : mise variable de 25 à 100 GP (hors ESC)

**Intention.** Les règles du concours ont changé : la mise se choisit avant chaque main (25 à 100 GP),
départ à 500 GP, 1 000 mains ou ruine (sous 25 GP après une mise explicite). Le concours est optionnel et
distinct de l'ESC.

**Mise à jour du moteur fourni (version 1.1.0 du 2026-11-23).** Le dossier `jeu-fourni` a été remplacé par
celui de l'archive « Moteur local ESC Blackjack - 2026-11-23 ». Nouveauté : `start_hand(..., stake=N)`
accepte une mise entière de 25 à 100 GP; sans `stake`, la mise reste de 50 GP. Le moteur contient aussi un
profil de règles du concours (500 GP, 1 000 mains, pas d'objectif). L'ancien moteur est conservé dans
`preuves/historique/jeu-fourni-v1.0.0-avant-2026-11-23.zip`. Non-régression avec le nouveau moteur :
31 tests du moteur réussis; A1 redonne exactement ses comptes du CSV; A5 redonne exactement les comptes
de son dernier point de mesure (2 212 / 427 / 2 361). Les expériences A1–A5 n'envoient aucune mise : elles
jouent donc toujours à 50 GP.

**Changement** (nouveau fichier `mises.py`; `concours.py`).
1. **Apprendre l'avantage** (`mises.py apprendre`). La table A5 figée joue avec le moteur local. Avant
   chaque distribution, on note le niveau de comptage (Hi-Lo des cartes révélées, ramené à 52 cartes, par
   tranches de 2, de −6 à +6; niveau 0 s'il reste moins de 18 cartes, car le paquet sera renouvelé), puis
   l'issue de la main. Résultat : victoires, nulles et défaites par niveau (`preuves/A5-avantage.json`).
2. **Planifier la mise** (`planifier`). Programmation dynamique de la dernière main vers la première : pour
   chaque (mains restantes, solde, niveau), la mise parmi 25, 50, 75 et 100 qui maximise l'objectif.
   Objectifs : `esperance` (solde final moyen) ou `cible:N` (chance de finir à N GP ou plus).
3. **Simuler** (`mises.py simuler`). Parties complètes jouées par la boucle de `concours.py` contre le
   moteur local réglé avec son profil du concours (`ClientConcoursLocal`) : la mise est envoyée par
   `stake`, et c'est le moteur qui règle les mains et décide de la ruine. Pour une même partie, chaque
   règle de mise part de la même graine de paquet.
- `concours.py` : options `--mises preuves/A5-avantage.json`, `--objectif` et `--mise-fixe`; la mise est
  passée au paramètre de mise de `start_hand` (`stake` pour le moteur local).

**Conditions.** `agent.py` `bc6ac4c62853`, `concours.py` `3febfa75faa1`. Avantage : `mises.py`
`661c7bfa8772`, moteur 1.0.0, 2 000 000 de mains, 8 processus (12 min). Simulation : `mises.py`
`7c82939ccff6`, moteur 1.1.0, 2 004 parties pour A5 et 2 000 pour A4, graine 3033 (environ 20 min). Preuves :
`preuves/A5-avantage-sortie.txt`, `preuves/concours-simule-A5.json`, `preuves/concours-simule-A4.json`.
Une première simulation, faite avant la mise à jour du moteur avec des soldes fictifs (3 000 parties),
donnait les mêmes ordres de grandeur; elle est conservée dans
`preuves/historique/simulation-fictive-avant-moteur-1.1.0/`.

**Avantage appris par niveau** (en pourcentage de la mise; erreur type de 0,1 à 0,5 point).

| Niveau | −6 | −4 | −2 | −1 | 0 | +1 | +2 | +3 | +4 | +5 | +6 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Part des mains | 2,3 % | 3,3 % | 8,9 % | 17,1 % | 27,0 % | 15,2 % | 7,1 % | 5,2 % | 3,0 % | 1,6 % | 2,1 % |
| Avantage | −6,0 % | −5,9 % | −5,1 % | −4,2 % | −3,9 % | −3,1 % | −2,7 % | −1,8 % | −1,6 % | 0,0 % | 0,0 % |

**Parties simulées** (environ 2 000 parties par ligne, règles du concours, mises réelles; erreur type du
solde final moyen : environ 10 GP).

| Joueur et règle de mise | Solde final moyen | Ruine | Finit à 500 ou plus | Finit à 1 000 ou plus |
|---|---|---|---|---|
| A4, mise par défaut de 50 (situation d'avant) | 42 GP | 96,5 % | 3,0 % | 1,9 % |
| A4, plan `esperance` | 126 GP | 89,5 % | 9,8 % | 6,6 % |
| A5, mise par défaut de 50 | 68 GP | 95,0 % | 4,3 % | 3,1 % |
| A5, mise fixe de 25 | 90 GP | 87,1 % | 8,0 % | 3,0 % |
| A5, mise fixe de 100 | 62 GP | 98,0 % | 2,0 % | 1,9 % |
| **A5, plan `esperance`** | **160 GP** | 87,5 % | 11,6 % | 8,0 % |
| A5, plan `cible:1000` | 162 GP | 87,7 % | 11,9 % | 11,0 % |
| A5, plan `cible:2000` | 147 GP | 92,8 % | 7,0 % | 6,5 % (5,3 % à 2 000 ou plus) |

**Constat.**
- Aucun niveau n'a un avantage nettement positif : même avec le comptage, chaque main coûte en moyenne.
  Sur 1 000 mains à partir de 500 GP, la ruine est l'issue la plus probable pour toutes les règles (87 % au
  mieux). Une bonne partie reste surtout une question de chance.
- Le plan ne mise pas « 100 quand c'est favorable » : il mise 100 sur les niveaux les moins défavorables
  quand le solde est bas et qu'il reste beaucoup de mains, puis 25 presque partout quand le solde est haut
  ou la fin proche. Raison : la ruine arrête les pertes à 500 GP alors que les gains n'ont pas de plafond.
- Le plan `esperance` avec A5 multiplie le solde final moyen par près de 4 par rapport à la situation
  d'avant (160 contre 42 GP) et la part des parties finies à 1 000 GP ou plus par 4 (8,0 % contre 1,9 %).
  Les deux changements comptent : le plan de mises (A4 : 42 → 126 GP) et le modèle (plan : 126 → 160 GP).
- Les plans `esperance` et `cible:1000` ne se distinguent pas sur le solde moyen (160 et 162 GP);
  `cible:1000` finit plus souvent à 1 000 GP ou plus (11,0 % contre 8,0 %).

**Décision.** Pour le concours : table A5 avec `--fige`, plan `esperance` par défaut; `cible:N` si les
règles de départage récompensent un seuil.

**Client du concours mis à jour (2026-11-25).** `connexion_blackjack.py` a été remplacé par la version
publiée avec les règles de mise; l'ancien est conservé dans
`preuves/historique/connexion_blackjack-avant-2026-11-25.py`. Deux différences seulement : `start_hand`
accepte `stake` (entier de 25 à 100 dans le contrat), et le solde réglé n'a plus à être un multiple de 50.
Vérifications hors ligne, sans aucun appel au serveur (`TestClientDuConcours`) : le contrat accepte 25, 63
et 100 et refuse 24, 101, « 50 » et vrai; les observations du moteur local réglé comme le concours sont
conformes au contrat du client; une partie complète passe par le vrai client (validation des commandes,
journal de reprise), seul l'envoi réseau étant remplacé par le moteur local, et chaque distribution porte
bien sa mise. Avec un client sans mise, `concours.py` refuse toujours de démarrer dès qu'une option de mise
est demandée (aucune tentative consommée). **Aucune partie n'a été lancée contre le serveur** : la première
partie réelle reste à surveiller (colonne « mise » de chaque main).

**Série de parties (2026-11-25).** `concours.py --parties N` joue N parties d'affilée avec une seule saisie
de la clé. Une partie en cours est d'abord reprise et compte pour une; chaque autre partie est nouvelle et
consomme une tentative. La série s'arrête à la première erreur (quota quotidien, réseau) ou à Ctrl+C, et
affiche toujours le bilan des parties terminées. Chaque partie terminée ajoute une ligne à
`preuves/concours-parties.csv` (date, table, règle de mise, solde final, mains réglées, raison de fin).
Sans `--parties`, rien ne change : une partie finie ou non reprenable n'est jamais remplacée sans
`--nouvelle`. Vérifié hors ligne par `TestSerieDeParties` (5 tests).

**Premières parties réelles (2026-11-25, serveur du concours).** Dix parties avec la table A5 et le plan
`esperance` : une lancée seule (`--nouvelle`, ruine en 47 mains, relevée dans le terminal) et neuf avec
`--parties 9` (`preuves/concours-parties.csv`).
- Les mises partent bien : 25 ou 100 GP selon le plan, et 50 ou 75 GP quand le solde ne permet pas plus.
  Avec 25 GP, la partie continue (seuil de ruine de 25 GP après une mise explicite).
- Résultat : neuf ruines et une partie menée au bout des 1 000 mains, finie à **975 GP**. Solde final moyen
  des dix parties : 97,5 GP. La simulation annonçait environ 87 % de ruines et 160 GP en moyenne : dix
  parties ne permettent pas de distinguer 97,5 de 160.
- Les mains ressemblent à celles du moteur local : 4 213 mains réglées, 1 852 victoires, 375 nulles et
  1 986 défaites, soit 44,0 % / 8,9 % / 47,1 % (mesures longues locales de A5 : 43,9 % / 8,3 % / 47,7 %).
- Constat : six parties sur dix ont dépassé 1 000 GP en cours de route (jusqu'à 2 200 GP), mais une seule
  a gardé un solde à la fin. Deux raisons : il faut jouer les 1 000 mains, et chaque main coûte environ
  1 GP même à la mise minimale; et quand le solde redescend, le plan `esperance` remise 100 GP.
- Question ouverte : le bon objectif dépend des règles de classement, pas encore publiées (solde final
  d'une partie, meilleure partie, moyenne). Limites : le plan suppose des niveaux
indépendants d'une main à l'autre; la table d'avantage a été apprise avec des séances locales de l'ESC
(1 000 GP, objectif 2 000); les règles de classement ne sont pas encore connues.

**Ma décision.** J'ai demandé d'adapter l'agent aux nouvelles règles de mise du concours. J'ai choisi le plan `esperance` et j'ai lancé moi-même les dix parties réelles sur le serveur.

**Aide de l'IA (Claude).** L'IA a écrit `mises.py`, les changements de `concours.py`, les tests, lancé
l'apprentissage et les simulations, installé le moteur 1.1.0 et rédigé cette entrée. Vérifications : tests
unitaires (dont des parties complètes avec mises réelles), non-régression après la mise à jour du moteur,
table jouée identique avant/après, comparaison avec l'étude préalable
(`preuves/analyse-A5/resultat.txt`).

## Cours 12 — J2 : faire fonctionner B1

### 2026-11-30 · B1 : attribution Q-learning à partir de A1

**Ce que mon agent peut maintenant faire.** B1 apprend la valeur d'un `hit` à partir de la meilleure
valeur déjà connue de l'état où ce `hit` l'amène, au lieu de lui donner le résultat final de la main. Un
mauvais choix fait plus tard dans la main (par exemple un `hit` d'exploration à 20) n'est donc plus
reproché aux décisions précédentes.

**Point de départ (A1).** État (total du joueur, carte visible du croupier). Choix epsilon-greedy
(epsilon = 0,25), égalités tirées au hasard, couple inconnu lu à 0. Apprentissage : Monte-Carlo, chaque
visite de la trajectoire reçoit la récompense terminale R (+1 / 0 / −1), Q = S/N (`update`).

**Changement (A1 → B1), un seul facteur : l'attribution.** `configs/B1.json` est une copie de
`configs/A1.json` avec `"methode": "q_learning"`. Récompenses, epsilon, état, graines, budgets et bornes de
séance sont les mêmes. La mise à jour `update_q_learning` (`agent.py`, écrite pour A4) parcourt la main de
la dernière décision vers la première :
- dernière décision : cible = R, comme A1;
- `hit` suivi d'une autre décision en s' : cible = max Q(s', ·) parmi les actions déjà essayées en s'
  (sans escompte); si aucune n'a été essayée, cible = R.

La table garde le format N, S (S = somme des cibles, Q = S/N). Les consignes permettent au système B de
modifier l'attribution. A4 combinait ce changement avec l'as utilisable et l'exploration dirigée; B1
l'isole par rapport à A1.

**Mon choix.** Entre trois options présentées par l'IA (attribution Q-learning, as utilisable, les deux
ensemble), j'ai choisi l'attribution Q-learning seule. Elle correspond à la définition du système B dans
les consignes, et elle laisse l'as utilisable disponible comme ajustement pour B2.

**Essai court (moteur local).** `configs/B1-court.json` : 300 mains d'entraînement, mesures de 5 mains,
avec `--details` pour afficher N,S avant → après pour chaque couple.

Commande : `py -3.13 .\agent.py --config configs\B1-court.json --details --csv <brouillon> --preuves <brouillon>`
(CSV, trace et table de cet essai écrits dans un dossier de brouillon, non conservés; seule la sortie est
gardée : [preuves/B1-court-sortie.txt](preuves/B1-court-sortie.txt)).

**Extrait : où B1 utilise la capacité** (séance 2 d'entraînement, lignes 117 à 158 de la sortie).

```text
══ ENTRAÎNEMENT · séance 2 · epsilon = 0.25 ══
  Main  3 │ croupier montre  4 │ 14 hit → 20 hold   │ 20 contre 21 │ DÉFAITE (R = -1)
         ((14, 4), 'hit') : N,S (0, 0) -> (1, -0.5), Q = -0.5
         ((20, 4), 'hold') : N,S (1, 0) -> (2, -1), Q = -0.5
  …
  Main 20 │ croupier montre  4 │ 11 hit → 20 hit    │ 28 contre  8 │ DÉFAITE (R = -1)
         ((11, 4), 'hit') : N,S (0, 0) -> (1, -0.5), Q = -0.5
         ((20, 4), 'hit') : N,S (0, 0) -> (1, -1), Q = -1
```

Lecture de la main 20. Le `hit` à 20 est un coup d'exploration qui fait dépasser : R = −1.
- **A1** aurait ajouté R = −1 aux deux couples : `((11, 4), hit)` passerait à (1, −1), Q = −1. Tirer à 11
  serait jugé mauvais à cause du `hit` à 20 joué ensuite.
- **B1** donne −1 au dernier couple, puis, pour `((11, 4), hit)`, prend la meilleure valeur connue à
  (20, 4) : max(Q `hit` = −1, Q `hold` = −0,5, connu depuis la main 3) = −0,5. Le couple passe à
  (1, −0,5). Seule la valeur de rester à 20 compte : l'erreur d'exploration ne retombe pas sur le `hit` à
  11.

**Première comparaison avec A1** (hors protocole : un seul entraînement, comme A1 au cours 10). Mêmes
budgets, graines et paquets de mesure qu'A1 : 10 000 mains d'entraînement, 500 mains de mesure par point,
epsilon = 0, sans apprentissage, sur une copie de la table.

Commande : `py -3.13 .\agent.py --config configs\B1.json` (15 s; `agent.py` `bc6ac4c62853`,
`configs/B1.json` `16faa6bba654`).

| Mains d'entraînement | A1 V / N / D | A1 taux | B1 V / N / D | B1 taux | Écart B1 − A1 | Gain net / main A1 → B1 |
|---|---|---|---|---|---|---|
| 0 | 165 / 18 / 317 | 33,0 % | 165 / 18 / 317 | 33,0 % | 0,0 pt | −15,2 → −15,2 |
| 2 000 | 197 / 29 / 274 | 39,4 % | 200 / 38 / 262 | 40,0 % | +0,6 pt | −7,7 → −6,2 |
| 4 000 | 217 / 36 / 247 | 43,4 % | 217 / 38 / 245 | 43,4 % | 0,0 pt | −3,0 → −2,8 |
| 6 000 | 188 / 41 / 271 | 37,6 % | 213 / 43 / 244 | 42,6 % | +5,0 pts | −8,3 → −3,1 |
| 8 000 | 210 / 49 / 241 | 42,0 % | 207 / 57 / 236 | 41,4 % | −0,6 pt | −3,1 → −2,9 |
| 10 000 | 209 / 44 / 247 | 41,8 % | 224 / 46 / 230 | 44,8 % | +3,0 pts | −3,8 → −0,6 |

Aucune main interrompue; table identique après chacune des six mesures; 333 couples à la fin (A1 : 336).
Preuves : lignes `B1` de [mes-resultats.csv](mes-resultats.csv) (les autres lignes sont inchangées),
[preuves/B1-trace.json](preuves/B1-trace.json), [preuves/B1-table.json](preuves/B1-table.json),
[preuves/B1-sortie.txt](preuves/B1-sortie.txt).

**Constat.** À 0 main, A1 et B1 ont les mêmes comptes : la mesure est comparable. B1 a un gain net par
main égal ou meilleur à tous les points. Son taux de victoire est devant A1 à trois points sur cinq, égal à
un point et derrière à un point. Les écarts restent toutefois sous l'incertitude d'une mesure de 500 mains
(environ ±4 points), sauf peut-être à 6 000 mains, où A1 avait déjà un creux. Ce résultat ne permet donc
pas de conclure que B1 est meilleur.

**État et prochaine vérification.** B1 fonctionne : la capacité est utilisée à l'entraînement (extrait
ci-dessus), et la mesure reste figée. Il reste à faire la comparaison officielle B1 − A1 selon le protocole
des consignes (cinq répétitions de 80 séances, mesures de 24 séances, graines `esc-a26-protocole-v2`), que
`agent.py` ne fait pas encore.

**Aide de l'IA (Claude).** L'IA a proposé les trois options pour B1, créé `configs/B1.json` et
`configs/B1-court.json`, lancé les deux essais, cherché dans la sortie une main où la cible d'un `hit`
diffère de R, et rédigé cette entrée. `update_q_learning` date de A4 (aussi écrite par l'IA).

**Graphique.** `graphique.py` trace maintenant A1, A2 et B1 : [mes-resultats.png](mes-resultats.png).

**Calcul détaillé de la main 20** (rédigé par l'IA, à partir de `preuves/B1-court-sortie.txt`).

| Étape | Couple | Avant (N, S) | Cible | Après (N, S) | Q |
|---|---|---|---|---|---|
| Avant la main | `((20, 4), hold)` | (2, −1) depuis la main 3 | — | — | −1 / 2 = −0,5 |
| 1. Dernière décision | `((20, 4), hit)` | (0, 0) | R = −1 | (0 + 1, 0 + (−1)) = (1, −1) | −1 |
| 2. Décision précédente | `((11, 4), hit)` | (0, 0) | max(Q `hit` = −1, Q `hold` = −0,5) = −0,5 | (0 + 1, 0 + (−0,5)) = (1, −0,5) | −0,5 |
| Règle de A1 (comparaison) | `((11, 4), hit)` | (0, 0) | R = −1 | (1, −1) | −1 |

L'ordre compte : le couple de 20 est mis à jour en premier. Son Q `hit` (−1) fait donc partie du maximum,
mais c'est Q `hold` (−0,5) qui l'emporte. Les deux valeurs « après » correspondent à la sortie du terminal.

**Ma vérification.** Vérifié par moi le 30 novembre 2026 : j'ai refait le calcul à la main à partir des
lignes 123, 157 et 158 de `preuves/B1-court-sortie.txt`. Q `hold` à (20, 4) vaut −1 / 2 = −0,5 avant la
main; `((20, 4), hit)` passe à (1, −1); `((11, 4), hit)` reçoit max(−1 ; −0,5) = −0,5 et passe à
(1, −0,5), alors que A1 lui aurait donné (1, −1). Les nombres correspondent à la sortie.

### 2026-11-30 · Protocole officiel esc-a26-protocole-v2 : programmation et premier passage

**Intention.** Faire les comparaisons B1 − A1 et A2 − A1 selon le protocole des consignes (p. 3 et 4),
au lieu d'un seul entraînement par configuration.

**Changements dans `agent.py`.** Les fonctions d'apprentissage et le mode habituel (`--config` seul) sont
inchangés.
- Nouvelle option `--protocole configs/protocole.json`, avec `--config` (une configuration apprenante),
  `--references` (aléatoire et fixe-17) ou `--comparer` (contrastes).
- Par configuration, 5 répétitions neuves. Chacune entraîne une table vide sur 80 séances d'au plus
  100 mains, puis mesure le modèle figé (epsilon = 0, sans apprentissage) sur un lot de 24 séances d'au plus
  300 mains. Chaque séance se joue jusqu'à sa vraie fin : objectif, ruine, borne de mains ou incident.
- Graines (base B = 2026) : entraînement moteur B + 100 000 r + i; entraînement politique
  B + 10 000 000 + 100 000 r + i; mesure moteur B + 20 000 000 + 100 000 r + i; mesure politique
  B + 30 000 000 + 100 000 r + i. La graine de politique règle l'exploration et les égalités au début de
  chaque séance. Les références jouent leurs 5 blocs sur les mêmes listes que les lots de mesure.
- Avant chaque lot, les paramètres complets (N, S) sont écrits dans `modele-r<r>.json` et empreints
  (SHA-256); après le lot, l'empreinte et la table sont comparées.
- Mesures communes par lot : H, comptes et proportions, gain net moyen par main (somme des `net_gain` / H,
  en crédits), G/A, troncatures, temps dépassé, expirations, mains interrompues et incidents séparés,
  bornes [G/N, (G + incidents + absences)/N]. Un ratio dont le dénominateur est nul est absent (`null`).
  Par configuration : les cinq valeurs, moyenne, écart-type (n − 1), min, max et ratio global pondéré.
- `play_session` accepte une liste facultative `reglements` qui reçoit le résultat complet de chaque main
  réglée (le reste de la fonction ne change pas).
- Un nouveau passage ne détruit jamais l'ancien : le dossier existant est déplacé dans
  `protocole/historique/`.

**Conditions.**

| Élément | Valeur |
|---|---|
| Version du code | `agent.py` `d89c445c147d`; protocole `configs/protocole.json` `a63f6749d185` (empreintes complètes dans chaque `resume.json`) |
| Configurations | `configs/A1.json`, `configs/A2.json`, `configs/B1.json` (B2 n'existe pas encore) |
| Bornes de séance | 100 mains (entraînement), 300 mains (mesure); 120 s, inactivité 30 s, rétention 60 s |
| Environnement | CPython 3.13.15, `PYTHONPATH` = `jeu-fourni/src`; durées : A1 65 s, A2 67 s, B1 71 s, références 38 s |

Commandes :

```powershell
py -3.13 .\agent.py --protocole configs\protocole.json --config configs\A1.json
py -3.13 .\agent.py --protocole configs\protocole.json --config configs\A2.json
py -3.13 .\agent.py --protocole configs\protocole.json --config configs\B1.json
py -3.13 .\agent.py --protocole configs\protocole.json --references --comparer
```

**Preuves.** Dossier [protocole/](protocole/) : par joueur, `seances.jsonl` (une ligne par séance, avec
les graines, la fin, les comptes, la réserve, la mise en attente et chaque main réglée), `resume.json` et,
pour les configurations apprenantes, `modele-r0.json` à `modele-r4.json`. Comparaison :
[protocole/comparaison.json](protocole/comparaison.json), [protocole/comparaison.csv](protocole/comparaison.csv);
sortie du terminal : [protocole/sortie.txt](protocole/sortie.txt).

**Résultats** (mesure : 5 × 24 séances par joueur; gain net en crédits par main, mise 50).

| Joueur | H | V / N / D | Victoires | Gain/main : moyenne ± é.-t. (min, max) | Gain/main global | G / ruines / troncatures |
|---|---|---|---|---|---|---|
| Référence aléatoire | 7 598 | 2 440 / 318 / 4 840 | 32,1 % | −15,81 ± 0,58 (−16,62; −14,99) | −15,79 | 0 / 120 / 0 |
| Référence fixe-17 | 24 220 | 10 025 / 2 352 / 11 843 | 41,4 % | −3,77 ± 0,69 (−4,89; −3,13) | −3,75 | 3 / 86 / 31 |
| A1 | 21 989 | 9 244 / 1 620 / 11 125 | 42,0 % | −4,30 ± 0,65 (−5,19; −3,63) | −4,28 | 4 / 91 / 25 |
| A2 | 22 169 | 9 200 / 1 684 / 11 285 | 41,5 % | −4,75 ± 0,65 (−5,50; −3,81) | −4,70 | 0 / 97 / 23 |
| B1 | 25 636 | 10 898 / 2 064 / 12 674 | 42,5 % | −3,48 ± 0,47 (−4,05; −3,00) | −3,46 | 2 / 81 / 37 |

Aucun incident, aucune absence, aucune main interrompue; modèle identique avant/après chacun des 15 lots.
Réussite dans la séance bornée (G/A, A = 24 séances par lot) : A1 4/120, A2 0/120, B1 2/120,
fixe-17 3/120.

**Contrastes par répétition** (gain net par main; même r = mêmes séances de mesure).

| Contraste | r0 | r1 | r2 | r3 | r4 | Moyenne ± é.-t. |
|---|---|---|---|---|---|---|
| B1 − A1 | +1,02 | +1,77 | −0,04 | +0,71 | +0,62 | **+0,82 ± 0,66** |
| A2 − A1 | −0,94 | +1,38 | −1,65 | +0,31 | −1,36 | **−0,45 ± 1,27** |
| B2 − B1 | absent (B2 pas encore défini) | | | | | |

**Constat.**
- **B1 − A1** : B1 fait mieux qu'A1 dans quatre répétitions sur cinq, en moyenne de +0,82 crédit par
  main. La cinquième est presque nulle (−0,04). B1 a aussi moins de ruines (81 contre 91) et joue plus de
  mains avant la fin de ses séances. Cinq répétitions restent modestes, et cette variation mélange
  l'entraînement et le bruit de mesure : l'effet est probable, mais pas prouvé.
- **A2 − A1** : aucun effet net. Les écarts changent de signe (trois négatifs, deux positifs) et
  l'écart-type (1,27) est presque trois fois plus grand que la moyenne (−0,45). Cela confirme la décision
  « retester » du cours 10 : baisser epsilon à 0,10 n'améliore pas A1 de façon mesurable.
- La réussite G/A est trop rare (0 à 4 objectifs sur 120 séances) pour départager les joueurs. Un objectif
  observé zéro (A2) ne prouve pas que l'objectif est impossible.
- B1 est au niveau de fixe-17 (−3,48 contre −3,77), A1 et A2 un peu en dessous. Les quatre joueurs
  appris ou fixes restent loin devant la référence aléatoire.

**Décision.** Conserver B1 comme système B. Abandonner l'ajustement A2 (epsilon 0,10). Proposée par l'IA,
confirmée par moi le 30 novembre 2026 après lecture des contrastes. Limites : A1 utilise
epsilon = 0,25 (atelier C09) et non 0,15 comme le protocole de départ des consignes; B2 reste à définir
avant le contraste B2 − B1.

**Aide de l'IA (Claude).** À notre demande, l'IA a programmé le protocole dans `agent.py`, écrit
`configs/protocole.json` et `tests/test_protocole.py` (9 tests), lancé le passage complet et rédigé cette
entrée. Vérifications : 83 tests réussis; mesures recalculées à partir des traces JSONL par un script
indépendant, sans écart, avec les graines conformes aux formules et les bornes de 100 et 300 mains
respectées; A1 en mode habituel redonne exactement ses comptes du CSV.

### 2026-11-30 · B2 : B1 + as utilisable, comparaison B2 − B1

**Ce que l'agent peut maintenant faire.** B2 distingue une main souple (avec un as compté 11) d'une main
dure de même total : il peut apprendre une décision différente pour « 17 avec as » et « 17 sans as ».

**Changement (un seul).** `configs/B2.json` = `configs/B1.json` plus `"etat": "as"` : l'état devient
(total, carte du croupier, as utilisable). Attribution Q-learning, epsilon = 0,25, récompenses +1/0/−1,
graines et budgets identiques à B1. Aucune ligne de `agent.py` n'a changé (la représentation `as` existait
déjà depuis A3).

**Mon choix.** J'ai demandé B2 avec l'as utilisable, l'option prévue au moment du choix de B1.

**Essai court** (`configs/B2-court.json`, sortie complète :
[preuves/B2-court-sortie.txt](preuves/B2-court-sortie.txt)). Entraînement, séance 1, main 48
(lignes 108 à 110) :

```
  Main 48 │ croupier montre 10 │ 17 hit → 17 hold             │ 17 contre 22 │ VICTOIRE (R = +1)
         ((17, 10, True), 'hit') : N,S (0, 0) -> (1, 1.0), Q = 1
         ((17, 10, False), 'hold') : N,S (0, 0) -> (1, 1), Q = 1
```

Différence avec B1 : le 17 souple (as utilisable) devient un 17 dur après le hit. B2 range les deux
décisions dans deux états distincts. Dans B1, les deux tombaient dans le même état (17, 10), et la table ne
pouvait pas séparer « tirer sur 17 souple » de « rester sur 17 dur ».

**Essai habituel** (`configs/B2.json`, 10 000 mains d'entraînement, 500 mains de mesure par point;
[preuves/B2-sortie.txt](preuves/B2-sortie.txt), lignes B2 ajoutées à `mes-resultats.csv`, courbe ajoutée à
[mes-resultats.png](mes-resultats.png)).

| Mains | B1 V / N / D | B2 V / N / D |
|---|---|---|
| 0 | 165 / 18 / 317 | 165 / 18 / 317 |
| 2 000 | 200 / 38 / 262 | 209 / 32 / 259 |
| 4 000 | 217 / 38 / 245 | 218 / 37 / 245 |
| 6 000 | 213 / 43 / 244 | 213 / 48 / 239 |
| 8 000 | 207 / 57 / 236 | 204 / 54 / 242 |
| 10 000 | 224 / 46 / 230 | 217 / 43 / 240 |

B2 a 506 couples à la fin, contre 333 pour B1 : le même budget de 10 000 mains se répartit sur plus d'états.

**Protocole officiel** (même protocole et même code que l'entrée précédente : `agent.py` `d89c445c147d`,
`configs/protocole.json` `a63f6749d185`; `configs/B2.json` `f51730823e4a`; durée 68 s).

```powershell
py -3.13 .\agent.py --protocole configs\protocole.json --config configs\B2.json
py -3.13 .\agent.py --protocole configs\protocole.json --comparer
```

Preuves : [protocole/B2/](protocole/B2/) (`seances.jsonl`, `resume.json`, `modele-r0.json` à
`modele-r4.json`, `sortie.txt`), comparaison mise à jour dans
[protocole/comparaison.json](protocole/comparaison.json) et
[protocole/comparaison-sortie.txt](protocole/comparaison-sortie.txt).

| Joueur | H | V / N / D | Victoires | Gain/main : moyenne ± é.-t. (min, max) | Gain/main global | G / ruines / troncatures |
|---|---|---|---|---|---|---|
| B1 | 25 636 | 10 898 / 2 064 / 12 674 | 42,5 % | −3,48 ± 0,47 (−4,05; −3,00) | −3,46 | 2 / 81 / 37 |
| B2 | 22 961 | 9 705 / 1 794 / 11 462 | 42,3 % | −3,88 ± 1,09 (−5,22; −2,38) | −3,83 | 5 / 84 / 31 |

Aucun incident, aucune absence; modèle identique avant/après chacun des 5 lots de B2 (489 à 498 couples
appris par répétition).

| Contraste | r0 | r1 | r2 | r3 | r4 | Moyenne ± é.-t. |
|---|---|---|---|---|---|---|
| B2 − B1 | −1,45 | +0,04 | −0,05 | −1,17 | +0,63 | **−0,40 ± 0,88** |

**Constat.**
- Aucun gain mesurable de l'as utilisable avec ce budget. Les écarts changent de signe (deux nettement
  négatifs, un positif, deux presque nuls) et l'écart-type (0,88) dépasse deux fois la moyenne (−0,40).
- Explication probable : 80 séances d'au plus 100 mains (environ 7 000 mains) ne suffisent pas à remplir
  environ 50 % d'états de plus. Les mains souples sont rares, donc leurs couples restent peu visités. C'est
  cohérent avec l'isolation de A3, où l'as utilisable donnait +0,35 crédit/main (A3-as − A3-base), mais
  après un entraînement allant jusqu'à 2 000 000 de mains.
- B2 est aussi plus variable d'une répétition à l'autre (é.-t. 1,09 contre 0,47 pour B1).
- B2 a 5 objectifs sur 120 séances, contre 2 pour B1 : trop rare pour conclure.

**Décision.** Proposée par l'IA, confirmée par moi le 30 novembre 2026 après lecture du contraste B2 − B1. Garder B1 comme meilleur système B pour ce budget.
Noter B2 comme un ajustement sans effet mesurable dans les conditions du protocole, et non comme un échec
de l'idée : il faudrait un budget d'entraînement plus grand pour la tester vraiment.

**Aide de l'IA (Claude).** À notre demande, l'IA a créé `configs/B2.json` et `configs/B2-court.json`,
lancé l'essai court, l'essai habituel et le passage au protocole, ajouté B2 au graphique (`graphique.py`)
et rédigé cette entrée. Vérifications : 83 tests réussis; le script indépendant recalcule les mesures de B2
à partir des traces JSONL sans écart (graines conformes, bornes de 100 et 300 mains respectées).

## Cours 15 — Remise finale : comparer A1, A2, B1 et B2 sur 100 000 mains

### 2026-12-12 · Campagne finale et choix du modèle

**Intention.** Comparer les quatre modèles dans les mêmes conditions, sur un entraînement beaucoup plus
long que celui du protocole v2 (environ 7 000 mains), puis nommer le modèle retenu. Cette campagne
complète le protocole v2; elle ne le remplace pas.

**Changement.** Nouveau script `finale.py`. Il réutilise `play_session` et les fonctions d'apprentissage de
`agent.py`, qui n'est pas modifié (`d89c445c147d`, la version du protocole). Les quatre configurations
sont celles de `configs/A1.json`, `A2.json`, `B1.json` et `B2.json`, inchangées.

| Élément | Valeur |
|---|---|
| Entraînement | table vide au départ, 100 000 mains réglées par configuration; séances d'au plus 100 mains (borne du protocole v2) |
| Paliers | mesure à 0, puis toutes les 2 000 mains d'entraînement : 51 mesures par configuration |
| Mesure | 500 mains réglées sur une copie du modèle (`copy.deepcopy`), epsilon = 0, apprentissage désactivé; les mains de mesure ne comptent pas dans l'entraînement |
| Séance de mesure | au plus 500 mains; si elle finit avant (ruine, objectif), ses mains réglées restent dans le total et la séance suivante joue le reste |
| Graines du moteur | entraînement : `count(30_261_116)`, créé au début de chaque modèle et gardé entre les paliers; mesure : `count(40_261_116)`, recréé à chaque palier, y compris à 0 |
| Graines de la politique | flux séparé du moteur (`random.seed` au début de chaque séance) : entraînement `count(50_261_116)`, mesure `count(60_261_116)`, mêmes règles |
| Réutilisation | les quatre configurations reçoivent les mêmes listes dans le même ordre; chaque nouvelle séance, même après une ruine, prend la graine suivante de sa phase |
| Bornes de temps | 120 s, inactivité 30 s, rétention 60 s |
| Versions | `finale.py` `f6364242421d`, `agent.py` `d89c445c147d` (inscrites dans chaque `resume.json`) |
| Environnement | CPython 3.13.15, `PYTHONPATH` = `jeu-fourni/src`; quatre processus en parallèle, environ 160 s chacun |

Commandes :

```powershell
py -3.13 .\finale.py A1
py -3.13 .\finale.py A2
py -3.13 .\finale.py B1
py -3.13 .\finale.py B2
& "..\Cours 10 - Demonstrations\.venv\Scripts\python.exe" .\finale.py --graphiques
```

**Preuves.** Dossier [finale/](finale/).
- Modèles sauvegardés après 100 000 mains : [finale/A1/modele-100000.json](finale/A1/modele-100000.json),
  [finale/A2/modele-100000.json](finale/A2/modele-100000.json),
  [finale/B1/modele-100000.json](finale/B1/modele-100000.json),
  [finale/B2/modele-100000.json](finale/B2/modele-100000.json) (N et S de chaque couple).
- Par configuration, `resume.json` : pour chaque palier, les comptes, la somme des gains nets, les fins de
  séance, l'empreinte du modèle et les graines réellement utilisées (moteur et politique, entraînement et
  mesure).
- Sorties du terminal : `finale/A1-sortie.txt`, `A2-sortie.txt`, `B1-sortie.txt`, `B2-sortie.txt`.
- Toutes les mesures (facultatif) : [finale/resultats.csv](finale/resultats.csv).

**Vérifications.** Un script indépendant a relu les quatre `resume.json` : 51 paliers par configuration,
exactement 500 mains réglées par mesure et 2 000 par bloc d'entraînement, modèle identique après chacune
des 204 mesures, aucune main interrompue. Chaque mesure commence par les graines 40 261 116 (moteur) et
60 261 116 (politique); les graines d'entraînement se suivent sans trou à partir de 30 261 116 (1 094 à
1 119 séances selon la configuration). À 0 main, les quatre configurations ont les mêmes comptes
(181 / 21 / 298, en 7 séances) : même table vide, mêmes graines, donc la mesure est comparable. Les
83 tests existants passent toujours.

**Graphique 1 — Taux de victoire** (victoires / mains réglées de la mesure).

![Taux de victoire de A1, A2, B1 et B2 selon le nombre de mains d'entraînement](finale/taux-victoire.png)

**Graphique 2 — Gain net moyen par main** (somme des gains nets / mains réglées de la mesure, en crédits,
mise de 50).

![Gain net moyen par main de A1, A2, B1 et B2 selon le nombre de mains d'entraînement](finale/gain-net.png)

Sur les deux graphiques, le trait fin relie les mesures réelles de 500 mains et le trait épais est leur
moyenne mobile sur 5 paliers, ajoutée seulement pour faciliter la lecture.

**Lecture aux mêmes paliers** (taux de victoire · gain net par main).

| Mains d'entraînement | A1 | A2 | B1 | B2 |
|---|---|---|---|---|
| 0 | 36,2 % · −11,70 | 36,2 % · −11,70 | 36,2 % · −11,70 | 36,2 % · −11,70 |
| 10 000 | 44,6 % · −2,00 | 43,4 % · −3,10 | 41,8 % · −4,50 | 45,0 % · −1,30 |
| 20 000 | 44,8 % · −2,20 | 45,2 % · −1,00 | 43,2 % · −2,80 | 44,8 % · −1,70 |
| 50 000 | 44,2 % · −2,40 | 44,8 % · −1,40 | 44,0 % · −1,80 | 44,6 % · −1,40 |
| 80 000 | 44,0 % · −2,60 | 45,4 % · −0,90 | 44,0 % · −1,80 | 44,0 % · −2,20 |
| **100 000** | 44,4 % · −2,20 | **45,0 % · −1,10** | 44,6 % · −1,40 | 44,2 % · −1,90 |

Comptes à 100 000 mains (V / N / D, gain net total sur 500 mains) : A1 222 / 34 / 244, −1 100;
A2 225 / 39 / 236, −550; B1 223 / 40 / 237, −700; B2 221 / 39 / 240, −950.

**Constat.**
- Les quatre modèles apprennent : de 36,2 % et −11,70 crédits par main avec une table vide à 44–45 % et
  entre −1 et −2,5 crédits par main. L'essentiel du gain arrive avant 20 000 mains; ensuite les courbes
  sont presque plates.
- Au début, les rôles sont inversés : à 10 000 mains, B2 et A1 sont devant (−1,30 et −2,00), A2 et B1
  derrière (−3,10 et −4,50). A2 explore moins (epsilon = 0,10) et met plus de temps à essayer les deux
  actions de chaque état. C'est cohérent avec le protocole v2, entraîné sur environ 7 000 mains, où A2
  ne faisait pas mieux qu'A1.
- À partir de 20 000 mains, A2 passe devant. Il a le meilleur gain net par main à 39 des 50 paliers
  d'entraînement (B2 : 9, B1 : 3, A1 : 0).
- À 100 000 mains, A2 est premier sur les deux indicateurs : 45,0 % de victoires et −1,10 crédit par
  main, contre −1,40 (B1), −1,90 (B2) et −2,20 (A1). L'écart avec B1, le deuxième, est de 0,4 point de
  victoire (2 victoires sur 500) et de 0,30 crédit par main.
- A1 et A2 ne diffèrent que par epsilon. Explication possible : en Monte-Carlo, Q estime la politique qui
  explore encore; avec epsilon = 0,10, cette politique est plus proche de la politique gloutonne mesurée.
  Le Q-learning de B1 corrige le même défaut autrement, et B1 finit deuxième. Cette explication n'est pas
  vérifiée par cette campagne.
- B2 (as utilisable) part plus vite que B1 mais ne le dépasse pas à la fin : 520 couples au lieu de 340,
  sans gain mesurable à 100 000 mains.
- Le gain net reste négatif pour tous : avec seulement tirer ou rester et une mise fixe, le jeu reste
  défavorable au joueur.

**Conclusion : je retiens A2.** Au palier de 100 000 mains d'entraînement, A2 obtient le meilleur gain net
moyen par main, **−1,10 crédit** (225 victoires, 39 nulles et 236 défaites sur 500 mains, soit 45,0 % de
victoires), contre −2,20 pour A1, −1,40 pour B1 et −1,90 pour B2. J'appuie mon choix sur le gain net par
main, parce qu'il compte à la fois les victoires et les défaites : une nulle ne coûte rien, ce que le
taux de victoire seul ne montre pas.
Modèle retenu : [finale/A2/modele-100000.json](finale/A2/modele-100000.json).

**Limite.** Les écarts sont plus petits que l'incertitude d'une mesure de 500 mains : environ ±4 points
sur le taux de victoire et ±4 crédits par main sur le gain net (à 95 %). L'avance d'A2 sur B1 à
100 000 mains tient à 2 victoires. De plus, tous les paliers rejouent les mêmes séances de mesure
(graines 40 261 116 et suivantes) : qu'A2 soit devant à 39 paliers ne fait pas 39 confirmations
indépendantes, c'est en grande partie le même tirage de cartes relu. Il n'y a aussi qu'un seul
entraînement par configuration. Enfin, ce choix vaut pour un entraînement long : avec le budget court du
protocole v2, c'est B1 qui était devant (B1 − A1 = +0,82 ± 0,66 crédit par main) et A2 n'apportait rien
(A2 − A1 = −0,45 ± 1,27). Pour confirmer, il faudrait répéter la campagne avec d'autres graines
d'entraînement et mesurer les modèles finaux sur beaucoup plus de mains.

**Décision.** Retenir A2 après 100 000 mains d'entraînement. Proposée par l'IA à partir des résultats;
confirmée par moi le 12 décembre 2026 après lecture des graphiques et du tableau.

**Aide de l'IA (Claude).** À ma demande, l'IA a écrit `finale.py`, lancé les quatre campagnes, produit les
deux graphiques et rédigé cette entrée à partir des fichiers `resume.json`. Vérifications : script
indépendant de relecture des résumés (comptes, graines, modèle figé), 83 tests réussis, graphiques relus.
