"""Tests des ajouts A5 de agent.py : cartes non vues, mise à jour de hold pour tous les totaux,
anticipation de hit avec la mémoire des cartes.
Lancer depuis la racine : python -m unittest discover -s tests   (PYTHONPATH = jeu-fourni/src)
"""
import copy
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "jeu-fourni" / "src"))

from blackjack import Limits, LocalClient  # noqa: E402
import agent  # noqa: E402

RECOMPENSES = {"win": 1, "tie": 0, "loss": -1}


def carte(rang):
    return {"rank": rang, "suit": "hearts"}


def evenements(paquet, rangs, debut=0):
    return {"shoe_id": paquet, "visible_events": [
        {"event_id": f"{paquet}-{debut + i}", "shoe_id": paquet, "hand_id": "m", "owner": "player",
         "card": carte(rang)} for i, rang in enumerate(rangs)]}


def main_reglee(croupier, total_croupier, raison):
    return {"dealer_upcard": carte(croupier), "dealer_total": total_croupier,
            "result": {"outcome": "win", "reason": raison}}


def restantes(**cartes):
    """Paquet réduit pour les calculs à la main : restantes(c4=3, c10=1) = trois 4 et un 10."""
    liste = [0] * 11
    for nom, nombre in cartes.items():
        liste[int(nom[1:])] = nombre
    return liste


class TestCartesNonVues(unittest.TestCase):
    def test_paquet_neuf(self):
        self.assertEqual(agent.MemoireCartes().restantes(), [0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 16])

    def test_cartes_revelees_retirees_une_seule_fois(self):
        memoire = agent.MemoireCartes()
        memoire.observer(evenements("p1", ["A", "K", "5", "10"]))
        memoire.observer(evenements("p1", ["A", "K", "5", "10"]))  # réponse relue : mêmes event_id
        self.assertEqual(memoire.restantes(), [0, 3, 4, 4, 4, 3, 4, 4, 4, 4, 14])
        self.assertEqual(sum(memoire.restantes()), 48)

    def test_memoire_videe_au_nouveau_paquet(self):
        memoire = agent.MemoireCartes()
        memoire.observer(evenements("p1", ["A", "K", "5"]))
        memoire.observer(evenements("p2", ["9"]))
        self.assertEqual(memoire.restantes(), [0, 4, 4, 4, 4, 4, 4, 4, 4, 3, 16])

    def test_memoire_incoherente_sans_compte_negatif(self):
        memoire = agent.MemoireCartes()
        memoire.observer(evenements("p1", ["7"] * 6))
        self.assertEqual(memoire.restantes()[7], 0)


class TestMiseAJourHold(unittest.TestCase):
    def test_issue_de_rester(self):
        self.assertEqual(agent.issue_hold(12, 23)["outcome"], "win")
        self.assertEqual(agent.issue_hold(20, 19)["outcome"], "win")
        self.assertEqual(agent.issue_hold(19, 19)["outcome"], "tie")
        self.assertEqual(agent.issue_hold(18, 19)["outcome"], "loss")

    def test_croupier_a_19_renseigne_tous_les_totaux(self):
        table = {((20, 10), "hold"): (3, 1)}
        agent.update_hold_tous_totaux(table, main_reglee("K", 19, "lower_total"), RECOMPENSES)
        self.assertEqual(len(table), 18)  # totaux 4 à 21
        self.assertEqual(table[((20, 10), "hold")], (4, 2))   # 20 > 19 : +1
        self.assertEqual(table[((21, 10), "hold")], (1, 1))
        self.assertEqual(table[((19, 10), "hold")], (1, 0))   # nul : N augmente, S inchangé
        self.assertEqual(table[((18, 10), "hold")], (1, -1))
        self.assertEqual(table[((4, 10), "hold")], (1, -1))

    def test_croupier_depasse_tout_total_gagne(self):
        table = {}
        agent.update_hold_tous_totaux(table, main_reglee("6", 24, "dealer_bust"), RECOMPENSES)
        self.assertEqual(set(table.values()), {(1, 1)})
        self.assertIn(((12, 6), "hold"), table)

    def test_recompense_par_raison(self):
        table = {}
        agent.update_hold_tous_totaux(table, main_reglee("6", 24, "dealer_bust"),
                                      dict(RECOMPENSES, dealer_bust=0.5))
        self.assertEqual(table[((12, 6), "hold")], (1, 0.5))

    def test_joueur_depasse_ou_naturel_aucune_mise_a_jour(self):
        table = {}
        agent.update_hold_tous_totaux(table, main_reglee("K", 16, "player_bust"), RECOMPENSES)
        agent.update_hold_tous_totaux(table, main_reglee("K", 21, "dealer_natural"), RECOMPENSES)
        agent.update_hold_tous_totaux(table, main_reglee("K", 14, "player_natural"), RECOMPENSES)
        self.assertEqual(table, {})


class TestAnticipation(unittest.TestCase):
    def test_tirage_sans_risque(self):
        self.assertTrue(agent.tirage_sans_risque(11, False))
        self.assertFalse(agent.tirage_sans_risque(12, False))
        self.assertTrue(agent.tirage_sans_risque(6, True))    # as-5 : 16 souple
        self.assertFalse(agent.tirage_sans_risque(7, True))   # as-6 : 17 souple

    def test_un_tirage_calcule_a_la_main(self):
        # 16 contre 10; il reste deux 5 et deux 10 : hit = 1/2 × Q(hold 21) + 1/2 × (−1) = 0.
        table = {((16, 10), "hold"): (2, -1), ((21, 10), "hold"): (1, 1)}
        reste = restantes(c5=2, c10=2)
        q_hold, q_hit = agent.q_anticipation(table, RECOMPENSES, 10, 16, False, reste)
        self.assertEqual((q_hold, q_hit), (-0.5, 0.0))
        self.assertEqual(reste, restantes(c5=2, c10=2))  # la liste est remise dans son état initial

    def test_deux_tirages_calcules_a_la_main(self):
        # 12 contre 10; il reste trois 4 et un 10.
        # 16 (après un 4) : hit = 2/3 × max(Q(hold 20) = 0,5; hit à 20 = −1) + 1/3 × (−1) = 0;
        #                   valeur = max(Q(hold 16) = −0,5; 0) = 0.
        # 12 : hit = 3/4 × 0 + 1/4 × (−1) = −0,25.
        table = {((12, 10), "hold"): (2, -1), ((16, 10), "hold"): (2, -1), ((20, 10), "hold"): (2, 1)}
        q_hold, q_hit = agent.q_anticipation(table, RECOMPENSES, 10, 12, False, restantes(c4=3, c10=1))
        self.assertAlmostEqual(q_hold, -0.5)
        self.assertAlmostEqual(q_hit, -0.25)

    def test_main_souple_ne_depasse_pas(self):
        # As-7 (18 souple) contre 9; il ne reste que des 10 : hit donne 18 dur, puis tirer dépasse.
        table = {((18, 9), "hold"): (10, 1)}
        q_hold, q_hit = agent.q_anticipation(table, RECOMPENSES, 9, 8, True, restantes(c10=5))
        self.assertAlmostEqual(q_hold, 0.1)
        self.assertAlmostEqual(q_hit, 0.1)

    def test_recompense_de_depassement_configurable(self):
        _, q_hit = agent.q_anticipation({}, dict(RECOMPENSES, player_bust=-2), 10, 16, False,
                                        restantes(c10=4))
        self.assertEqual(q_hit, -2)

    def test_politique_selon_les_cartes_non_vues(self):
        # Même main, même table : la décision change avec les cartes qui restent.
        table = {((16, 10), "hold"): (2, -1), ((21, 10), "hold"): (1, 1)}
        observation = {"player_cards": [carte("10"), carte("6")], "dealer_upcard": carte("K"),
                       "legal_actions": ["hit", "hold"]}

        class Memoire:
            def __init__(self, reste):
                self.reste = reste

            def restantes(self):
                return list(self.reste)

        riche_en_5 = agent.politique_anticipation(table, RECOMPENSES, Memoire(restantes(c5=3, c10=1)))
        riche_en_10 = agent.politique_anticipation(table, RECOMPENSES, Memoire(restantes(c5=1, c10=9)))
        self.assertEqual(riche_en_5(observation), "hit")
        self.assertEqual(riche_en_10(observation), "hold")

    def test_politique_tirage_sans_risque_sans_table(self):
        observation = {"player_cards": [carte("A"), carte("4")], "dealer_upcard": carte("K"),
                       "legal_actions": ["hit", "hold"]}
        choisir = agent.politique_anticipation({}, RECOMPENSES, agent.MemoireCartes())
        self.assertEqual(choisir(observation), "hit")

    def test_methode_retrouvee_dans_la_table(self):
        self.assertEqual(agent.methode_de_table({((16, 10), "hold"): (1, 0)}), "anticipation")
        self.assertIsNone(agent.methode_de_table({((16, 10), "hold"): (1, 0), ((16, 10), "hit"): (1, 0)}))
        self.assertIsNone(agent.methode_de_table({}))


class TestAvecLeMoteur(unittest.TestCase):
    def test_entrainement_puis_mesure_figee(self):
        random.seed(5)
        table = {}
        bilan = agent.jouer_mains(300, "TEST", "test", 0, table, RECOMPENSES, True,
                                  Limits(50, 60, 30, 60), random.Random(5), methode="anticipation")
        self.assertEqual(bilan["victoires"] + bilan["nulles"] + bilan["defaites"], 300)
        self.assertEqual(bilan["interruptions"], 0)
        # La table ne contient que des couples hold, et tous les totaux d'une même carte du
        # croupier ont le même nombre de visites (une par main où le croupier a joué).
        self.assertEqual(agent.methode_de_table(table), "anticipation")
        for croupier in range(2, 12):
            visites = {n for ((_, c), _), (n, _) in table.items() if c == croupier}
            self.assertEqual(len(visites), 1)
        # Rester à 20 vaut mieux que rester à 12, contre toute carte.
        for croupier in range(2, 12):
            self.assertGreater(agent.q_value(table, ((20, croupier), "hold")),
                               agent.q_value(table, ((12, croupier), "hold")))
        avant = copy.deepcopy(table)
        agent.jouer_mains(100, "TEST", "test", 0, table, RECOMPENSES, False,
                          Limits(50, 60, 30, 60), random.Random(6), methode="anticipation")
        self.assertEqual(table, avant)

    def test_trajectoire_garde_les_actions_jouees(self):
        random.seed(1)
        client = LocalClient(Limits(20, 60, 30, 60), seed=11)
        _, resultats, interrompue = agent.play_session(client, "test", 0, {}, RECOMPENSES, True, 20,
                                                       methode="anticipation")
        self.assertEqual((len(resultats), interrompue), (20, 0))


class TestConfiguration(unittest.TestCase):
    def test_a5_se_charge(self):
        cfg = agent.charger_config(RACINE / "configs" / "A5.json")
        self.assertEqual((cfg["methode"], cfg["etat"], cfg["epsilon"]), ("anticipation", "base", 0))

    def test_anticipation_refuse_un_autre_etat(self):
        cfg = json.loads((RACINE / "configs" / "A5.json").read_text(encoding="utf-8"))
        cfg["etat"] = "as"
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "invalide.json"
            chemin.write_text(json.dumps(cfg), encoding="utf-8")
            with self.assertRaises(SystemExit):
                agent.charger_config(chemin)


if __name__ == "__main__":
    unittest.main()
