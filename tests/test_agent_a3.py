"""Tests des ajouts A3 de agent.py : état avec as et comptage, mémoire des cartes, références,
epsilon décroissant et compatibilité avec A1/A2.
Lancer depuis la racine : python -m unittest discover -s tests   (PYTHONPATH = jeu-fourni/src)
"""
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


def evenement(numero, rang, shoe="s1"):
    return {"event_id": str(numero), "shoe_id": shoe, "hand_id": "h", "owner": "player", "card": carte(rang)}


def observation(total, croupier, as_utilisable=False, shoe="s1", evenements=()):
    return {"player_total": total, "dealer_upcard": carte(croupier), "player_usable_ace": as_utilisable,
            "shoe_id": shoe, "visible_events": list(evenements), "legal_actions": ["hit", "hold"]}


class TestEtat(unittest.TestCase):
    def test_base_inchangee_pour_a1_a2(self):
        self.assertEqual(agent.state(observation(17, "K", True)), (17, 10))

    def test_as_distingue_17_souple_et_dur(self):
        souple = agent.state(observation(17, "9", True), "as")
        dur = agent.state(observation(17, "9", False), "as")
        self.assertEqual(souple, (17, 9, True))
        self.assertNotEqual(souple, dur)

    def test_as_plus_compte(self):
        memoire = agent.MemoireCartes()
        memoire.observer(observation(12, "5", evenements=[evenement(i, "5") for i in range(1, 6)]))
        self.assertEqual(agent.state(observation(12, "5"), "as+compte", memoire), (12, 5, False, 2))


class TestMemoire(unittest.TestCase):
    def test_event_id_compte_une_seule_fois(self):
        memoire = agent.MemoireCartes()
        obs = observation(12, "5", evenements=[evenement(1, "2"), evenement(2, "K")])
        memoire.observer(obs)
        memoire.observer(obs)  # réponse relue : aucun nouveau comptage
        self.assertEqual((memoire.compte, len(memoire.vus)), (0, 2))

    def test_vidage_au_changement_de_paquet(self):
        memoire = agent.MemoireCartes()
        memoire.observer(observation(12, "5", evenements=[evenement(1, "2"), evenement(2, "3")]))
        self.assertEqual(memoire.compte, 2)
        memoire.observer(observation(12, "5", shoe="s2", evenements=[evenement(3, "K", "s2")]))
        self.assertEqual((memoire.shoe_id, memoire.compte, len(memoire.vus)), ("s2", -1, 1))

    def test_niveaux_bornes(self):
        memoire = agent.MemoireCartes()
        self.assertEqual(memoire.niveau(), 0)
        memoire.observer(observation(12, "5", evenements=[evenement(i, "A") for i in range(1, 11)]))
        self.assertEqual(memoire.niveau(), -2)


class TestReferencesEtEpsilon(unittest.TestCase):
    def test_strategie_base(self):
        sb = agent.politique_strategie_base
        self.assertEqual(sb(observation(16, "6")), "hold")
        self.assertEqual(sb(observation(16, "7")), "hit")
        self.assertEqual(sb(observation(12, "3")), "hit")
        self.assertEqual(sb(observation(18, "9", True)), "hit")
        self.assertEqual(sb(observation(18, "8", True)), "hold")
        self.assertEqual(agent.politique_fixe17(observation(16, "6")), "hit")

    def test_epsilon_constant_sans_decroissance(self):
        self.assertEqual(agent.calendrier_epsilon({"epsilon": 0.25})(10**6), 0.25)

    def test_epsilon_decroissant(self):
        eps = agent.calendrier_epsilon({"epsilon": 0.25, "epsilon_decroissance": {"constante": 100000}})
        self.assertEqual(eps(0), 0.25)
        self.assertAlmostEqual(eps(100000), 0.125)
        self.assertLess(eps(10**6), 0.03)

    def test_representation_de_table(self):
        self.assertEqual(agent.representation_de_table({((12, 5), "hit"): (1, 1)}), "base")
        self.assertEqual(agent.representation_de_table({((12, 5, True, 0), "hit"): (1, 1)}), "as+compte")


class TestSeanceReelle(unittest.TestCase):
    def test_seance_a3_apprend_et_reste_legale(self):
        random.seed(1)
        table = {}
        client = LocalClient(Limits(20, 60, 30, 60), seed=7)
        _, resultats, interrompue = agent.play_session(
            client, "test", 0.5, table, {"win": 1, "tie": 0, "loss": -1}, True, 20,
            representation="as+compte")
        self.assertEqual(len(resultats), 20)
        self.assertEqual(interrompue, 0)
        self.assertTrue(table)
        for (etat, action), (n, s) in table.items():
            self.assertEqual(len(etat), 4)
            self.assertIn(action, ("hit", "hold"))
            self.assertTrue(4 <= etat[0] <= 20 and -2 <= etat[3] <= 2)
            self.assertLessEqual(abs(s), n)


if __name__ == "__main__":
    unittest.main()
