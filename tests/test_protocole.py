"""Tests du protocole officiel esc-a26-protocole-v2 dans agent.py.
Lancer depuis la racine : python -m unittest discover -s tests   (PYTHONPATH = jeu-fourni/src)
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "jeu-fourni" / "src"))

import agent  # noqa: E402

RECOMPENSES = {"win": 1, "tie": 0, "loss": -1}


def seance(fin, v=0, n=0, d=0, gain=0, erreur=None, interrompue=0):
    return {"fin": fin, "victoires": v, "nulles": n, "defaites": d, "gain_net": gain,
            "erreur": erreur, "main_interrompue": interrompue}


def petit_protocole(dossier):
    proto = {"protocole": "esc-a26-protocole-v2", "base": 7, "repetitions": 2,
             "seances_entrainement": 3, "max_mains_entrainement": 10, "seances_mesure": 2,
             "max_mains_mesure": 15, "bornes_temps": {"max_seconds": 120, "idle_seconds": 30,
                                                       "retention_seconds": 60},
             "references": ["aleatoire", "fixe17"]}
    chemin = Path(dossier) / "protocole.json"
    chemin.write_text(json.dumps(proto), encoding="utf-8")
    return proto, chemin


def petite_config(dossier, nom, methode):
    cfg = {"configuration": nom, "methode": methode, "epsilon": 0.25, "recompenses": RECOMPENSES,
           "points_mesure": [0], "mains_mesure": 1, "graine": 1, "graine_mesure": 1,
           "bornes_seance": {"max_hands": 1, "max_seconds": 1, "idle_seconds": 1, "retention_seconds": 1}}
    chemin = Path(dossier) / f"{nom}.json"
    chemin.write_text(json.dumps(cfg), encoding="utf-8")
    return agent.charger_config(chemin), chemin


class TestGraines(unittest.TestCase):
    def test_formules_des_consignes(self):
        g = agent.graines_protocole(1000, 3, 17)
        self.assertEqual(g, {"entrainement_moteur": 1000 + 300000 + 17,
                             "entrainement_politique": 1000 + 10000000 + 300000 + 17,
                             "mesure_moteur": 1000 + 20000000 + 300000 + 17,
                             "mesure_politique": 1000 + 30000000 + 300000 + 17})

    def test_aucun_chevauchement_entre_phases_et_repetitions(self):
        toutes = [v for r in range(5) for i in range(80) for v in agent.graines_protocole(2026, r, i).values()]
        self.assertEqual(len(toutes), len(set(toutes)))


class TestBilan(unittest.TestCase):
    def test_mesures_communes(self):
        lot = [seance("goal_reached", 10, 1, 5, 250), seance("ruin", 2, 0, 22, -1000),
               seance("hand_limit", 100, 20, 180, -4000), seance("time_limit", 3, 0, 1, 100, interrompue=1)]
        b = agent.bilan_lot(lot, 5)
        self.assertEqual(b["H"], 344)
        self.assertAlmostEqual(b["gain_net_par_main"], (250 - 1000 - 4000 + 100) / 344)
        self.assertEqual((b["objectifs_G"], b["ruines"], b["troncatures_borne_mains"], b["A"]), (1, 1, 1, 3))
        self.assertAlmostEqual(b["reussite_G_sur_A"], 1 / 3)
        self.assertEqual((b["temps_depasse"], b["incidents"], b["absences"], b["mains_interrompues"]), (1, 1, 1, 1))
        # Bornes [G/N, (G + incidents + absences)/N] avec N = 5 séances prévues.
        self.assertEqual(b["bornes_reussite"], [1 / 5, 3 / 5])

    def test_ratios_absents_sans_zero_invente(self):
        b = agent.bilan_lot([seance("time_limit")], 1)
        self.assertIsNone(b["gain_net_par_main"])
        self.assertIsNone(b["proportion_victoires"])
        self.assertIsNone(b["reussite_G_sur_A"])

    def test_ecart_type_n_moins_1_et_absent_si_n_inferieur_a_2(self):
        r = agent.resume_valeurs([1.0, 2.0, 3.0, None])
        self.assertEqual((r["n"], r["moyenne"], r["ecart_type"], r["min"], r["max"]), (3, 2.0, 1.0, 1.0, 3.0))
        self.assertIsNone(agent.resume_valeurs([4.0])["ecart_type"])


class TestSeance(unittest.TestCase):
    def test_meme_graines_memes_mains(self):
        limites = agent.Limits(20, 120, 30, 60)
        lignes = [agent.seance_protocole(limites, 11, 12, "t", 0.25, {}, RECOMPENSES, True) for _ in range(2)]
        self.assertEqual(lignes[0]["mains"], lignes[1]["mains"])
        self.assertEqual(lignes[0]["gain_net"], sum(m[2] for m in lignes[0]["mains"]))
        self.assertIn(lignes[0]["fin"], agent.FINS_NATURELLES)

    def test_borne_de_mains_respectee(self):
        ligne = agent.seance_protocole(agent.Limits(7, 120, 30, 60), 5, 6, "t", 0, {}, RECOMPENSES, False,
                                       politique=agent.politique_fixe17)
        self.assertLessEqual(ligne["mains_reglees"], 7)
        if ligne["fin"] == "hand_limit":
            self.assertEqual(ligne["mains_reglees"], 7)


class TestProtocoleComplet(unittest.TestCase):
    def test_petit_protocole_de_bout_en_bout(self):
        with tempfile.TemporaryDirectory() as dossier:
            racine = Path(dossier) / "protocole"
            proto, chemin_proto = petit_protocole(dossier)
            resumes = {}
            for nom, methode in (("A1", "monte_carlo"), ("B1", "q_learning")):
                cfg, chemin_cfg = petite_config(dossier, nom, methode)
                resumes[nom] = agent.protocole_configuration(proto, chemin_proto, cfg, chemin_cfg, racine)
            agent.protocole_references(proto, chemin_proto, racine)
            comparaison = agent.protocole_comparer(racine)

            for nom, resume in resumes.items():
                self.assertEqual(len(resume["repetitions"]), 2)
                for rep in resume["repetitions"]:
                    # Modèle figé pendant le lot : paramètres complets identiques avant/après.
                    self.assertTrue(rep["modele_identique"])
                    self.assertEqual(rep["empreinte_modele_avant_lot"], rep["empreinte_modele_apres_lot"])
                    modele = json.loads((racine / nom / rep["modele"]).read_text(encoding="utf-8"))
                    self.assertEqual(len(modele), rep["entrainement"]["couples"])
                    self.assertEqual(rep["mesure"]["seances_jouees"], 2)
            # Mêmes listes de graines de mesure pour A1 et B1 dans chaque répétition.
            for ra, rb in zip(resumes["A1"]["repetitions"], resumes["B1"]["repetitions"]):
                self.assertEqual(ra["mesure"]["graines_moteur"], rb["mesure"]["graines_moteur"])
            # Les traces JSONL permettent de recalculer le gain par main.
            lignes = [json.loads(l) for l in (racine / "A1" / "seances.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(lignes), 2 * (3 + 2))
            mesure_r0 = [l for l in lignes if l["phase"] == "mesure" and l["repetition"] == 0]
            h = sum(l["mains_reglees"] for l in mesure_r0)
            self.assertAlmostEqual(sum(l["gain_net"] for l in mesure_r0) / h,
                                   resumes["A1"]["repetitions"][0]["mesure"]["gain_net_par_main"])
            # Contraste B1−A1 calculé par répétition; B2−B1 absent faute de B2.
            c = comparaison["contrastes"]["B1-A1"]["gain_net_par_main"]["valeurs"]
            attendu = [rb["mesure"]["gain_net_par_main"] - ra["mesure"]["gain_net_par_main"]
                       for ra, rb in zip(resumes["A1"]["repetitions"], resumes["B1"]["repetitions"])]
            self.assertEqual(c, attendu)
            self.assertIsNone(comparaison["contrastes"]["B2-B1"])
            self.assertTrue((racine / "ref-aleatoire" / "resume.json").exists())

    def test_un_nouvel_essai_conserve_l_ancien(self):
        with tempfile.TemporaryDirectory() as dossier:
            racine = Path(dossier) / "protocole"
            proto, chemin_proto = petit_protocole(dossier)
            proto["references"] = ["fixe17"]
            agent.protocole_references(proto, chemin_proto, racine)
            agent.protocole_references(proto, chemin_proto, racine)
            self.assertEqual(len(list((racine / "historique").iterdir())), 1)


if __name__ == "__main__":
    unittest.main()
