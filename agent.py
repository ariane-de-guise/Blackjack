import argparse
import copy
import csv
import hashlib
import json
import math
import os
import random
import shutil
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from blackjack import GameError, Limits, LocalClient

# Tout l'affichage est dans affichage.py (fichier 100 % généré par IA).
from affichage import (afficher_bilan_seance, afficher_details, afficher_entete, afficher_main,
                       afficher_point, afficher_table, afficher_titre)

RACINE = Path(__file__).resolve().parent
COLONNES_CSV = ["configuration", "mains_entrainement", "victoires", "nulles", "defaites"]
ISSUES = ("win", "tie", "loss")


def machineLearning(table, epsilon, etat_de=None):
    """Politique epsilon-greedy : explorer au hasard avec la probabilité epsilon, sinon choisir l'action de Q maximal (égalités au hasard).
    etat_de(observation) donne l'état selon la représentation choisie (défaut : state, A1/A2)."""
    etat_de = etat_de or state
    if (random.random() < epsilon):
        return random_policy
    def calculerObservation(observation):
        etat = etat_de(observation)
        q = {action: q_value(table, (etat, action)) for action in observation["legal_actions"]}
        meilleur = max(q.values())
        meilleures = [action for action in q if q[action] == meilleur]
        return random.choice(meilleures)
    return calculerObservation


def random_policy(observation):
    """Choisir uniformément parmi les actions légales."""
    return random.choice(observation["legal_actions"])


def card_value(card):
    if card["rank"] == "A":
        return 11
    if card["rank"] in ("J", "Q", "K"):
        return 10
    return int(card["rank"])


REPRESENTATIONS = ("base", "as", "as+compte", "as+cartes")
METHODES = ("monte_carlo", "q_learning", "anticipation")


def state(observation, representation="base", memoire=None):
    """État du modèle.
    - base (A1/A2)  : (total du joueur, valeur de la carte visible du croupier)
    - as            : + as utilisable à 11 (as-6 = 17 souple et 10-7 = 17 dur deviennent deux états)
    - as+compte     : + niveau du comptage des cartes déjà révélées dans ce paquet (MemoireCartes)
    - as+cartes     : + main de plus de deux cartes (A4). Avec un seul paquet de 52 cartes, un 16 fait
                      de trois petites cartes n'a pas la même suite qu'un 10-6 : les petites cartes
                      sont déjà sorties. Indicateur vrai/faux : seulement deux fois plus d'états."""
    etat = (observation["player_total"], card_value(observation["dealer_upcard"]))
    if representation in ("as", "as+compte", "as+cartes"):
        etat += (bool(observation["player_usable_ace"]),)
    if representation == "as+compte":
        etat += (memoire.niveau(),)
    if representation == "as+cartes":
        etat += (len(observation["player_cards"]) > 2,)
    return etat


def valeur_hi_lo(card):
    """Comptage Hi-Lo : une petite carte sortie (2–6) laisse un paquet plus riche en 10 et en as (+1);
    une grande carte sortie (10, figures, as) l'appauvrit (−1); 7–9 sont neutres."""
    valeur = card_value(card)
    if valeur <= 6:
        return 1
    if valeur >= 10:
        return -1
    return 0


# Paquet de 52 cartes par valeur « dure » (as = 1) : 4 cartes par valeur, 16 cartes valant 10.
PAQUET = {valeur: 4 for valeur in range(1, 10)} | {10: 16}


class MemoireCartes:
    """Mémoire facultative des cartes révélées du paquet en cours (observations publiques seulement).
    Chaque event_id n'est compté qu'une fois; la mémoire se vide quand shoe_id change.
    La carte cachée du croupier n'entre dans la mémoire qu'à sa révélation (événement public)."""

    def __init__(self):
        self.shoe_id = None
        self.vus = set()
        self.compte = 0
        self.sorties = {}  # valeur de carte (2 à 11) -> nombre de cartes révélées de cette valeur

    def observer(self, observation):
        if observation.get("shoe_id") is not None and observation["shoe_id"] != self.shoe_id:
            self.__init__()
            self.shoe_id = observation["shoe_id"]
        for evenement in observation.get("visible_events") or []:
            if evenement["shoe_id"] != self.shoe_id or evenement["event_id"] in self.vus:
                continue
            self.vus.add(evenement["event_id"])
            self.compte += valeur_hi_lo(evenement["card"])
            valeur = card_value(evenement["card"])
            self.sorties[valeur] = self.sorties.get(valeur, 0) + 1

    def niveau(self):
        """Compte « vrai » (ramené à un paquet de 52 cartes restantes) regroupé en 5 niveaux de −2 à +2 :
        ]−∞,−3[ → −2, [−3,−1[ → −1, [−1,1[ → 0, [1,3[ → +1, [3,∞[ → +2.
        Peu de niveaux : chaque niveau multiplie le nombre d'états à apprendre."""
        restantes = 52 - len(self.vus)
        vrai = self.compte * 52 / restantes
        return max(-2, min(2, math.floor((vrai + 1) / 2)))

    def restantes(self):
        """Cartes non vues du paquet en cours, par valeur (A5) : liste indexée de 1 à 10, où l'indice 1
        compte les as (valeur « dure ») et l'indice 10 les 10 et les figures. C'est le paquet de
        52 cartes moins les cartes révélées; la carte cachée du croupier en fait donc encore partie.
        Si la mémoire est incomplète (reprise réseau), un compte ne descend jamais sous 0; si plus
        rien ne semble rester, on revient aux proportions d'un paquet complet."""
        restantes = [0] + [max(0, PAQUET[v] - self.sorties.get(11 if v == 1 else v, 0)) for v in range(1, 11)]
        return restantes if sum(restantes) else [0] + [PAQUET[v] for v in range(1, 11)]


def politique_fixe17(observation):
    """Référence fixe des consignes : tirer sous 17, rester à partir de 17."""
    return "hit" if observation["player_total"] < 17 else "hold"


def politique_strategie_base(observation):
    """Référence « plafond » sans apprentissage : stratégie de base publiée pour tirer/rester
    (croupier reste sur 17 souple, sans doubler ni séparer). Sert seulement à situer l'agent."""
    total, croupier = observation["player_total"], card_value(observation["dealer_upcard"])
    if observation["player_usable_ace"]:
        if total >= 19 or (total == 18 and croupier <= 8):
            return "hold"
        return "hit"
    if total >= 17 or (13 <= total <= 16 and croupier <= 6) or (total == 12 and 4 <= croupier <= 6):
        return "hold"
    return "hit"


REFERENCES = {"fixe17": politique_fixe17, "strategie_base": politique_strategie_base}


def calendrier_epsilon(cfg):
    """Epsilon d'entraînement selon le nombre k de mains déjà apprises.
    Sans « epsilon_decroissance » : constant (A1/A2). Avec : epsilon0 × c / (c + k), qui tend vers 0.
    Raison : en Monte-Carlo « on-policy », Q estime la valeur de la politique qui explore encore;
    un epsilon qui diminue rapproche ces estimations de la politique gloutonne mesurée."""
    epsilon0 = cfg["epsilon"]
    decroissance = cfg.get("epsilon_decroissance")
    if not decroissance:
        return lambda k: epsilon0
    c = decroissance["constante"]
    return lambda k: epsilon0 * c / (c + k)


def q_value(table, pair):
    """Q = S/N; un couple absent est consulté à 0 sans créer d'entrée."""
    if pair not in table:
        return 0
    n, s = table[pair]
    return s / n


def update(table, trajectory, reward):
    """Attribue le retour terminal R à chaque visite de la trajectoire."""
    for pair in trajectory:
        n, s = table.get(pair, (0, 0))
        table[pair] = (n + 1, s + reward)


def update_q_learning(table, trajectory, reward):
    """Mise à jour TD de Q-learning (A4), appliquée à la fin de la main, de la dernière décision
    vers la première (les valeurs suivantes sont ainsi déjà à jour) :
        Q(s,a) ← Q(s,a) + α·(cible − Q(s,a)),  avec α = 1/N (N compté après la visite)
    - dernière décision (hold, ou hit qui règle la main) : cible = récompense terminale R
    - hit suivi d'une nouvelle décision s' : cible = max_a' Q(s', a'), sans escompte (γ = 1)
    La cible ne dépend pas de l'action jouée ensuite en s' : Q estime la politique gloutonne même
    pendant l'exploration (apprentissage hors politique). Avec α = 1/N, Q reste la moyenne des cibles,
    donc la table garde le format N, S (S = somme des cibles, Q = S/N) de A1–A3.
    Si aucune action de s' n'a encore été essayée, la cible est R (repli Monte-Carlo, aucune valeur
    inventée). Un couple répété dans la main reçoit une mise à jour par visite."""
    for i in range(len(trajectory) - 1, -1, -1):
        pair = trajectory[i]
        cible = reward
        if i + 1 < len(trajectory):
            suivant = trajectory[i + 1][0]
            connues = [q_value(table, (suivant, a)) for a in ("hit", "hold") if (suivant, a) in table]
            if connues:
                cible = max(connues)
        n, s = table.get(pair, (0, 0))
        table[pair] = (n + 1, s + cible)


MISES_A_JOUR = {"monte_carlo": update, "q_learning": update_q_learning}


# ── A5 : anticipation avec la mémoire des cartes ─────────────────────────────────────────────
# La table ne contient que des couples ((total, croupier), "hold"). Q(hit) n'est pas appris : il est
# calculé à chaque décision à partir des cartes non vues (voir q_anticipation).

TOTAUX_HOLD = range(4, 22)
RAISONS_CROUPIER_A_JOUE = ("dealer_bust", "higher_total", "lower_total", "equal_total")


def issue_hold(total, total_croupier):
    """Issue qu'aurait eue « rester à total » contre le total final du croupier (règles du jeu)."""
    if total_croupier > 21:
        return {"outcome": "win", "reason": "dealer_bust"}
    if total > total_croupier:
        return {"outcome": "win", "reason": "higher_total"}
    if total == total_croupier:
        return {"outcome": "tie", "reason": "equal_total"}
    return {"outcome": "loss", "reason": "lower_total"}


def couples_hold(observation):
    """Couples mis à jour par une main réglée (A5) : tous les ((total, croupier), "hold") si le
    croupier a joué sa main jusqu'au bout, aucun sinon (dépassement du joueur, naturel)."""
    if observation["result"]["reason"] not in RAISONS_CROUPIER_A_JOUE:
        return []
    croupier = card_value(observation["dealer_upcard"])
    return [((total, croupier), "hold") for total in TOTAUX_HOLD]


def update_hold_tous_totaux(table, observation, rewards):
    """Mise à jour A5. Quand le croupier a joué jusqu'au bout, son total final dit ce qu'aurait
    rapporté « rester » à CHAQUE total du joueur contre cette carte visible : chaque couple
    ((total, croupier), "hold") reçoit une visite (N += 1) et la récompense de cette issue (S += R).
    Q = S/N garde son sens : récompense moyenne de « rester à ce total contre cette carte ».
    Une seule main renseigne ainsi 18 couples au lieu d'un seul. Si le joueur a dépassé, le
    croupier n'a pas tiré : aucune mise à jour (aucun total final inventé)."""
    final = observation["dealer_total"]
    for pair in couples_hold(observation):
        n, s = table.get(pair, (0, 0))
        table[pair] = (n + 1, s + recompense(rewards, issue_hold(pair[0][0], final)))


def tirage_sans_risque(dur, a_un_as):
    """Vrai si tirer ne peut pas nuire : total d'au plus 11, ou total souple d'au plus 16.
    La carte tirée ne peut pas faire dépasser, et rester à 16 ou moins rapporte la même chose quel
    que soit le total (on ne gagne que si le croupier dépasse). `dur` compte les as pour 1."""
    return dur <= 6 if a_un_as else dur <= 11


def q_anticipation(table, rewards, croupier, dur, a_un_as, restantes):
    """Renvoie (Q de hold, Q de hit) pour la main (dur, a_un_as) contre la carte `croupier` (A5).
    - Q(hold) est lu dans la table apprise (0 si le couple est inconnu).
    - Q(hit) est une espérance sur la carte tirée : pour chaque valeur encore non vue, de probabilité
      (cartes non vues de cette valeur) / (cartes non vues), on prend la récompense de défaite si le
      total dépasse 21, sinon la valeur du nouvel état : Q(hold) à 21 (le moteur règle la main),
      sinon le maximum de Q(hold) et Q(hit), calculé de la même façon avec une carte de moins.
    `restantes` vient de MemoireCartes.restantes(); la liste est remise dans son état initial."""
    perte = rewards.get("player_bust", rewards["loss"])
    memo = {}  # une même main atteinte par deux ordres de tirage n'est calculée qu'une fois

    def q_hold(dur, a_un_as):
        total = dur + 10 if a_un_as and dur + 10 <= 21 else dur
        return q_value(table, ((total, croupier), "hold"))

    def q_hit(dur, a_un_as, n):
        esperance = 0
        for carte in range(1, 11):
            if not restantes[carte]:
                continue
            probabilite = restantes[carte] / n
            if dur + carte > 21:
                esperance += probabilite * perte
                continue
            restantes[carte] -= 1
            esperance += probabilite * valeur(dur + carte, a_un_as or carte == 1, n - 1)
            restantes[carte] += 1
        return esperance

    def valeur(dur, a_un_as, n):
        cle = tuple(restantes)
        if cle not in memo:
            if dur == 21 or (a_un_as and dur == 11) or n == 0:
                memo[cle] = q_hold(dur, a_un_as)
            elif tirage_sans_risque(dur, a_un_as):
                memo[cle] = q_hit(dur, a_un_as, n)
            else:
                memo[cle] = max(q_hold(dur, a_un_as), q_hit(dur, a_un_as, n))
        return memo[cle]

    return q_hold(dur, a_un_as), q_hit(dur, a_un_as, sum(restantes))


def politique_anticipation(table, rewards, memoire):
    """Politique gloutonne A5 : comparer Q(hold) appris et Q(hit) anticipé avec les cartes non vues
    (égalités au hasard). Un tirage sans risque est joué sans calcul."""
    def choisir(observation):
        cartes = [card_value(c) for c in observation["player_cards"]]
        a_un_as = 11 in cartes
        dur = sum(1 if valeur == 11 else valeur for valeur in cartes)
        if tirage_sans_risque(dur, a_un_as) and "hit" in observation["legal_actions"]:
            return "hit"
        q_hold, q_hit = q_anticipation(table, rewards, card_value(observation["dealer_upcard"]),
                                       dur, a_un_as, memoire.restantes())
        q = {action: valeur for action, valeur in (("hold", q_hold), ("hit", q_hit))
             if action in observation["legal_actions"]}
        meilleur = max(q.values())
        return random.choice([action for action in q if q[action] == meilleur])
    return choisir


def methode_de_table(table):
    """Retrouve la méthode d'une table sauvegardée : « anticipation » (A5) si elle ne contient que
    des couples hold, sinon None (table epsilon-greedy ordinaire, A1–A4)."""
    if table and all(action == "hold" for _, action in table):
        return "anticipation"
    return None


def action_moins_visitee(table, etat, actions, min_visites):
    """Exploration dirigée (A4) : si une action légale de cet état a moins de min_visites visites,
    jouer la moins visitée (égalités au hasard); sinon None (la politique epsilon-greedy décide).
    Raison : avec epsilon seul, l'action jugée mauvaise tôt n'est presque plus essayée et sa moyenne
    reste fausse (ex. A3-as : 39 visites de hit sur 15 souple contre 6)."""
    visites_par_action = {a: table.get((etat, a), (0, 0))[0] for a in actions}
    minimum = min(visites_par_action.values())
    if minimum >= min_visites:
        return None
    return random.choice([a for a in actions if visites_par_action[a] == minimum])


def charger_table(chemin):
    """Relit une table sauvegardée : [{"etat": [total, croupier], "action", "N", "S"}, ...]."""
    with open(chemin, encoding="utf-8") as fichier:
        lignes = json.load(fichier)
    return {(tuple(l["etat"]), l["action"]): (l["N"], l["S"]) for l in lignes}


def representation_de_table(table):
    """Retrouve la représentation d'une table sauvegardée d'après la longueur de ses états
    (2 : base, 3 : as, 4 : as+compte si le 4e élément est un niveau entier, as+cartes s'il est
    vrai/faux). Une table vide est jouée en base."""
    longueurs = {len(etat) for etat, _ in table}
    if len(longueurs) > 1:
        raise SystemExit(f"Table incohérente : états de longueurs {sorted(longueurs)}.")
    longueur = longueurs.pop() if longueurs else 2
    if longueur == 4:
        return "as+cartes" if all(type(etat[3]) is bool for etat, _ in table) else "as+compte"
    return {2: "base", 3: "as"}[longueur]


def visites(table):
    """Nombre total de visites (somme des N) d'une table."""
    return sum(n for n, _ in table.values())


def archiver_table(chemin):
    """Copie la version actuelle du fichier dans historique/ avant toute écriture (rien n'est perdu)."""
    chemin = Path(chemin)
    if not chemin.exists():
        return None
    historique = chemin.parent / "historique"
    historique.mkdir(exist_ok=True)
    copie = historique / f"{chemin.stem}-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    shutil.copy2(chemin, copie)
    return copie


def ajouter_au_fichier(chemin, depart, table):
    """Ajoute au fichier ce que `table` a appris depuis `depart` : les N et S sont additionnés,
    jamais remplacés. Le fichier est relu juste avant l'ajout, puis réécrit de façon atomique.
    Renvoie la table cumulée écrite."""
    chemin = Path(chemin)
    cumul = charger_table(chemin) if chemin.exists() else {}
    for pair, (n, s) in table.items():
        n0, s0 = depart.get(pair, (0, 0))
        if n != n0:
            n_cumul, s_cumul = cumul.get(pair, (0, 0))
            cumul[pair] = (n_cumul + n - n0, s_cumul + s - s0)
    temporaire = chemin.with_suffix(".tmp")
    temporaire.write_text(json.dumps(
        [{"etat": list(e), "action": a, "N": n, "S": total} for (e, a), (n, total) in sorted(cumul.items())],
        ensure_ascii=False, indent=1), encoding="utf-8")
    # Windows refuse parfois le remplacement pendant qu'un autre programme lit le fichier
    # (antivirus, indexation, éditeur) : on réessaie quelques fois avant d'abandonner.
    for attente in (0.05, 0.1, 0.2, 0.4, 0.8, None):
        try:
            os.replace(temporaire, chemin)
            return cumul
        except PermissionError:
            if attente is None:
                raise
            time.sleep(attente)


def recompense(rewards, result):
    """Récompense d'une main réglée : la raison précise (ex. player_bust) si la configuration
    la définit, sinon l'issue (win/tie/loss)."""
    return rewards.get(result["reason"], rewards[result["outcome"]])


def play_session(client, nom, epsilon, table, rewards, apprentissage, max_mains,
                 details=False, verbose=False, representation="base", politique=None,
                 methode="monte_carlo", min_visites=0, reglements=None):
    """Joue au plus max_mains mains réglées dans une séance.
    reglements : liste facultative; chaque main réglée y est ajoutée (résultat complet du moteur,
                 dont net_gain), pour le protocole officiel.
    epsilon : nombre, ou fonction du nombre de mains déjà réglées dans la séance (décroissance).
    politique : politique fixe sans table (références), sinon epsilon-greedy sur la table.
    methode : mise à jour de la table (monte_carlo : A1–A3; q_learning : A4; anticipation : A5,
              qui change aussi le choix de l'action, voir politique_anticipation).
    min_visites : exploration dirigée pendant l'apprentissage seulement (0 : désactivée).
    Renvoie la dernière observation, les issues et le nombre de mains interrompues (0 ou 1)."""
    mise_a_jour = MISES_A_JOUR.get(methode)
    # Une mémoire par séance : chaque séance commence avec un paquet neuf.
    memoire = MemoireCartes()
    etat_de = lambda obs: state(obs, representation, memoire)
    observation = client.create_session(f"esc-{nom}", f"q-table-{nom}", uuid4().hex)
    memoire.observer(observation)
    results = []
    trajectory = []
    derniere_main_reglee = None
    while observation["session_status"] == "active":
        if observation["legal_actions"]:
            dirigee = None
            if apprentissage and min_visites and politique is None:
                dirigee = action_moins_visitee(table, etat_de(observation),
                                               observation["legal_actions"], min_visites)
            if politique is not None:
                action = politique(observation)
            elif dirigee is not None:
                action = dirigee
            else:
                eps = epsilon(len(results)) if callable(epsilon) else epsilon
                if methode == "anticipation":
                    explorer = random.random() < eps
                    action = (random_policy if explorer
                              else politique_anticipation(table, rewards, memoire))(observation)
                else:
                    action = machineLearning(table, eps, etat_de)(observation)
            # L'état est lu AVANT l'action : il ne contient que ce qui était visible à la décision.
            pair = (etat_de(observation), action)
            observation = client.act(observation["session_id"], action,
                                     observation["revision"], uuid4().hex)
            memoire.observer(observation)
            # act a répondu sans erreur : l'action est acceptée, la visite entre dans la trajectoire.
            trajectory.append(pair)
        elif len(results) >= max_mains:
            # Budget atteint entre deux mains : on ferme la séance, aucune main n'est en cours.
            observation = client.close_session(observation["session_id"],
                                               observation["revision"], uuid4().hex)
            break
        else:
            trajectory = []
            observation = client.start_hand(observation["session_id"],
                                             observation["revision"], uuid4().hex)
            memoire.observer(observation)
        # Un résultat n'est traité qu'une fois par main (hand_id) : une séance qui expire
        # renvoie encore le résultat de la main précédente.
        if observation["result"] is not None and observation["hand_id"] != derniere_main_reglee:
            derniere_main_reglee = observation["hand_id"]
            outcome = observation["result"]["outcome"]
            results.append(outcome)
            if reglements is not None:
                reglements.append(dict(observation["result"], hand_id=observation["hand_id"],
                                       decisions=len(trajectory)))
            reward = None
            if trajectory and apprentissage:
                reward = recompense(rewards, observation["result"])
                anticipation = methode == "anticipation"
                pairs = couples_hold(observation) if anticipation else list(dict.fromkeys(trajectory))
                before = {p: table.get(p, (0, 0)) for p in pairs}
                if anticipation:
                    update_hold_tous_totaux(table, observation, rewards)
                else:
                    mise_a_jour(table, trajectory, reward)
            if verbose or details:
                afficher_main(len(results), card_value(observation["dealer_upcard"]),
                              observation, trajectory, outcome, reward)
            if details and reward is not None:
                afficher_details(pairs, before, table, q_value)
    # Séance terminée pendant une décision : main interrompue, aucun résultat n'est inventé.
    interrompue = 1 if observation["hand_status"] == "decision" else 0
    return observation, results, interrompue


def jouer_mains(nb_mains, titre, nom, epsilon, table, rewards, apprentissage, limits, graines,
                details=False, verbose=False, representation="base", politique=None,
                methode="monte_carlo", min_visites=0):
    """Relance des séances jusqu'à exactement nb_mains mains réglées.
    Chaque séance reçoit sa propre graine de paquet, tirée de `graines`.
    epsilon : nombre, ou fonction du nombre de mains déjà réglées dans CET appel."""
    bilan = {"victoires": 0, "nulles": 0, "defaites": 0, "interruptions": 0,
             "seances": 0, "fins_de_seance": {}}
    regles = 0
    seances_vides = 0
    while regles < nb_mains:
        client = LocalClient(limits, seed=graines.randrange(2**32))
        bilan["seances"] += 1
        eps_seance = (lambda i, base=regles: epsilon(base + i)) if callable(epsilon) else epsilon
        if verbose or details:
            afficher_entete(titre, bilan["seances"], None,
                            eps_seance(0) if callable(eps_seance) else eps_seance)
        observation, results, interrompue = play_session(
            client, nom, eps_seance, table, rewards, apprentissage, nb_mains - regles,
            details, verbose, representation, politique, methode, min_visites)
        if verbose or details:
            afficher_bilan_seance(observation, results)
        regles += len(results)
        bilan["victoires"] += results.count("win")
        bilan["nulles"] += results.count("tie")
        bilan["defaites"] += results.count("loss")
        bilan["interruptions"] += interrompue
        fin = observation["end_reason"]
        bilan["fins_de_seance"][fin] = bilan["fins_de_seance"].get(fin, 0) + 1
        seances_vides = 0 if results else seances_vides + 1
        if seances_vides >= 20:
            raise SystemExit("20 séances de suite sans main réglée : vérifier les bornes de séance.")
    return bilan


def charger_config(chemin):
    with open(chemin, encoding="utf-8") as fichier:
        cfg = json.load(fichier)
    for cle in ("configuration", "epsilon", "recompenses", "points_mesure", "mains_mesure",
                "graine", "graine_mesure", "bornes_seance"):
        if cle not in cfg:
            raise SystemExit(f"{chemin} : clé « {cle} » manquante.")
    for issue in ISSUES:
        if issue not in cfg["recompenses"]:
            raise SystemExit(f"{chemin} : récompense « {issue} » manquante.")
    # Clés facultatives (A3) : absentes, elles donnent exactement le comportement de A1/A2.
    if cfg.setdefault("etat", "base") not in REPRESENTATIONS:
        raise SystemExit(f"{chemin} : « etat » doit être l'un de {REPRESENTATIONS}.")
    for reference in cfg.setdefault("references", []):
        if reference not in REFERENCES:
            raise SystemExit(f"{chemin} : référence inconnue « {reference} ».")
    # Clés facultatives (A4) : méthode d'apprentissage et exploration dirigée.
    if cfg.setdefault("methode", "monte_carlo") not in METHODES:
        raise SystemExit(f"{chemin} : « methode » doit être l'une de {METHODES}.")
    cfg.setdefault("exploration_min_visites", 0)
    # A5 : la table d'anticipation est indexée par (total, croupier) et n'a que des couples hold.
    if cfg["methode"] == "anticipation" and (cfg["etat"] != "base" or cfg["exploration_min_visites"]):
        raise SystemExit(f"{chemin} : « anticipation » demande l'état « base », sans exploration dirigée.")
    return cfg


def gain_par_main(bilan):
    """Gain net moyen par main réglée, en mises (+1 victoire, 0 nul, −1 défaite); None si H = 0."""
    h = bilan["victoires"] + bilan["nulles"] + bilan["defaites"]
    return (bilan["victoires"] - bilan["defaites"]) / h if h else None


def ecrire_csv(chemin, nom, points):
    """Remplace les lignes de cette configuration dans le CSV et garde celles des autres."""
    lignes = []
    if chemin.exists():
        with chemin.open(encoding="utf-8", newline="") as fichier:
            lignes = [l for l in csv.DictReader(fichier) if l["configuration"] != nom]
    lignes += [{"configuration": nom, "mains_entrainement": p["mains_entrainement"],
                "victoires": p["mesure"]["victoires"], "nulles": p["mesure"]["nulles"],
                "defaites": p["mesure"]["defaites"]} for p in points]
    lignes.sort(key=lambda l: (l["configuration"], int(l["mains_entrainement"])))
    with chemin.open("w", encoding="utf-8", newline="") as fichier:
        writer = csv.DictWriter(fichier, fieldnames=COLONNES_CSV)
        writer.writeheader()
        writer.writerows(lignes)


# ── Protocole officiel esc-a26-protocole-v2 (consignes, p. 3 et 4) ───────────────────────────
# Par configuration : 5 répétitions neuves; chacune entraîne une table vide sur 80 séances (au plus
# 100 mains), puis mesure le modèle figé sur un lot de 24 séances (au plus 300 mains). Références :
# 5 blocs de 24 séances sans entraînement, sur les mêmes listes de graines que les lots de mesure.
# Une séance se joue jusqu'à sa fin réelle (objectif, ruine, borne de mains ou incident).

CONTRASTES = (("B1", "A1"), ("A2", "A1"), ("B2", "B1"))
FINS_NATURELLES = ("goal_reached", "ruin", "hand_limit")
POLITIQUES_PROTOCOLE = {"aleatoire": random_policy, "fixe17": politique_fixe17}


def graines_protocole(base, r, i):
    """Graines d'une séance (répétition r, séance i), flux séparés selon les consignes."""
    return {"entrainement_moteur": base + 100000 * r + i,
            "entrainement_politique": base + 10000000 + 100000 * r + i,
            "mesure_moteur": base + 20000000 + 100000 * r + i,
            "mesure_politique": base + 30000000 + 100000 * r + i}


def empreinte_fichier(chemin):
    return hashlib.sha256(Path(chemin).read_bytes()).hexdigest()


def table_en_liste(table):
    """Paramètres complets du modèle (N et S de chaque couple), dans un ordre stable."""
    return [{"etat": list(e), "action": a, "N": n, "S": s} for (e, a), (n, s) in sorted(table.items())]


def empreinte_table(table):
    texte = json.dumps(table_en_liste(table), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def charger_protocole(chemin):
    with open(chemin, encoding="utf-8") as fichier:
        proto = json.load(fichier)
    for cle in ("protocole", "base", "repetitions", "seances_entrainement", "max_mains_entrainement",
                "seances_mesure", "max_mains_mesure", "bornes_temps", "references"):
        if cle not in proto:
            raise SystemExit(f"{chemin} : clé « {cle} » manquante.")
    for reference in proto["references"]:
        if reference not in POLITIQUES_PROTOCOLE:
            raise SystemExit(f"{chemin} : référence inconnue « {reference} ».")
    return proto


def limites_protocole(proto, max_mains):
    t = proto["bornes_temps"]
    return Limits(max_mains, t["max_seconds"], t["idle_seconds"], t["retention_seconds"])


def seance_protocole(limits, graine_moteur, graine_politique, nom, epsilon, table, rewards,
                     apprentissage, representation="base", politique=None, methode="monte_carlo",
                     min_visites=0):
    """Joue une séance complète et renvoie sa ligne de trace (JSONL). La graine de politique règle
    l'exploration et les égalités; elle sert au conducteur d'expérience, jamais au modèle."""
    random.seed(graine_politique)
    client = LocalClient(limits, seed=graine_moteur)
    reglements = []
    debut = time.perf_counter()
    observation, interrompue, erreur = None, 0, None
    try:
        observation, _, interrompue = play_session(
            client, nom, epsilon, table, rewards, apprentissage, limits.max_hands,
            representation=representation, politique=politique, methode=methode,
            min_visites=min_visites, reglements=reglements)
    except GameError as error:
        # Incident conservé avec sa raison; les mains déjà réglées restent observables.
        erreur = error.as_dict()
    issues = [m["outcome"] for m in reglements]
    return {"graine_moteur": graine_moteur, "graine_politique": graine_politique,
            "fin": observation["end_reason"] if observation else "incident",
            "statut": observation["session_status"] if observation else None,
            "mains_reglees": len(reglements), "victoires": issues.count("win"),
            "nulles": issues.count("tie"), "defaites": issues.count("loss"),
            "gain_net": sum(m["net_gain"] for m in reglements),
            "reserve": observation["bankroll"] if observation else None,
            "reserve_avant_main": observation["bankroll_before_hand"] if observation else None,
            "mise_en_attente": observation["bet_pending"] if observation else None,
            "main_interrompue": interrompue, "erreur": erreur,
            "duree_s": round(time.perf_counter() - debut, 3),
            "mains": [[m["outcome"], m["reason"], m["net_gain"], m["decisions"]] for m in reglements]}


def ratio(numerateur, denominateur):
    """Ratio absent (None) si le dénominateur est nul : aucun zéro inventé."""
    return numerateur / denominateur if denominateur else None


def bilan_lot(seances, prevues):
    """Mesures communes des consignes (p. 4) pour un lot de séances."""
    v = sum(s["victoires"] for s in seances)
    n = sum(s["nulles"] for s in seances)
    d = sum(s["defaites"] for s in seances)
    h = v + n + d
    fins = {}
    for s in seances:
        fins[s["fin"]] = fins.get(s["fin"], 0) + 1
    g, ruines, troncatures = (fins.get(f, 0) for f in FINS_NATURELLES)
    a = g + ruines + troncatures
    incidents = sum(1 for s in seances if s["fin"] not in FINS_NATURELLES)
    absences = prevues - len(seances)
    return {"seances_prevues": prevues, "seances_jouees": len(seances),
            "H": h, "victoires": v, "nulles": n, "defaites": d,
            "proportion_victoires": ratio(v, h), "proportion_nulles": ratio(n, h),
            "proportion_defaites": ratio(d, h),
            "gain_net_total": sum(s["gain_net"] for s in seances),
            "gain_net_par_main": ratio(sum(s["gain_net"] for s in seances), h),
            "objectifs_G": g, "ruines": ruines, "troncatures_borne_mains": troncatures, "A": a,
            "reussite_G_sur_A": ratio(g, a), "proportion_troncatures": ratio(troncatures, a),
            "temps_depasse": fins.get("time_limit", 0), "expirations": fins.get("idle_timeout", 0),
            "incidents_moteur": sum(1 for s in seances if s["erreur"]),
            "mains_interrompues": sum(s["main_interrompue"] for s in seances),
            "incidents": incidents, "absences": absences,
            "bornes_reussite": [ratio(g, prevues), ratio(g + incidents + absences, prevues)],
            "fins": fins}


def resume_valeurs(valeurs):
    """Cinq résultats d'une configuration : moyenne, écart-type (n − 1, absent si n < 2), min, max."""
    presentes = [x for x in valeurs if x is not None]
    k = len(presentes)
    return {"valeurs": valeurs, "n": k, "moyenne": sum(presentes) / k if k else None,
            "ecart_type": statistics.stdev(presentes) if k >= 2 else None,
            "min": min(presentes) if k else None, "max": max(presentes) if k else None}


MESURES_COMPAREES = ("gain_net_par_main", "proportion_victoires", "reussite_G_sur_A")


def agreger(bilans):
    """Par configuration : les cinq ratios (moyenne des ratios) et les ratios globaux pondérés."""
    somme = lambda cle: sum(b[cle] for b in bilans)
    return {"par_repetition": {m: resume_valeurs([b[m] for b in bilans]) for m in MESURES_COMPAREES},
            "global": {"H": somme("H"), "victoires": somme("victoires"), "nulles": somme("nulles"),
                       "defaites": somme("defaites"),
                       "gain_net_par_main": ratio(somme("gain_net_total"), somme("H")),
                       "proportion_victoires": ratio(somme("victoires"), somme("H")),
                       "reussite_G_sur_A": ratio(somme("objectifs_G"), somme("A")),
                       "proportion_troncatures": ratio(somme("troncatures_borne_mains"), somme("A")),
                       "incidents": somme("incidents"), "absences": somme("absences")}}


def preparer_dossier(dossier):
    """Un nouvel essai ne détruit jamais l'ancien : le dossier existant est déplacé dans historique/."""
    if dossier.exists():
        historique = dossier.parent / "historique"
        historique.mkdir(parents=True, exist_ok=True)
        cible = historique / f"{dossier.name}-{datetime.now():%Y%m%d-%H%M%S}"
        shutil.move(str(dossier), str(cible))
        print(f"Essai précédent conservé : {cible}")
    dossier.mkdir(parents=True)


def ecrire_json(chemin, donnees):
    chemin.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")


def format_ratio(x, pourcent=False):
    if x is None:
        return "absent"
    return f"{100 * x:5.1f} %" if pourcent else f"{x:+7.2f}"


def protocole_configuration(proto, chemin_proto, cfg, chemin_config, racine):
    """Cinq répétitions neuves d'une configuration apprenante (entraînement puis lot de mesure figé)."""
    nom = cfg["configuration"]
    dossier = racine / nom
    preparer_dossier(dossier)
    base, R = proto["base"], proto["repetitions"]
    limites_e = limites_protocole(proto, proto["max_mains_entrainement"])
    limites_m = limites_protocole(proto, proto["max_mains_mesure"])
    epsilon_de = calendrier_epsilon(cfg)
    debut = time.perf_counter()
    repetitions = []
    print(f"══ Protocole {proto['protocole']} · {nom} · base {base} · {R} répétitions ══")
    with (dossier / "seances.jsonl").open("w", encoding="utf-8") as trace:
        for r in range(R):
            table = {}
            apprises = 0
            fins_entrainement = {}
            for i in range(proto["seances_entrainement"]):
                g = graines_protocole(base, r, i)
                ligne = seance_protocole(limites_e, g["entrainement_moteur"], g["entrainement_politique"],
                                         nom, lambda j, k=apprises: epsilon_de(k + j), table, cfg["recompenses"],
                                         True, cfg["etat"], None, cfg["methode"], cfg["exploration_min_visites"])
                apprises += ligne["mains_reglees"]
                fins_entrainement[ligne["fin"]] = fins_entrainement.get(ligne["fin"], 0) + 1
                trace.write(json.dumps({"configuration": nom, "phase": "entrainement", "repetition": r,
                                        "seance": i, **ligne}, ensure_ascii=False) + "\n")
            # Modèle figé : paramètres complets écrits et empreints AVANT le lot.
            chemin_modele = dossier / f"modele-r{r}.json"
            ecrire_json(chemin_modele, table_en_liste(table))
            avant, empreinte_avant = copy.deepcopy(table), empreinte_table(table)
            lot = []
            for i in range(proto["seances_mesure"]):
                g = graines_protocole(base, r, i)
                ligne = seance_protocole(limites_m, g["mesure_moteur"], g["mesure_politique"], nom, 0, table,
                                         cfg["recompenses"], False, cfg["etat"], None, cfg["methode"])
                lot.append(ligne)
                trace.write(json.dumps({"configuration": nom, "phase": "mesure", "repetition": r,
                                        "seance": i, **ligne}, ensure_ascii=False) + "\n")
            empreinte_apres = empreinte_table(table)
            bilan = bilan_lot(lot, proto["seances_mesure"])
            repetitions.append({
                "repetition": r,
                "entrainement": {"seances": proto["seances_entrainement"], "mains_reglees": apprises,
                                 "fins": fins_entrainement, "couples": len(table), "visites": visites(table),
                                 "graines_moteur": [graines_protocole(base, r, i)["entrainement_moteur"]
                                                    for i in range(proto["seances_entrainement"])],
                                 "graines_politique": [graines_protocole(base, r, i)["entrainement_politique"]
                                                       for i in range(proto["seances_entrainement"])]},
                "modele": chemin_modele.name, "empreinte_modele_avant_lot": empreinte_avant,
                "empreinte_modele_apres_lot": empreinte_apres, "modele_identique": table == avant,
                "mesure": dict(bilan, graines_moteur=[graines_protocole(base, r, i)["mesure_moteur"]
                                                      for i in range(proto["seances_mesure"])],
                               graines_politique=[graines_protocole(base, r, i)["mesure_politique"]
                                                  for i in range(proto["seances_mesure"])])})
            print(f"  r{r} │ entraînement {apprises:6d} mains, {len(table):3d} couples │ mesure H = {bilan['H']:5d} │ "
                  f"gain/main {format_ratio(bilan['gain_net_par_main'])} │ "
                  f"victoires {format_ratio(bilan['proportion_victoires'], True)} │ "
                  f"G/A {bilan['objectifs_G']}/{bilan['A']} │ incidents {bilan['incidents']} │ "
                  f"{'modèle identique' if table == avant else 'MODÈLE MODIFIÉ'}")
    resume = {"protocole": proto["protocole"], "fichier_protocole": str(chemin_proto),
              "empreinte_protocole": empreinte_fichier(chemin_proto), "parametres_protocole": proto,
              "configuration": cfg, "fichier_config": str(chemin_config),
              "empreinte_config": empreinte_fichier(chemin_config),
              "version_agent_sha256": empreinte_fichier(RACINE / "agent.py"),
              "python": sys.version, "date": datetime.now().isoformat(timespec="seconds"),
              "duree_s": round(time.perf_counter() - debut, 1), "repetitions": repetitions,
              "agregat": agreger([rep["mesure"] for rep in repetitions])}
    ecrire_json(dossier / "resume.json", resume)
    print(f"Résumé : {dossier / 'resume.json'} ({resume['duree_s']} s)")
    return resume


def protocole_references(proto, chemin_proto, racine):
    """Références sans apprentissage : 5 blocs de 24 séances, mêmes graines que les lots de mesure."""
    resumes = {}
    for reference in proto["references"]:
        dossier = racine / f"ref-{reference}"
        preparer_dossier(dossier)
        limites_m = limites_protocole(proto, proto["max_mains_mesure"])
        debut = time.perf_counter()
        blocs = []
        with (dossier / "seances.jsonl").open("w", encoding="utf-8") as trace:
            for r in range(proto["repetitions"]):
                lot = []
                for i in range(proto["seances_mesure"]):
                    g = graines_protocole(proto["base"], r, i)
                    ligne = seance_protocole(limites_m, g["mesure_moteur"], g["mesure_politique"], reference,
                                             0, {}, {"win": 1, "tie": 0, "loss": -1}, False,
                                             politique=POLITIQUES_PROTOCOLE[reference])
                    lot.append(ligne)
                    trace.write(json.dumps({"configuration": f"ref-{reference}", "phase": "mesure",
                                            "repetition": r, "seance": i, **ligne}, ensure_ascii=False) + "\n")
                blocs.append({"repetition": r, "mesure": bilan_lot(lot, proto["seances_mesure"])})
        resume = {"protocole": proto["protocole"], "reference": reference,
                  "empreinte_protocole": empreinte_fichier(chemin_proto), "parametres_protocole": proto,
                  "version_agent_sha256": empreinte_fichier(RACINE / "agent.py"), "python": sys.version,
                  "date": datetime.now().isoformat(timespec="seconds"),
                  "duree_s": round(time.perf_counter() - debut, 1), "repetitions": blocs,
                  "agregat": agreger([b["mesure"] for b in blocs])}
        ecrire_json(dossier / "resume.json", resume)
        a = resume["agregat"]["global"]
        print(f"  réf. {reference:9s} │ H = {a['H']:6d} │ gain/main {format_ratio(a['gain_net_par_main'])} │ "
              f"victoires {format_ratio(a['proportion_victoires'], True)} │ "
              f"G/A {format_ratio(a['reussite_G_sur_A'], True)} │ {resume['duree_s']} s")
        resumes[reference] = resume
    return resumes


def protocole_comparer(racine):
    """Lit les résumés présents, présente chaque joueur et les contrastes B1−A1, A2−A1, B2−B1 par
    répétition (même r = mêmes listes de graines de mesure) avec leur dispersion."""
    resumes = {}
    for chemin in sorted(racine.glob("*/resume.json")):
        resumes[chemin.parent.name] = json.loads(chemin.read_text(encoding="utf-8"))
    if not resumes:
        raise SystemExit(f"Aucun résumé dans {racine}.")
    lignes = []
    for joueur, resume in resumes.items():
        for rep in resume["repetitions"]:
            m = rep["mesure"]
            lignes.append({"joueur": joueur, "repetition": rep["repetition"], "H": m["H"],
                           "victoires": m["victoires"], "nulles": m["nulles"], "defaites": m["defaites"],
                           "gain_net_total": m["gain_net_total"], "gain_net_par_main": m["gain_net_par_main"],
                           "proportion_victoires": m["proportion_victoires"], "objectifs_G": m["objectifs_G"],
                           "ruines": m["ruines"], "troncatures_borne_mains": m["troncatures_borne_mains"],
                           "A": m["A"], "reussite_G_sur_A": m["reussite_G_sur_A"],
                           "incidents": m["incidents"], "absences": m["absences"]})
    contrastes = {}
    for gauche, droite in CONTRASTES:
        if gauche not in resumes or droite not in resumes:
            contrastes[f"{gauche}-{droite}"] = None
            continue
        par_mesure = {}
        for mesure in MESURES_COMPAREES:
            ecarts = []
            for rg, rd in zip(resumes[gauche]["repetitions"], resumes[droite]["repetitions"]):
                x, y = rg["mesure"][mesure], rd["mesure"][mesure]
                ecarts.append(None if x is None or y is None else x - y)
            par_mesure[mesure] = resume_valeurs(ecarts)
        contrastes[f"{gauche}-{droite}"] = par_mesure
    comparaison = {"date": datetime.now().isoformat(timespec="seconds"),
                   "joueurs": {j: r["agregat"] for j, r in resumes.items()},
                   "versions_agent": {j: r["version_agent_sha256"][:12] for j, r in resumes.items()},
                   "contrastes": contrastes}
    ecrire_json(racine / "comparaison.json", comparaison)
    with (racine / "comparaison.csv").open("w", encoding="utf-8", newline="") as fichier:
        writer = csv.DictWriter(fichier, fieldnames=list(lignes[0]))
        writer.writeheader()
        writer.writerows(lignes)
    print("Joueur        │ moyenne gain/main ± é.-t. (min, max) │ global gain/main │ victoires │ G/A global")
    for joueur, resume in resumes.items():
        p, g = resume["agregat"]["par_repetition"]["gain_net_par_main"], resume["agregat"]["global"]
        et = "absent" if p["ecart_type"] is None else f"{p['ecart_type']:.2f}"
        print(f"{joueur:13s} │ {format_ratio(p['moyenne'])} ± {et} ({format_ratio(p['min'])}, "
              f"{format_ratio(p['max'])}) │ {format_ratio(g['gain_net_par_main'])} │ "
              f"{format_ratio(g['proportion_victoires'], True)} │ {format_ratio(g['reussite_G_sur_A'], True)}")
    for nom, par_mesure in contrastes.items():
        if par_mesure is None:
            print(f"Contraste {nom} : absent (configuration manquante)")
            continue
        c = par_mesure["gain_net_par_main"]
        valeurs = ", ".join("absent" if x is None else f"{x:+.2f}" for x in c["valeurs"])
        et = "absent" if c["ecart_type"] is None else f"{c['ecart_type']:.2f}"
        print(f"Contraste {nom} (gain/main) : [{valeurs}] · moyenne {format_ratio(c['moyenne'])} ± {et}")
    print(f"Comparaison : {racine / 'comparaison.json'} et {racine / 'comparaison.csv'}")
    return comparaison


def main():
    parser = argparse.ArgumentParser(
        description="Expérience ESC : entraîner sur un budget de mains et mesurer à chaque point.")
    parser.add_argument("--config", help="fichier JSON de configuration (ex. configs/A1.json)")
    parser.add_argument("--protocole", metavar="FICHIER",
                        help="protocole officiel (ex. configs/protocole.json) : avec --config, cinq "
                             "répétitions de la configuration; avec --references, les références; "
                             "avec --comparer, les contrastes")
    parser.add_argument("--references", action="store_true", help="avec --protocole : mesurer les références")
    parser.add_argument("--comparer", action="store_true", help="avec --protocole : comparer les résumés")
    parser.add_argument("--resultats-protocole", default=str(RACINE / "protocole"),
                        help="dossier des résultats du protocole (défaut : protocole/)")
    parser.add_argument("--csv", default=str(RACINE / "mes-resultats.csv"))
    parser.add_argument("--preuves", default=str(RACINE / "preuves"))
    parser.add_argument("--verbose", action="store_true", help="afficher chaque main")
    parser.add_argument("--details", action="store_true", help="afficher les mises à jour N,S de chaque main")
    parser.add_argument("--table", action="store_true", help="afficher la table finale")
    parser.add_argument("--reprendre", nargs="?", const="", metavar="TABLE",
                        help="continuer l'entraînement depuis une table sauvegardée "
                             "(défaut : preuves/<configuration>-table.json). Hors protocole A1/A2, "
                             "qui repart de zéro.")
    args = parser.parse_args()

    if args.protocole:
        proto = charger_protocole(args.protocole)
        racine = Path(args.resultats_protocole)
        try:
            if args.config:
                cfg = charger_config(args.config)
                if cfg["methode"] == "anticipation":
                    raise SystemExit("Le protocole officiel compare A1/A2/B1/B2; A5 (anticipation) est hors protocole.")
                protocole_configuration(proto, Path(args.protocole), cfg, Path(args.config), racine)
            if args.references:
                protocole_references(proto, Path(args.protocole), racine)
            if args.comparer:
                protocole_comparer(racine)
        except GameError as error:
            print(json.dumps(error.as_dict(), ensure_ascii=False))
            raise SystemExit(1)
        if not (args.config or args.references or args.comparer):
            parser.error("--protocole demande --config, --references ou --comparer.")
        return
    if not args.config:
        parser.error("--config est requis (ou --protocole).")

    cfg = charger_config(args.config)
    nom, epsilon, rewards = cfg["configuration"], cfg["epsilon"], cfg["recompenses"]
    points_mesure = sorted(cfg["points_mesure"])
    b = cfg["bornes_seance"]
    limits = Limits(b["max_hands"], b["max_seconds"], b["idle_seconds"], b["retention_seconds"])

    preuves = Path(args.preuves)
    chemin_table = preuves / f"{nom}-table.json"
    depart = {}
    source_reprise = None
    if args.reprendre is not None:
        source_reprise = Path(args.reprendre) if args.reprendre else chemin_table
        if not source_reprise.exists():
            raise SystemExit(f"Table à reprendre introuvable : {source_reprise}")
        depart = charger_table(source_reprise)

    # Graines : exploration et égalités (module random), paquets d'entraînement, paquets de mesure.
    # En reprise, la graine d'entraînement dépend aussi des visites déjà apprises : chaque reprise
    # voit de nouveaux paquets au lieu de rejouer ceux de l'entraînement précédent.
    graine = cfg["graine"] if source_reprise is None else f"{cfg['graine']}-reprise-{visites(depart)}"
    random.seed(graine)
    graines_entrainement = random.Random(graine)
    version = hashlib.sha256((RACINE / "agent.py").read_bytes()).hexdigest()[:12]
    afficher_titre(nom, epsilon, rewards, points_mesure, cfg["mains_mesure"], version)
    if source_reprise is not None:
        print(f"Reprise depuis {source_reprise} : {len(depart)} couples, {visites(depart)} visites.")

    representation = cfg["etat"]
    epsilon_de = calendrier_epsilon(cfg)
    communs = cfg.get("paquets_mesure_communs", False)

    def graines_de_mesure(point):
        # Paquets communs (A3) : chaque point et chaque référence jouent les mêmes séances de mesure,
        # donc l'écart entre deux points vient du modèle et non des cartes. Sinon (A1/A2) : les paquets
        # dépendent de (graine_mesure, point), comme avant.
        return random.Random(f"mesure-{cfg['graine_mesure']}" if communs
                             else f"mesure-{cfg['graine_mesure']}-{point}")

    # Références sans apprentissage, mesurées une fois sur les mêmes paquets que les points.
    references = {}
    for reference in cfg["references"]:
        bilan_ref = jouer_mains(cfg["mains_mesure"], f"RÉFÉRENCE {reference}", nom, 0, {}, rewards,
                                False, limits, graines_de_mesure(None), args.details, args.verbose,
                                representation, REFERENCES[reference])
        bilan_ref["gain_par_main"] = gain_par_main(bilan_ref)
        references[reference] = bilan_ref
        afficher_point(f"{nom} réf. {reference}", 0, dict(bilan_ref, table_identique=True), 0)

    # Arrêt au plateau (facultatif) : on arrête l'entraînement quand le gain par main mesuré ne
    # dépasse plus le meilleur point précédent d'au moins gain_min pendant points_sans_gain points.
    plateau = cfg.get("arret_plateau")
    meilleur, sans_gain, arret = None, 0, None

    table = copy.deepcopy(depart)
    entraines = 0
    points = []
    try:
        for point in points_mesure:
            entrainement = None
            if point > entraines:
                debut = entraines
                entrainement = jouer_mains(point - entraines, "ENTRAÎNEMENT", nom,
                                           lambda i, debut=debut: epsilon_de(debut + i), table,
                                           rewards, True, limits, graines_entrainement,
                                           args.details, args.verbose, representation, None,
                                           cfg["methode"], cfg["exploration_min_visites"])
                entrainement["epsilon_debut_fin"] = [epsilon_de(debut), epsilon_de(point)]
                entraines = point
            # Mesure sur une copie : epsilon = 0, apprentissage désactivé.
            copie = copy.deepcopy(table)
            mesure = jouer_mains(cfg["mains_mesure"], f"MESURE à {point} mains", nom, 0, copie,
                                 rewards, False, limits, graines_de_mesure(point), args.details,
                                 args.verbose, representation, None, cfg["methode"])
            mesure["table_identique"] = copie == table
            mesure["gain_par_main"] = gain_par_main(mesure)
            points.append({"mains_entrainement": point, "entrainement_depuis_point_precedent": entrainement,
                           "mesure": mesure, "couples_dans_la_table": len(table)})
            afficher_point(nom, point, mesure, len(table))
            if plateau:
                gain = mesure["gain_par_main"]
                if meilleur is None or gain >= meilleur + plateau["gain_min"]:
                    meilleur, sans_gain = gain if meilleur is None else max(meilleur, gain), 0
                else:
                    sans_gain += 1
                    meilleur = max(meilleur, gain)
                if sans_gain >= plateau["points_sans_gain"]:
                    arret = (f"plateau : aucun gain ≥ {plateau['gain_min']} mise/main sur "
                             f"{sans_gain} points; arrêt à {point} mains")
                    print(f"\n{arret}")
                    break
    except GameError as error:
        print(json.dumps(error.as_dict(), ensure_ascii=False))
        raise SystemExit(1)

    preuves.mkdir(exist_ok=True)
    trace = {"configuration": cfg, "fichier_config": str(Path(args.config)),
             "version_agent_sha256": version, "graine_entrainement": graine,
             "reprise_depuis": str(source_reprise) if source_reprise else None,
             "visites_au_depart": visites(depart), "visites_a_la_fin": visites(table),
             "references": references, "arret": arret, "points": points}
    if source_reprise is None:
        chemin_trace = preuves / f"{nom}-trace.json"
        ecrire_csv(Path(args.csv), nom, points)
        message_csv = f"CSV : {args.csv}"
    else:
        # Une reprise ne fait pas partie du protocole A1/A2 : sa trace a son propre fichier
        # et le CSV de comparaison n'est pas touché.
        chemin_trace = preuves / f"{nom}-reprise-{datetime.now():%Y%m%d-%H%M%S}-trace.json"
        message_csv = "CSV : inchangé (reprise hors protocole)"
    chemin_trace.write_text(json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8")
    # La table sauvegardée n'est jamais écrasée : l'ancienne version est archivée, puis ce que
    # cette exécution a appris (N et S) est ajouté à ses compteurs.
    archive = archiver_table(chemin_table)
    cumul = ajouter_au_fichier(chemin_table, depart, table)
    if args.table:
        afficher_table(table)
    print(f"\n{message_csv}\nTrace : {chemin_trace}\nTable : {chemin_table} "
          f"(+{visites(table) - visites(depart)} visites, {visites(cumul)} au total, {len(cumul)} couples)")
    if archive:
        print(f"Ancienne table archivée : {archive}")


if __name__ == "__main__":
    main()
