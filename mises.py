"""Mise variable du concours (optionnel, distinct de l'ESC) : choisir une mise de 25 à 100 GP.

Le moteur local de l'ESC garde sa mise fixe de 50 : ce module ne sert qu'au concours.
Trois étapes, chacune vérifiable :

1. apprendre : jouer une table figée (ex. preuves/A5-table.json) avec le moteur local et compter,
   pour chaque niveau de comptage observé AVANT la distribution, les victoires, nulles et défaites
   de la main qui suit. C'est une table apprise : avantage(niveau) = (V − D) / (V + N + D).
2. planifier : avec ces fréquences, calculer par programmation dynamique la mise qui maximise
   l'objectif (espérance du solde final, ou chance d'atteindre une cible) pour chaque situation
   (mains restantes, solde, niveau). Aucune partie n'est jouée : c'est un calcul.
3. simuler : jouer des parties de concours complètes avec le moteur local réglé comme le concours
   (500 GP, 1 000 mains, mise envoyée par start_hand(..., stake=N), ruine décidée par le moteur),
   en passant par la boucle de jeu de concours.py. Chaque règle de mise joue les mêmes paquets.

Exemples (depuis la racine) :
    python mises.py apprendre --table preuves/A5-table.json --mains 2000000
    python mises.py plan --avantage preuves/A5-avantage.json
    python mises.py simuler --table preuves/A5-table.json --avantage preuves/A5-avantage.json --parties 2000
"""
import argparse
import hashlib
import json
import math
import random
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from uuid import uuid4

RACINE = Path(__file__).resolve().parent
sys.path.insert(0, str(RACINE / "jeu-fourni" / "src"))

from blackjack import Limits, LocalClient  # noqa: E402
from blackjack.memory import MemoryStore  # noqa: E402
from blackjack.model import CONCOURS_RULES  # noqa: E402
from blackjack.sessions import SessionService, unwrap  # noqa: E402
from agent import (MemoireCartes, charger_table, machineLearning, methode_de_table,  # noqa: E402
                   politique_anticipation, representation_de_table, state)

RECOMPENSES = {"win": 1, "tie": 0, "loss": -1}
NIVEAU_MAX = 6            # niveaux de −6 à +6
UNITE = 25                # les soldes et les mises sont comptés en unités de 25 GP
MISES = (25, 50, 75, 100)
MAINS_PARTIE = 1000
SOLDE_MAX = 12000         # au-delà, le plan réutilise la ligne de ce solde
CARTES_MIN_PAQUET = 18    # REGLES.md : paquet renouvelé avant une main s'il reste moins de 18 cartes
# Séances locales longues, pour que les paquets s'enchaînent comme dans une partie de concours.
LIMITES = Limits(1000, 3600, 600, 60)


def niveau_avantage(memoire):
    """Niveau de comptage juste avant la distribution, de −6 à +6 : compte Hi-Lo des cartes révélées
    (MemoireCartes.compte), ramené à 52 cartes restantes, par tranches de 2. Positif : il reste
    surtout des 10 et des as. S'il reste moins de 18 cartes, la prochaine main se jouera avec un
    paquet neuf : niveau 0."""
    restantes = 52 - len(memoire.vus)
    if restantes < CARTES_MIN_PAQUET:
        return 0
    vrai = memoire.compte * 52 / restantes
    return max(-NIVEAU_MAX, min(NIVEAU_MAX, math.floor(vrai / 2 + 0.5)))


def politique_de(table, memoire):
    """Politique figée (sans exploration) d'une table apprise : anticipation (A5) ou Q maximal (A1–A4)."""
    if methode_de_table(table) == "anticipation":
        return politique_anticipation(table, RECOMPENSES, memoire)
    representation = representation_de_table(table)
    etat_de = lambda obs: state(obs, representation, memoire)
    return lambda obs: machineLearning(table, 0, etat_de)(obs)


def mains_reglees(table, graines):
    """Joue sans fin des mains avec le moteur local et la table figée. Donne, pour chaque main
    réglée, (niveau avant la distribution, issue). Une nouvelle séance (paquet neuf) commence
    quand la précédente se termine (objectif, ruine ou borne de la séance locale)."""
    while True:
        client = LocalClient(LIMITES, seed=graines.randrange(2**32))
        memoire = MemoireCartes()
        choisir = politique_de(table, memoire)
        observation = client.create_session("esc-mises", "mises", uuid4().hex)
        memoire.observer(observation)
        niveau, derniere_main_reglee = None, None
        while observation["session_status"] == "active":
            if observation["legal_actions"]:
                observation = client.act(observation["session_id"], choisir(observation),
                                         observation["revision"], uuid4().hex)
            else:
                niveau = niveau_avantage(memoire)
                observation = client.start_hand(observation["session_id"],
                                                observation["revision"], uuid4().hex)
            memoire.observer(observation)
            if observation["result"] is not None and observation["hand_id"] != derniere_main_reglee:
                derniere_main_reglee = observation["hand_id"]
                yield niveau, observation["result"]["outcome"]


# ── 1. Apprendre l'avantage par niveau ───────────────────────────────────────────────────────

def compter_par_niveau(args):
    """Un processus : joue `mains` mains et renvoie {niveau: [victoires, nulles, défaites]}."""
    chemin_table, mains, graine = args
    random.seed(f"politique-{graine}")
    comptes = {}
    source = mains_reglees(charger_table(chemin_table), random.Random(f"avantage-{graine}"))
    for _ in range(mains):
        niveau, issue = next(source)
        comptes.setdefault(niveau, [0, 0, 0])[("win", "tie", "loss").index(issue)] += 1
    return comptes


def additionner(liste_de_comptes):
    total = {}
    for comptes in liste_de_comptes:
        for niveau, (v, n, d) in comptes.items():
            ligne = total.setdefault(niveau, [0, 0, 0])
            ligne[0] += v
            ligne[1] += n
            ligne[2] += d
    return total


def charger_avantage(chemin):
    """Relit une table d'avantage : {niveau: (victoires, nulles, défaites)}."""
    with open(chemin, encoding="utf-8") as fichier:
        donnees = json.load(fichier)
    return {l["niveau"]: (l["victoires"], l["nulles"], l["defaites"]) for l in donnees["niveaux"]}


def avantage_de(comptes, niveau):
    """Avantage appris d'un niveau, en mises par main : (V − D) / (V + N + D)."""
    v, n, d = comptes[niveau]
    return (v - d) / (v + n + d)


# ── 2. Planifier la mise ─────────────────────────────────────────────────────────────────────

def utilite_de(objectif):
    """Valeur d'un solde final (en unités de 25 GP) selon l'objectif :
    « esperance » : le solde lui-même; « cible:N » : 1 si le solde final atteint N GP, sinon 0."""
    if objectif == "esperance":
        return lambda unites: float(UNITE * unites)
    if objectif.startswith("cible:"):
        cible = int(objectif.split(":")[1])
        return lambda unites: 1.0 if UNITE * unites >= cible else 0.0
    raise SystemExit(f"Objectif inconnu : {objectif} (attendu : esperance ou cible:N).")


def planifier(comptes, objectif="esperance", mains=MAINS_PARTIE):
    """Programmation dynamique, de la dernière main vers la première.
    valeur[k][s] = meilleure valeur attendue de l'objectif avec k mains à jouer et un solde s :
        valeur[0][s] = utilité(s)
        valeur[k][s] = somme sur les niveaux de fréquence(niveau) × max sur les mises m de
                       p_victoire × valeur[k−1][s + m] + p_nulle × valeur[k−1][s]
                       + p_défaite × valeur[k−1][s − m]
    Les fréquences et les probabilités viennent de la table d'avantage apprise; les niveaux sont
    supposés tirés indépendamment d'une main à l'autre (approximation). Sous 25 GP, la partie est
    finie (ruine). À valeur égale, la plus petite mise est gardée.
    Renvoie plans[k] : tableau d'octets indexé par (solde en unités) × nb_niveaux + (niveau + 6),
    qui contient la mise en unités de 25 GP."""
    utilite = utilite_de(objectif)
    total = sum(sum(c) for c in comptes.values())
    niveaux = []
    for niveau, (v, n, d) in sorted(comptes.items()):
        h = v + n + d
        niveaux.append((niveau + NIVEAU_MAX, h / total, v / h, n / h, d / h))
    nb_niveaux, unites_max, mises = 2 * NIVEAU_MAX + 1, SOLDE_MAX // UNITE, [m // UNITE for m in MISES]
    marge = max(mises)
    valeur = [utilite(s) for s in range(unites_max + marge + 1)]
    plans = [None] * (mains + 1)
    for k in range(1, mains + 1):
        plan = bytearray((unites_max + 1) * nb_niveaux)
        suivante = valeur[:]
        for s in range(1, unites_max + 1):
            sans_changement = valeur[s]
            attendue = 0.0
            for indice, frequence, p_victoire, p_nulle, p_defaite in niveaux:
                meilleure, choix = None, mises[0]
                for m in mises:
                    if m > s:
                        break
                    q = p_victoire * valeur[s + m] + p_nulle * sans_changement + p_defaite * valeur[s - m]
                    if meilleure is None or q > meilleure + 1e-12:
                        meilleure, choix = q, m
                attendue += frequence * meilleure
                plan[s * nb_niveaux + indice] = choix
            suivante[s] = attendue
        # Au-delà du solde maximal prévu : même gain supplémentaire qu'à la fin de la partie.
        for s in range(unites_max + 1, unites_max + marge + 1):
            suivante[s] = suivante[unites_max] + utilite(s) - utilite(unites_max)
        valeur = suivante
        plans[k] = plan
    # Un niveau jamais observé à l'apprentissage reprend la mise du niveau connu le plus proche.
    connus = sorted(comptes)
    for niveau in range(-NIVEAU_MAX, NIVEAU_MAX + 1):
        if niveau not in comptes:
            proche = min(connus, key=lambda c: abs(c - niveau)) + NIVEAU_MAX
            for plan in plans[1:]:
                for s in range(1, unites_max + 1):
                    plan[s * nb_niveaux + niveau + NIVEAU_MAX] = plan[s * nb_niveaux + proche]
    return plans


def choisir_mise(plans, mains_restantes, solde, niveau):
    """Mise en GP lue dans le plan (jamais plus que le solde); None sous 25 GP (partie finie)."""
    if solde < UNITE:
        return None
    k = max(1, min(len(plans) - 1, mains_restantes))
    unites = min(solde // UNITE, SOLDE_MAX // UNITE)
    return min(UNITE * plans[k][unites * (2 * NIVEAU_MAX + 1) + niveau + NIVEAU_MAX], solde)


# ── 3. Simuler des parties de concours avec le moteur local ──────────────────────────────────

class ClientConcoursLocal:
    """Moteur local fourni, réglé avec son profil de règles du concours : 500 GP au départ,
    1 000 mains, aucun objectif, ruine sous 50 GP (sous 25 GP dès la première mise explicite).
    Mêmes appels que le client du concours; sert à essayer concours.py sans serveur."""

    def __init__(self, seed=None):
        limites = Limits(CONCOURS_RULES.max_hands, 3600, 600, 60)
        self._service = SessionService(MemoryStore(), limites, seed=seed, rules=CONCOURS_RULES)

    def create_session(self, config_ref, model_ref, request_id):
        return self._commande("create", None, request_id, config_ref=config_ref, model_ref=model_ref)

    def observe(self, session_id):
        return unwrap(self._service.observe("local", session_id))

    def start_hand(self, session_id, expected_revision, request_id, *, stake=None):
        champs = {"expected_revision": expected_revision}
        if stake is not None:
            champs["stake"] = stake
        return self._commande("start", session_id, request_id, **champs)

    def act(self, session_id, action, expected_revision, request_id):
        return self._commande("act", session_id, request_id, action=action,
                              expected_revision=expected_revision)

    def _commande(self, commande, session_id, request_id, **champs):
        return unwrap(self._service.command(
            "local", commande, {"protocol_version": CONCOURS_RULES.protocol_version,
                                "request_id": request_id, **champs}, session_id))


def regles_de_mise(chemin_avantage, objectifs):
    """Règles comparées : {nom: fonction (observation, memoire) -> mise, ou None sans mise explicite}."""
    from concours import strategie_de_mise
    regles = {"défaut 50 (sans mise explicite)": None,
              "fixe 25": strategie_de_mise(mise_fixe=25),
              "fixe 100": strategie_de_mise(mise_fixe=100)}
    for objectif in objectifs:
        regles[f"plan {objectif}"] = strategie_de_mise(chemin_avantage=chemin_avantage, objectif=objectif)
    return regles


def simuler_parties(args):
    """Un processus : joue `parties` parties complètes par règle et renvoie
    {règle: [(solde final, raison de fin, mains réglées)]}. Pour une même partie, toutes les règles
    partent de la même graine de paquet : la mise ne change pas les cartes, donc les mains sont les
    mêmes tant que la partie dure. La table jouée est figée (aucun apprentissage)."""
    from concours import executer_agent
    chemin_table, chemin_avantage, objectifs, parties, graine = args
    graines = random.Random(f"concours-{graine}")
    table = charger_table(chemin_table)
    avant = dict(table)
    regles = regles_de_mise(chemin_avantage, objectifs)
    fins = {nom: [] for nom in regles}
    for _ in range(parties):
        graine_partie = graines.randrange(2**32)
        for nom, mise_de in regles.items():
            random.seed(f"politique-{graine_partie}")
            client = ClientConcoursLocal(seed=graine_partie)
            observation = client.create_session("esc-concours-simule", "mises", uuid4().hex)
            observation = executer_agent(client, observation, table, None, False, mise_de,
                                         afficher=lambda *a, **k: None)
            fins[nom].append((observation["settled_bankroll"], observation["end_reason"],
                              observation["limits"]["hands_settled"]))
    if table != avant:
        raise SystemExit("La table jouée a été modifiée pendant la simulation.")
    return fins


def resumer(fins):
    """Statistiques d'une règle sur ses fins de partie (solde final, raison de fin, mains réglées)."""
    tries = sorted(solde for solde, _, _ in fins)
    nb = len(tries)
    part = lambda condition: sum(1 for s in tries if condition(s)) / nb
    # Espérance du meilleur de 10 parties tirées au hasard dans l'échantillon.
    meilleur_de_10 = sum(s * (((i + 1) / nb) ** 10 - (i / nb) ** 10) for i, s in enumerate(tries))
    return {"parties": nb, "solde_final_moyen": sum(tries) / nb, "mediane": tries[nb // 2],
            "part_ruine": sum(1 for _, raison, _ in fins if raison == "ruin") / nb,
            "fins_de_partie": {raison: sum(1 for _, r, _ in fins if r == raison)
                               for raison in sorted({r for _, r, _ in fins})},
            "mains_reglees_moyennes": sum(mains for _, _, mains in fins) / nb,
            "part_500_ou_plus": part(lambda s: s >= 500),
            "part_1000_ou_plus": part(lambda s: s >= 1000), "part_2000_ou_plus": part(lambda s: s >= 2000),
            "centile_90": tries[int(0.9 * nb)], "centile_99": tries[int(0.99 * nb)], "maximum": tries[-1],
            "meilleur_de_10_attendu": meilleur_de_10}


# ── Ligne de commande ────────────────────────────────────────────────────────────────────────

def empreinte(chemin):
    return hashlib.sha256(Path(chemin).read_bytes()).hexdigest()[:12]


def commande_apprendre(args):
    debut = time.time()
    part = args.mains // args.processus
    taches = [(args.table, part, f"{args.graine}-{i}") for i in range(args.processus)]
    with Pool(args.processus) as pool:
        comptes = additionner(pool.map(compter_par_niveau, taches))
    sortie = Path(args.sortie or Path(args.table).with_name(Path(args.table).name.replace("-table", "-avantage")))
    total = sum(sum(c) for c in comptes.values())
    donnees = {"table_jouee": args.table, "empreinte_table_sha256": empreinte(args.table),
               "mains": total, "graine": args.graine, "processus": args.processus,
               "duree_s": round(time.time() - debut, 1),
               "version_mises_sha256": empreinte(RACINE / "mises.py"),
               "version_agent_sha256": empreinte(RACINE / "agent.py"),
               "niveaux": [{"niveau": niveau, "victoires": v, "nulles": n, "defaites": d}
                           for niveau, (v, n, d) in sorted(comptes.items())]}
    sortie.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    afficher_avantage(comptes)
    print(f"\n{total} mains · {donnees['duree_s']} s · {sortie}")


def afficher_avantage(comptes):
    total = sum(sum(c) for c in comptes.values())
    print("niveau │ part des mains │ avantage (mises/main) │ erreur type │     N")
    for niveau, (v, n, d) in sorted(comptes.items()):
        h = v + n + d
        a = (v - d) / h
        erreur = math.sqrt(max(0.0, (v + d) / h - a * a) / h)
        print(f"  {niveau:+3d}  │    {100 * h / total:6.2f} %    │       {100 * a:+6.2f} %        │   {100 * erreur:5.2f} %   │ {h:>7}")


def commande_plan(args):
    comptes = charger_avantage(args.avantage)
    afficher_avantage(comptes)
    plans = planifier(comptes, args.objectif)
    print(f"\nPlan « {args.objectif} » : mise en GP selon le niveau (−6 … +6)")
    for restantes in (1000, 500, 100, 10):
        for solde in (100, 250, 500, 1000, 2000):
            mises = [choisir_mise(plans, restantes, solde, niveau) for niveau in range(-NIVEAU_MAX, NIVEAU_MAX + 1)]
            print(f"  {restantes:>4} mains restantes · solde {solde:>4} : " + " ".join(f"{m:>3}" for m in mises))


def commande_simuler(args):
    debut = time.time()
    part = args.parties // args.processus
    taches = [(args.table, args.avantage, args.objectif, part, f"{args.graine}-{i}") for i in range(args.processus)]
    with Pool(args.processus) as pool:
        resultats = pool.map(simuler_parties, taches)
    bilan = {}
    print(f"{'règle':<32} {'moyenne':>8} {'ruine':>7} {'≥ 500':>7} {'≥ 1000':>7} {'≥ 2000':>7} {'P90':>6} {'P99':>6} {'max':>6} {'meilleur de 10':>15}")
    for nom in resultats[0]:
        b = bilan[nom] = resumer([fin for r in resultats for fin in r[nom]])
        print(f"{nom:<32} {b['solde_final_moyen']:8.1f} {100 * b['part_ruine']:6.1f}% {100 * b['part_500_ou_plus']:6.1f}% "
              f"{100 * b['part_1000_ou_plus']:6.1f}% {100 * b['part_2000_ou_plus']:6.1f}% {b['centile_90']:6d} "
              f"{b['centile_99']:6d} {b['maximum']:6d} {b['meilleur_de_10_attendu']:15.0f}")
    sortie = Path(args.sortie or RACINE / "preuves" / f"concours-simule-{Path(args.table).stem}.json")
    sortie.write_text(json.dumps(
        {"table_jouee": args.table, "empreinte_table_sha256": empreinte(args.table),
         "avantage": args.avantage, "empreinte_avantage_sha256": empreinte(args.avantage),
         "graine": args.graine, "processus": args.processus, "duree_s": round(time.time() - debut, 1),
         "moteur": "moteur local, profil de règles du concours (ClientConcoursLocal), boucle de concours.py",
         "partie": {"solde_depart": CONCOURS_RULES.initial_bankroll, "mains": CONCOURS_RULES.max_hands,
                    "mises_du_plan": list(MISES)},
         "version_mises_sha256": empreinte(RACINE / "mises.py"),
         "version_agent_sha256": empreinte(RACINE / "agent.py"), "regles": bilan},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{round(time.time() - debut)} s · {sortie}")


def main():
    parser = argparse.ArgumentParser(description="Mise variable du concours : apprendre, planifier, simuler.")
    commandes = parser.add_subparsers(dest="commande", required=True)
    a = commandes.add_parser("apprendre", help="compter victoires/nulles/défaites par niveau de comptage")
    a.add_argument("--table", required=True, help="table figée à jouer (ex. preuves/A5-table.json)")
    a.add_argument("--mains", type=int, default=2000000)
    a.add_argument("--processus", type=int, default=8)
    a.add_argument("--graine", default="2026")
    a.add_argument("--sortie", help="défaut : <table>-avantage.json à côté de la table")
    a.set_defaults(fonction=commande_apprendre)
    p = commandes.add_parser("plan", help="afficher l'avantage appris et des extraits du plan de mises")
    p.add_argument("--avantage", required=True)
    p.add_argument("--objectif", default="esperance", help="esperance (défaut) ou cible:N")
    p.set_defaults(fonction=commande_plan)
    s = commandes.add_parser("simuler", help="parties de concours complètes avec le moteur local")
    s.add_argument("--table", required=True)
    s.add_argument("--avantage", required=True)
    s.add_argument("--objectif", action="append", help="objectif(s) du plan; défaut : esperance et cible:1000")
    s.add_argument("--parties", type=int, default=2000)
    s.add_argument("--processus", type=int, default=8)
    s.add_argument("--graine", default="3033")
    s.add_argument("--sortie")
    s.set_defaults(fonction=commande_simuler)
    args = parser.parse_args()
    if args.commande == "simuler" and not args.objectif:
        args.objectif = ["esperance", "cible:1000"]
    args.fonction(args)


if __name__ == "__main__":
    main()
