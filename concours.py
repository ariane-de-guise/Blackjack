"""Concours Blackjack (optionnel) : faire jouer une table déjà apprise sur le serveur.

On réutilise les fonctions de agent.py (state, machineLearning, update) et on charge une table
sauvegardée par l'expérience A1 ou A2. Au concours : epsilon = 0 (aucune exploration, chaque
main coûte des GP). Par défaut l'agent continue d'apprendre : après chaque main réglée, la
trajectoire reçoit sa récompense et ces visites sont AJOUTÉES au fichier de la table (jamais
écrasé; une copie est archivée dans historique/ au début de la run). --fige désactive
l'apprentissage. Ce script n'appelle jamais close_session (arrêt définitif d'une run).

Mise (règles du concours mises à jour : 25 à 100 GP par main). Sans option, aucune mise n'est
envoyée (mise par défaut de 50). --mise-fixe N envoie toujours N. --mises FICHIER envoie la mise du
plan calculé par mises.py à partir de la table d'avantage apprise (--objectif esperance ou cible:N).
Le moteur local (depuis sa version du 2026-11-23) reçoit la mise par start_hand(..., stake=N).
Envoyer une mise au concours demande la version du client connexion_blackjack.py qui accepte ce
montant : sinon le script s'arrête AVANT de lancer une partie (aucune tentative consommée).

Série : --parties N joue N parties d'affilée avec une seule saisie de la clé. Chaque nouvelle partie
consomme une tentative. Chaque partie terminée ajoute une ligne à preuves/concours-parties.csv.
"""
import csv
import inspect
import json
import sys
from datetime import datetime
from pathlib import Path
from uuid import uuid4

RACINE = Path(__file__).resolve().parent
# Un caractère que la console ne sait pas afficher ne doit jamais arrêter une run en cours.
sys.stdout.reconfigure(errors="replace")
# agent.py importe le moteur local au chargement : on rend jeu-fourni/src accessible.
sys.path.insert(0, str(RACINE / "jeu-fourni" / "src"))

from connexion_blackjack import GameError, LocalClient, TransportUncertain
from agent import (MemoireCartes, ajouter_au_fichier, archiver_table, card_value, charger_table,
                   couples_hold, machineLearning, methode_de_table, politique_anticipation, recompense,
                   representation_de_table, state, update, update_hold_tous_totaux, visites)

ISSUES = {"win": "VICTOIRE", "tie": "NUL", "loss": "DÉFAITE"}
# Mêmes récompenses que A1/A2 (configs/A1.json et configs/A2.json).
RECOMPENSES = {"win": 1, "tie": 0, "loss": -1}


def parametre_de_mise(client):
    """Nom du paramètre de start_hand qui reçoit la mise, ou None si ce client n'en accepte pas.
    Moteur local 1.1.0 : « stake ». L'ancien client du concours n'a que (session_id,
    expected_revision, request_id)."""
    parametres = inspect.signature(client.start_hand).parameters
    autres = [nom for nom in parametres if nom not in ("session_id", "expected_revision", "request_id")]
    return autres[0] if autres else None


def demarrer_main(client, observation, mise=None):
    """start_hand, avec la mise explicite si une mise est demandée."""
    arguments = (observation["session_id"], observation["revision"], uuid4().hex)
    if mise is None:
        return client.start_hand(*arguments)
    return client.start_hand(*arguments, **{parametre_de_mise(client): mise})


def strategie_de_mise(mise_fixe=None, chemin_avantage=None, objectif="esperance"):
    """Renvoie une fonction (observation, memoire) -> mise en GP, ou None sans option de mise.
    La mise ne dépasse jamais le solde; sous 25 GP la partie est finie."""
    if mise_fixe is not None:
        if not 25 <= mise_fixe <= 100:
            raise SystemExit("--mise-fixe : un entier de 25 à 100.")
        return lambda observation, memoire: min(mise_fixe, observation["bankroll"])
    if chemin_avantage is None:
        return None
    from mises import charger_avantage, choisir_mise, niveau_avantage, planifier
    plans = planifier(charger_avantage(chemin_avantage), objectif)

    def choisir(observation, memoire):
        limites = observation["limits"]
        restantes = limites["max_hands"] - limites["hands_settled"]
        return choisir_mise(plans, restantes, observation["bankroll"], niveau_avantage(memoire))
    return choisir


def executer_agent(client, observation, table, chemin_table=None, apprendre=True, mise_de=None,
                   afficher=print):
    """Joue tant que la run est active : act s'il y a des actions légales, sinon start_hand.
    Si apprendre, chaque main réglée met la table à jour et ses visites sont ajoutées au fichier.
    mise_de(observation, memoire) : mise explicite de la prochaine main (None : mise par défaut).
    afficher : fonction d'affichage (mises.py la remplace pour simuler des parties sans texte).
    Renvoie la dernière observation."""
    # À la reprise, le résultat déjà affiché d'une main réglée ne doit pas être recompté.
    derniere_main_reglee = observation["hand_id"] if observation["result"] is not None else None
    # Après une reprise réseau, la trajectoire de la main en cours est inconnue : elle reste vide
    # et cette main ne produit aucune mise à jour (aucune récompense inventée).
    trajectoire = []
    comptes = {"win": 0, "tie": 0, "loss": 0}
    # État de la table lors de la dernière écriture réussie : si une écriture échoue, les visites
    # restent en mémoire et partent avec l'écriture suivante (rien n'est perdu ni compté deux fois).
    sauve = dict(table)
    # La représentation suit la table chargée (A1/A2 : base; A3 : as + comptage des cartes).
    # Après une reprise réseau, les cartes déjà sorties de ce paquet sont inconnues : le comptage
    # ne repart juste qu'au prochain changement de shoe_id (limite connue).
    representation = representation_de_table(table)
    memoire = MemoireCartes()
    memoire.observer(observation)
    etat_de = lambda obs: state(obs, representation, memoire)
    # Une table A5 (couples hold seulement) se joue par anticipation avec la mémoire des cartes.
    anticipation = methode_de_table(table) == "anticipation"
    while observation["session_status"] == "active":
        if observation["legal_actions"]:
            if anticipation:
                action = politique_anticipation(table, RECOMPENSES, memoire)(observation)
            else:
                action = machineLearning(table, 0, etat_de)(observation)
            pair = (etat_de(observation), action)
            observation = client.act(observation["session_id"], action,
                                     observation["revision"], uuid4().hex)
            trajectoire.append(pair)
        else:
            trajectoire = []
            # La mise est choisie avant la distribution, avec les seules cartes déjà révélées.
            mise = mise_de(observation, memoire) if mise_de is not None else None
            observation = demarrer_main(client, observation, mise)
        memoire.observer(observation)
        if observation["result"] is not None and observation["hand_id"] != derniere_main_reglee:
            derniere_main_reglee = observation["hand_id"]
            outcome = observation["result"]["outcome"]
            comptes[outcome] += 1
            apprise = ""
            if apprendre and trajectoire:
                if anticipation:
                    update_hold_tous_totaux(table, observation, RECOMPENSES)
                    apprise = f" │ +{len(couples_hold(observation))} visite(s)"
                else:
                    update(table, trajectoire, recompense(RECOMPENSES, observation["result"]))
                    apprise = f" │ +{len(trajectoire)} visite(s)"
                if chemin_table is not None:
                    sauve, erreur = sauvegarder(chemin_table, sauve, table)
                    if erreur:
                        apprise += " │ sauvegarde reportée"
            decisions = " → ".join(f"{etat[0]} {action}" for etat, action in trajectoire)
            afficher(f"Main {observation['limits']['hands_settled']:>4} │ croupier "
                  f"{card_value(observation['dealer_upcard']):>2} │ "
                  f"{decisions or '(aucune décision)':<28} │ "
                  f"{ISSUES[outcome]:<8} │ mise {observation['result']['stake']:>3} │ "
                  f"solde réglé {observation['settled_bankroll']} GP{apprise}")
    afficher(f"\nRun terminée ({observation['end_reason']}) : {observation['settled_bankroll']} GP"
          f" · cette exécution : {comptes['win']} V, {comptes['tie']} N, {comptes['loss']} D")
    if apprendre and chemin_table is not None and sauve != table:
        sauve, erreur = sauvegarder(chemin_table, sauve, table)
        if erreur:
            afficher(f"Visites non sauvegardées (fichier inaccessible) : {erreur}")
    return observation


def sauvegarder(chemin_table, sauve, table):
    """Ajoute au fichier les visites apprises depuis la dernière écriture réussie.
    Une erreur d'écriture n'arrête jamais la run : elle est renvoyée et l'ajout sera retenté."""
    try:
        ajouter_au_fichier(chemin_table, sauve, table)
    except OSError as erreur:
        return sauve, erreur
    return dict(table), None


def premiere_partie(client, nouvelle, serie):
    """Observation de la partie à reprendre, ou None s'il faut en créer une nouvelle.
    Une commande restée sans réponse est toujours reprise d'abord. Sans --parties, une partie finie
    ou qui n'est plus reprenable n'est jamais remplacée sans --nouvelle (une nouvelle partie consomme
    une tentative). Avec --parties, l'intention de lancer des parties est explicite."""
    if nouvelle and not client.has_pending:
        return None
    try:
        observation = client.resume_session()
    except GameError as erreur:
        if erreur.code != "session_gone":
            raise
        if serie:
            return None
        raise SystemExit("La dernière partie ne peut plus être reprise (fenêtre de reprise terminée). "
                         "Aucune tentative n'a été consommée. Pour lancer une nouvelle partie, "
                         "relancer la même commande avec --nouvelle.")
    if serie and observation is not None and observation["session_status"] != "active":
        return None
    return observation


def noter_partie(chemin, chemin_table, description_mise, observation):
    """Ajoute une ligne par partie terminée au journal des parties (CSV, jamais écrasé)."""
    chemin = Path(chemin)
    nouveau = not chemin.exists()
    with chemin.open("a", encoding="utf-8", newline="") as fichier:
        ecrire = csv.writer(fichier)
        if nouveau:
            ecrire.writerow(["date", "table", "mise", "solde_final", "mains_reglees", "fin"])
        ecrire.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), Path(chemin_table).name,
                         description_mise, observation["settled_bankroll"],
                         observation["limits"]["hands_settled"], observation["end_reason"]])


def main(api_key, nouvelle=False, chemin_table=RACINE / "preuves" / "A1-table.json", apprendre=True,
         mise_de=None, parties=None, description_mise="défaut 50",
         journal_parties=RACINE / "preuves" / "concours-parties.csv", fabrique_client=LocalClient,
         afficher=print):
    """Joue une partie (défaut) ou une série de `parties` parties d'affilée avec la même clé.
    Dans une série, une partie en cours est d'abord reprise et compte pour une; chaque autre partie
    est nouvelle et consomme une tentative. La série s'arrête à la première erreur (tentatives
    épuisées, réseau) ou à Ctrl+C; un bilan des parties terminées est toujours affiché.
    Renvoie les soldes finaux des parties terminées."""
    table = charger_table(chemin_table)
    afficher(f"Table {chemin_table} : {len(table)} couples, {visites(table)} visites"
             f" · apprentissage {'activé' if apprendre else 'désactivé (figée)'}")
    if apprendre:
        archive = archiver_table(chemin_table)
        afficher(f"Copie de sécurité : {archive}")
    nom_modele = Path(chemin_table).stem  # ex. « A1-table »
    soldes = []
    with fabrique_client(api_key) as client:
        if mise_de is not None and parametre_de_mise(client) is None:
            raise SystemExit("Ce connexion_blackjack.py n'accepte pas de mise dans start_hand : installer la "
                             "version du client publiée avec les nouvelles règles. Aucune partie n'a été lancée.")
        try:
            for numero in range(1, (parties or 1) + 1):
                observation = premiere_partie(client, nouvelle, parties is not None) if numero == 1 else None
                if parties is not None:
                    afficher(f"\n══ Partie {numero}/{parties} ══")
                if observation is None:
                    observation = client.create_session("esc-concours", nom_modele, uuid4().hex)
                if observation["session_status"] == "active":
                    observation = executer_agent(client, observation, table, chemin_table, apprendre,
                                                 mise_de, afficher)
                    if observation["session_status"] != "active":
                        soldes.append(observation["settled_bankroll"])
                        noter_partie(journal_parties, chemin_table, description_mise, observation)
                else:
                    afficher("Run terminée :", observation["settled_bankroll"], "GP")
        except KeyboardInterrupt:
            afficher("\nInterrompu. Une partie en cours reste reprenable : relancer la même commande.")
        finally:
            if parties is not None and soldes:
                afficher(f"\n══ Bilan : {len(soldes)} partie(s) terminée(s) sur {parties} demandée(s) ══")
                afficher("Soldes finaux :", ", ".join(f"{solde} GP" for solde in soldes))
                afficher(f"Meilleur : {max(soldes)} GP · moyenne : {sum(soldes) / len(soldes):.0f} GP"
                         f" · journal : {journal_parties}")
    return soldes


if __name__ == "__main__":
    import argparse
    from getpass import getpass

    parser = argparse.ArgumentParser(description="Jouer une run du concours avec une table apprise.")
    parser.add_argument("--cle")
    parser.add_argument("--nouvelle", action="store_true",
                        help="lancer une nouvelle partie au lieu de reprendre la dernière")
    parser.add_argument("--parties", type=int, metavar="N",
                        help="jouer N parties d'affilée avec une seule saisie de la clé : une partie en "
                             "cours est d'abord reprise et compte pour une; chaque nouvelle partie "
                             "consomme une tentative (dix par jour)")
    parser.add_argument("--table", default=str(RACINE / "preuves" / "A1-table.json"),
                        help="table apprise à utiliser (défaut : preuves/A1-table.json)")
    parser.add_argument("--fige", action="store_true",
                        help="jouer sans apprendre (la table n'est pas modifiée)")
    groupe = parser.add_mutually_exclusive_group()
    groupe.add_argument("--mise-fixe", type=int, metavar="GP", help="toujours miser ce montant (25 à 100)")
    groupe.add_argument("--mises", metavar="AVANTAGE",
                        help="table d'avantage apprise par mises.py (ex. preuves/A5-avantage.json) : "
                             "la mise suit le plan calculé pour --objectif")
    parser.add_argument("--objectif", default="esperance",
                        help="objectif du plan de mises : esperance (défaut) ou cible:N")
    args = parser.parse_args()
    if args.parties is not None and args.parties < 1:
        parser.error("--parties : un entier d'au moins 1.")
    # Le plan est calculé avant de demander la clé et de lancer une partie.
    mise_de = strategie_de_mise(args.mise_fixe, args.mises, args.objectif)
    api_key = args.cle or getpass("Clé API concours : ")
    try:
        description = (f"fixe {args.mise_fixe}" if args.mise_fixe is not None
                       else f"plan {args.objectif} ({Path(args.mises).name})" if args.mises else "défaut 50")
        main(api_key, nouvelle=args.nouvelle, chemin_table=args.table, apprendre=not args.fige,
             mise_de=mise_de, parties=args.parties, description_mise=description)
    except TransportUncertain as erreur:
        print(f"Réseau incertain : {erreur}\nAttendre, puis relancer la même commande (reprise).")
        raise SystemExit(1)
    except GameError as erreur:
        print(json.dumps(erreur.as_dict(), ensure_ascii=False))
        raise SystemExit(1)
