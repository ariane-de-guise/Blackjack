"""Mesure longue d'un modèle figé (ou d'une référence), sans entraînement.

Sert à comparer des tables finales avec plus de précision que les points de mesure de agent.py :
mêmes paquets pour chaque joueur (graine « mesure-<graine> », comme les paquets communs de A3),
epsilon = 0, apprentissage désactivé, table comparée avant/après (N et S compris).

Exemples (PYTHONPATH = jeu-fourni/src) :
    python mesurer.py --table preuves/A3-table.json --mains 100000
    python mesurer.py --reference strategie_base --mains 100000
"""
import argparse
import copy
import hashlib
import json
import math
import random
import time
from pathlib import Path

from blackjack import Limits

from agent import (REFERENCES, charger_table, gain_par_main, jouer_mains, methode_de_table,
                   representation_de_table, visites)

RACINE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="Mesure longue d'une table figée ou d'une référence.")
    groupe = parser.add_mutually_exclusive_group(required=True)
    groupe.add_argument("--table", help="table apprise (JSON)")
    groupe.add_argument("--reference", choices=sorted(REFERENCES))
    parser.add_argument("--mains", type=int, default=100000)
    parser.add_argument("--graine-mesure", default="1116")
    parser.add_argument("--sortie", help="fichier JSON du résultat (défaut : preuves/mesure-longue-<nom>.json)")
    args = parser.parse_args()

    # Mêmes bornes de séance que A1/A2/A3.
    limits = Limits(50, 60, 30, 60)
    graines = random.Random(f"mesure-{args.graine_mesure}")
    random.seed(f"politique-{args.graine_mesure}")  # égalités de Q départagées de façon reproductible
    if args.table:
        nom = Path(args.table).stem
        table = charger_table(args.table)
        representation, politique = representation_de_table(table), None
        # Une table A5 (couples hold seulement) se joue par anticipation avec la mémoire des cartes.
        methode = methode_de_table(table) or "monte_carlo"
        empreinte = hashlib.sha256(Path(args.table).read_bytes()).hexdigest()[:12]
    else:
        nom, table, representation, politique, empreinte = args.reference, {}, "base", REFERENCES[args.reference], None
        methode = "monte_carlo"
    avant = copy.deepcopy(table)
    debut = time.time()
    bilan = jouer_mains(args.mains, "MESURE LONGUE", nom, 0, table, {"win": 1, "tie": 0, "loss": -1},
                        False, limits, graines, representation=representation, politique=politique,
                        methode=methode)
    h = bilan["victoires"] + bilan["nulles"] + bilan["defaites"]
    gain = gain_par_main(bilan)
    # Écart-type du gain par main (en mises, issues +1/0/−1), puis erreur type de la moyenne.
    variance = (bilan["victoires"] + bilan["defaites"]) / h - gain ** 2
    resultat = {"joueur": nom, "table": args.table, "empreinte_table_sha256": empreinte,
                "visites_table": visites(avant) if args.table else None, "representation": representation,
                "methode": methode if args.table else None,
                "graine_mesure": args.graine_mesure, "mains": h, "bilan": bilan,
                "gain_par_main_credits": 50 * gain, "erreur_type_credits": 50 * math.sqrt(variance / h),
                "table_identique": table == avant, "duree_s": round(time.time() - debut, 1),
                "version_agent_sha256": hashlib.sha256((RACINE / "agent.py").read_bytes()).hexdigest()[:12]}
    sortie = Path(args.sortie or RACINE / "preuves" / f"mesure-longue-{nom}.json")
    sortie.write_text(json.dumps(resultat, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{nom} : {bilan['victoires']} V · {bilan['nulles']} N · {bilan['defaites']} D · "
          f"gain {resultat['gain_par_main_credits']:+.2f} ± {resultat['erreur_type_credits']:.2f} crédit/main · "
          f"table identique {resultat['table_identique']} · {resultat['duree_s']} s")


if __name__ == "__main__":
    main()
