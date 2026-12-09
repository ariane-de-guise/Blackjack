"""Tests des ajouts A4 de agent.py : Q-learning, exploration dirigée par les visites, état as+cartes.
Lancer depuis la racine : python -m unittest discover -s tests   (PYTHONPATH = jeu-fourni/src)
"""
import json
import random
import sys
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "jeu-fourni" / "src"))

from blackjack import Limits, LocalClient  # noqa: E402
import agent  # noqa: E402


def carte(rang):
    return {"rank": rang, "suit": "hearts"}


def observation(total, croupier, cartes, as_utilisable=False):
    return {"player_total": total, "dealer_upcard": carte(croupier), "player_usable_ace": as_utilisable,
            "player_cards": [carte(r) for r in cartes], "legal_actions": ["hit", "hold"]}


class TestEtatCartes(unittest.TestCase):
    def test_deux_cartes_et_plus(self):
        self.assertEqual(agent.state(observation(16, "K", ["10", "6"]), "as+cartes"), (16, 10, False, False))
        self.assertEqual(agent.state(observation(16, "K", ["4", "5", "7"]), "as+cartes"), (16, 10, False, True))

    def test_representation_retrouvee_apres_json(self):
        # Le 4e élément vrai/faux distingue as+cartes de as+compte (niveau entier), même après JSON.
        cartes = json.loads(json.dumps([16, 10, False, True]))
        self.assertEqual(agent.representation_de_table({(tuple(cartes), "hit"): (1, 0)}), "as+cartes")
        self.assertEqual(agent.representation_de_table({((16, 10, False, 1), "hit"): (1, 0)}), "as+compte")
        self.assertEqual(agent.representation_de_table({((16, 10, False, 0), "hit"): (1, 0)}), "as+compte")


class TestQLearning(unittest.TestCase):
    def test_derniere_decision_recoit_la_recompense(self):
        table = {}
        agent.update_q_learning(table, [((18, 10), "hold")], 1)
        self.assertEqual(table, {((18, 10), "hold"): (1, 1)})

    def test_hit_vise_le_meilleur_q_de_l_etat_suivant(self):
        # En (15, 10) le hold vaut +0,5 et le hit −1 : la cible du hit précédent est max = +0,5,
        # même si la main a été perdue en tirant (action d'exploration).
        table = {((15, 10), "hold"): (2, 1), ((15, 10), "hit"): (1, -1)}
        agent.update_q_learning(table, [((12, 10), "hit"), ((15, 10), "hit")], -1)
        self.assertEqual(table[((12, 10), "hit")], (1, 0.5))
        self.assertEqual(table[((15, 10), "hit")], (2, -2))

    def test_etat_suivant_inconnu_repli_sur_la_recompense(self):
        table = {}
        agent.update_q_learning(table, [((12, 10), "hit"), ((15, 10), "hold")], -1)
        # (15,10,hold) est mis à jour d'abord, puis sert de cible au hit : −1.
        self.assertEqual(table[((12, 10), "hit")], (1, -1))

    def test_moyenne_des_cibles(self):
        table = {}
        for r in (1, -1, 1, 1):
            agent.update_q_learning(table, [((20, 10), "hold")], r)
        self.assertEqual(agent.q_value(table, ((20, 10), "hold")), 0.5)


class TestExplorationDirigee(unittest.TestCase):
    def test_moins_visitee_sous_le_seuil(self):
        table = {((15, 6), "hold"): (100, 0), ((15, 6), "hit"): (3, 0)}
        self.assertEqual(agent.action_moins_visitee(table, (15, 6), ["hit", "hold"], 50), "hit")

    def test_aucune_au_dessus_du_seuil(self):
        table = {((15, 6), "hold"): (100, 0), ((15, 6), "hit"): (60, 0)}
        self.assertIsNone(agent.action_moins_visitee(table, (15, 6), ["hit", "hold"], 50))


class TestSeanceReelleA4(unittest.TestCase):
    def test_seance_q_learning_apprend_et_reste_legale(self):
        random.seed(1)
        table = {}
        client = LocalClient(Limits(30, 60, 30, 60), seed=7)
        _, resultats, interrompue = agent.play_session(
            client, "test", 0.25, table, {"win": 1, "tie": 0, "loss": -1}, True, 30,
            representation="as+cartes", methode="q_learning", min_visites=5)
        self.assertEqual((len(resultats), interrompue), (30, 0))
        self.assertTrue(table)
        for (etat, action), (n, s) in table.items():
            self.assertEqual(len(etat), 4)
            self.assertIs(type(etat[3]), bool)
            self.assertTrue(4 <= etat[0] <= 20)
            self.assertLessEqual(abs(s), n)

    def test_mesure_ne_modifie_pas_la_table(self):
        random.seed(2)
        table = {((16, 10, False, False), "hit"): (5, -2)}
        avant = dict(table)
        client = LocalClient(Limits(20, 60, 30, 60), seed=3)
        agent.play_session(client, "test", 0, table, {"win": 1, "tie": 0, "loss": -1}, False, 20,
                           representation="as+cartes", methode="q_learning", min_visites=1000)
        self.assertEqual(table, avant)


if __name__ == "__main__":
    unittest.main()
