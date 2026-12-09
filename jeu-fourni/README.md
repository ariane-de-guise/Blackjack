# Utiliser le moteur local Blackjack

Mise à jour du 23 novembre 2026. Extrais le dossier `jeu-fourni` à la racine de ton projet pour actualiser le moteur. Si tu as des fichiers personnels dans ce dossier, garde-en une copie avant la mise à jour. Tes appels existants misent toujours 50 GP. L’argument `stake` permet de choisir une mise entière de 25 à 100 GP avant de distribuer une main, dans la limite de ta réserve.

Le moteur fourni gère les cartes, les règles, les actions légales et les résultats. Le joueur, son apprentissage, ses récompenses, ses expériences et ses propres tests restent à programmer. Le parcours de travail est regroupé dans le [guide central](https://cstjean.moodle.decclic.qc.ca/mod/page/view.php?id=113020).

## 1. Travailler depuis la racine du projet

Ouvrir PowerShell dans le dossier qui contient `jeu-fourni`, puis vérifier Python 3.13 et préparer l’import :

```powershell
py -3.13 -c "import sys; print(sys.version); print(sys.executable)"
$env:PYTHONPATH = (Resolve-Path .\jeu-fourni\src).Path
py -3.13 -c "from blackjack import LocalClient, Limits; print('Moteur accessible')"
```

Le jeu cible CPython 3.13 Windows x64; les vérifications locales utilisent 3.13.16. La bibliothèque standard suffit. Le guide explique le repli avec un exécutable explicite si le lanceur `py` ne trouve pas cette version. Refaire la préparation de `PYTHONPATH` dans chaque nouveau terminal.

## 2. Vérifier une commande fournie

```powershell
py -3.13 .\jeu-fourni\examples\cycle_commandes.py `
  --max-hands 1 --max-seconds 60 `
  --idle-seconds 30 --retention-seconds 60 `
  --actions hold
```

La sortie est une observation JSON avec le résultat d’une main. Un naturel peut régler la main dès la distribution. Ce lancement impose une action : il vérifie l’accès au moteur, sans construire Fixed-17 ni entraîner un joueur. Les quatre bornes de cet essai sont distinctes du protocole final décrit dans le guide.

## 3. Retrouver les opérations et les règles

`from blackjack import LocalClient, Limits` donne accès au moteur en mémoire, sur le poste. Créer le client avec les quatre limites explicites. Les cinq méthodes sont `create_session`, `start_hand`, `act`, `observe` et `close_session`; leurs signatures, les champs et les reprises sont dans le [contrat local](docs/INTERFACE.md). Les [règles](docs/REGLES.md) décrivent le règlement et les fins de séance.

Seules les observations publiques sont des entrées autorisées de l’agent. Carte cachée avant révélation, paquet restant, ordre du paquet, graine, état aléatoire et champs privés sont exclus.

## 4. Distinguer les tests fournis des tests du joueur

Depuis la même racine, avec `PYTHONPATH` déjà préparé :

```powershell
py -3.13 -m unittest discover -s .\jeu-fourni\tests -p test_engine.py -v
```

Cette suite vérifie le moteur fourni. Conçois et exécute aussi les tests de ton joueur, de tes trajectoires, de tes calculs et du gel de tes modèles.
