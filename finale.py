"""Remise finale de l'ESC (cours 15) : comparer A1, A2, B1 et B2 sur 100 000 mains d'entraînement.

Pour chaque configuration : table vide, 100 000 mains réglées d'entraînement, mesure à 0 puis toutes
les 2 000 mains. Une mesure = 500 mains réglées sur une copie figée du modèle (epsilon = 0, sans
apprentissage). Si une séance de mesure finit avant 500 mains (ruine, objectif), ses mains réglées
restent dans le total et une nouvelle séance s'ouvre avec la graine suivante.

Graines (quatre flux séparés, les mêmes listes dans le même ordre pour A1, A2, B1 et B2) :
- moteur, entraînement    : count(30 261 116), créé au début de chaque modèle et gardé entre paliers;
- moteur, mesure          : count(40 261 116), recréé au début de chaque palier, y compris à 0;
- politique, entraînement : count(50 261 116), même règle que le moteur d'entraînement;
- politique, mesure       : count(60 261 116), même règle que le moteur de mesure.
À chaque nouvelle séance, la prochaine graine de chaque flux de la phase en cours est prise. La
graine de politique règle seulement l'exploration et les égalités (module random).

Usage :
    py -3.13 finale.py A1            # une configuration (écrit finale/A1/)
    py -3.13 finale.py A1 A2 B1 B2   # les quatre, l'une après l'autre
    python finale.py --graphiques    # CSV commun et deux graphiques (demande matplotlib)
"""
import argparse
import copy
import csv
import json
import random
import sys
import time
from datetime import datetime
from itertools import count
from pathlib import Path

from blackjack import Limits, LocalClient

from agent import (RACINE, charger_config, ecrire_json, empreinte_fichier, empreinte_table,
                   play_session, table_en_liste)

CONFIGURATIONS = ("A1", "A2", "B1", "B2")
MAINS_ENTRAINEMENT = 100_000
PAS = 2_000
MAINS_MESURE = 500
GRAINES = {"entrainement": {"moteur": 30_261_116, "politique": 50_261_116},
           "mesure": {"moteur": 40_261_116, "politique": 60_261_116}}
# Bornes de séance. Entraînement : celles du protocole v2 (au plus 100 mains). Mesure : 500 mains,
# pour qu'une séance ne s'arrête avant le total que par sa vraie fin (ruine ou objectif).
BORNES = {"entrainement": Limits(100, 120, 30, 60), "mesure": Limits(500, 120, 30, 60)}
DOSSIER = RACINE / "finale"
COLONNES = ["configuration", "mains_entrainement", "mains_reglees", "victoires", "nulles", "defaites",
            "gain_net_total", "taux_victoire", "gain_net_par_main"]


def flux(phase):
    """Itérateurs de graines (moteur, politique) d'une phase, repartis de leur première graine."""
    return count(GRAINES[phase]["moteur"]), count(GRAINES[phase]["politique"])


def jouer(nb_mains, phase, graines_moteur, graines_politique, cfg, table):
    """Joue exactement nb_mains mains réglées, en ouvrant autant de séances qu'il le faut.
    phase « entrainement » : epsilon de la configuration, la table apprend.
    phase « mesure » : epsilon = 0, aucune mise à jour.
    Renvoie les comptes, la somme des gains nets et les graines réellement utilisées."""
    apprentissage = phase == "entrainement"
    bilan = {"mains_reglees": 0, "victoires": 0, "nulles": 0, "defaites": 0, "gain_net_total": 0,
             "mains_interrompues": 0, "seances": 0, "fins_de_seance": {},
             "graines_moteur": [], "graines_politique": []}
    vides = 0
    while bilan["mains_reglees"] < nb_mains:
        graine_moteur, graine_politique = next(graines_moteur), next(graines_politique)
        random.seed(graine_politique)
        client = LocalClient(BORNES[phase], seed=graine_moteur)
        reglements = []
        observation, _, interrompue = play_session(
            client, cfg["configuration"], cfg["epsilon"] if apprentissage else 0, table,
            cfg["recompenses"], apprentissage, nb_mains - bilan["mains_reglees"],
            representation=cfg["etat"], methode=cfg["methode"], reglements=reglements)
        issues = [m["outcome"] for m in reglements]
        bilan["mains_reglees"] += len(reglements)
        bilan["victoires"] += issues.count("win")
        bilan["nulles"] += issues.count("tie")
        bilan["defaites"] += issues.count("loss")
        bilan["gain_net_total"] += sum(m["net_gain"] for m in reglements)
        bilan["mains_interrompues"] += interrompue
        bilan["seances"] += 1
        fin = observation["end_reason"]
        bilan["fins_de_seance"][fin] = bilan["fins_de_seance"].get(fin, 0) + 1
        bilan["graines_moteur"].append(graine_moteur)
        bilan["graines_politique"].append(graine_politique)
        vides = 0 if reglements else vides + 1
        if vides >= 20:
            raise SystemExit("20 séances de suite sans main réglée : vérifier les bornes de séance.")
    return bilan


def campagne(nom):
    """Entraîne une configuration de 0 à 100 000 mains et la mesure à chaque palier."""
    chemin_config = RACINE / "configs" / f"{nom}.json"
    cfg = charger_config(chemin_config)
    dossier = DOSSIER / nom
    dossier.mkdir(parents=True, exist_ok=True)
    debut = time.perf_counter()
    table = {}
    # Flux d'entraînement : créés une fois par modèle, gardés d'un palier à l'autre.
    moteur_entrainement, politique_entrainement = flux("entrainement")
    paliers = []
    for palier in range(0, MAINS_ENTRAINEMENT + 1, PAS):
        entrainement = None
        if palier:
            entrainement = jouer(PAS, "entrainement", moteur_entrainement, politique_entrainement,
                                 cfg, table)
        # Flux de mesure : repartis de leur première graine à chaque palier, y compris à 0.
        moteur_mesure, politique_mesure = flux("mesure")
        copie = copy.deepcopy(table)
        mesure = jouer(MAINS_MESURE, "mesure", moteur_mesure, politique_mesure, cfg, copie)
        mesure["modele_identique"] = copie == table
        mesure["taux_victoire"] = mesure["victoires"] / mesure["mains_reglees"]
        mesure["gain_net_par_main"] = mesure["gain_net_total"] / mesure["mains_reglees"]
        paliers.append({"mains_entrainement": palier, "couples": len(table),
                        "empreinte_modele": empreinte_table(table),
                        "entrainement_depuis_palier_precedent": entrainement, "mesure": mesure})
        print(f"{nom} │ {palier:7d} mains │ {len(table):3d} couples │ mesure "
              f"{mesure['victoires']:3d} V / {mesure['nulles']:3d} N / {mesure['defaites']:3d} D │ "
              f"victoires {100 * mesure['taux_victoire']:5.1f} % │ "
              f"gain/main {mesure['gain_net_par_main']:+7.2f} │ {mesure['seances']} séance(s) │ "
              f"{'modèle identique' if mesure['modele_identique'] else 'MODÈLE MODIFIÉ'}", flush=True)
    ecrire_json(dossier / f"modele-{MAINS_ENTRAINEMENT}.json", table_en_liste(table))
    ecrire_json(dossier / "resume.json", {
        "configuration": cfg, "empreinte_config": empreinte_fichier(chemin_config),
        "version_agent_sha256": empreinte_fichier(RACINE / "agent.py"),
        "version_finale_sha256": empreinte_fichier(RACINE / "finale.py"),
        "python": sys.version, "date": datetime.now().isoformat(timespec="seconds"),
        "duree_s": round(time.perf_counter() - debut, 1),
        "mains_entrainement": MAINS_ENTRAINEMENT, "pas": PAS, "mains_mesure": MAINS_MESURE,
        "premieres_graines": GRAINES,
        "bornes_seance": {phase: vars(limites) for phase, limites in BORNES.items()},
        "modele_final": f"modele-{MAINS_ENTRAINEMENT}.json", "paliers": paliers})
    print(f"{nom} terminé en {time.perf_counter() - debut:.0f} s : {dossier}")


def lire_resumes():
    resumes = {}
    for nom in CONFIGURATIONS:
        chemin = DOSSIER / nom / "resume.json"
        if chemin.exists():
            resumes[nom] = json.loads(chemin.read_text(encoding="utf-8"))
    if not resumes:
        raise SystemExit(f"Aucun résumé dans {DOSSIER}.")
    return resumes


def moyenne_mobile(valeurs, fenetre=5):
    """Moyenne centrée sur `fenetre` paliers (fenêtre raccourcie aux deux bouts)."""
    demi = fenetre // 2
    return [sum(valeurs[max(0, i - demi):i + demi + 1]) / len(valeurs[max(0, i - demi):i + demi + 1])
            for i in range(len(valeurs))]


def graphiques():
    """Écrit finale/resultats.csv et les deux graphiques demandés (taux de victoire, gain net)."""
    import matplotlib.pyplot as plt

    resumes = lire_resumes()
    with (DOSSIER / "resultats.csv").open("w", encoding="utf-8", newline="") as fichier:
        writer = csv.DictWriter(fichier, fieldnames=COLONNES)
        writer.writeheader()
        for nom, resume in resumes.items():
            for p in resume["paliers"]:
                writer.writerow({"configuration": nom, "mains_entrainement": p["mains_entrainement"],
                                 **{c: p["mesure"][c] for c in COLONNES[2:]}})
    styles = {"A1": ("#223451", "o"), "A2": ("#2F9E99", "s"), "B1": ("#D9822B", "^"), "B2": ("#8E44AD", "D")}
    figures = (("taux_victoire", 100, "Taux de victoire en mesure (%)", "Taux de victoire", "taux-victoire.png"),
               ("gain_net_par_main", 1, "Gain net moyen par main en mesure (crédits, mise de 50)",
                "Gain net moyen par main", "gain-net.png"))
    for cle, facteur, etiquette, titre, fichier in figures:
        fig, ax = plt.subplots(figsize=(11, 6), layout="constrained")
        for nom, resume in resumes.items():
            couleur, marqueur = styles[nom]
            x = [p["mains_entrainement"] for p in resume["paliers"]]
            y = [facteur * p["mesure"][cle] for p in resume["paliers"]]
            ax.plot(x, y, color=couleur, marker=marqueur, markersize=3, linewidth=0.8, alpha=0.45)
            ax.plot(x, moyenne_mobile(y), color=couleur, linewidth=2.4, label=nom)
        ax.set(title=f"ESC Blackjack — {titre} · A1, A2, B1 et B2\n"
                     "Trait fin : mesure de 500 mains à chaque palier (epsilon = 0, modèle figé) · "
                     "trait épais : moyenne mobile sur 5 paliers",
               xlabel="Mains d’entraînement", ylabel=etiquette, xlim=(0, MAINS_ENTRAINEMENT))
        ax.set_xticks(range(0, MAINS_ENTRAINEMENT + 1, 10_000))
        ax.set_xticklabels([f"{v:,}".replace(",", " ") for v in range(0, MAINS_ENTRAINEMENT + 1, 10_000)])
        ax.grid(alpha=0.25)
        ax.legend(title="Configuration", loc="lower right")
        fig.savefig(DOSSIER / fichier, dpi=160)
        print(f"Graphique créé : {DOSSIER / fichier}")
    print(f"CSV : {DOSSIER / 'resultats.csv'}")


def main():
    parser = argparse.ArgumentParser(description="Remise finale : campagne A1/A2/B1/B2 sur 100 000 mains.")
    parser.add_argument("configurations", nargs="*", choices=CONFIGURATIONS, metavar="CONFIG",
                        help="configurations à entraîner et mesurer (A1, A2, B1, B2)")
    parser.add_argument("--graphiques", action="store_true",
                        help="écrire le CSV commun et les deux graphiques depuis finale/*/resume.json")
    args = parser.parse_args()
    if not args.configurations and not args.graphiques:
        parser.error("indiquer au moins une configuration, ou --graphiques.")
    for nom in args.configurations:
        campagne(nom)
    if args.graphiques:
        graphiques()


if __name__ == "__main__":
    main()
