"""Tests de mises.py (mise variable du concours) et du branchement de la mise dans concours.py.
Lancer depuis la racine : python -m unittest discover -s tests   (PYTHONPATH = jeu-fourni/src)
"""
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "jeu-fourni" / "src"))

import agent  # noqa: E402
import concours  # noqa: E402
import connexion_blackjack  # noqa: E402
import mises  # noqa: E402


def carte(rang):
    return {"rank": rang, "suit": "hearts"}


def memoire_avec(rangs):
    memoire = agent.MemoireCartes()
    memoire.observer({"shoe_id": "p", "visible_events": [
        {"event_id": str(i), "shoe_id": "p", "hand_id": "m", "owner": "player", "card": carte(r)}
        for i, r in enumerate(rangs)]})
    return memoire


# Table d'avantage fictive : le niveau −1 perd (40 % de victoires), le niveau +1 gagne (60 %).
COMPTES = {-1: (400, 0, 600), 1: (600, 0, 400)}


class TestNiveau(unittest.TestCase):
    def test_paquet_neuf(self):
        self.assertEqual(mises.niveau_avantage(agent.MemoireCartes()), 0)

    def test_petites_cartes_sorties_niveau_positif(self):
        # Six petites cartes sorties : compte +6, 46 cartes restantes, compte vrai 6,8 → niveau 3.
        self.assertEqual(mises.niveau_avantage(memoire_avec(["2", "3", "4", "5", "6", "2"])), 3)

    def test_grandes_cartes_sorties_niveau_negatif(self):
        self.assertEqual(mises.niveau_avantage(memoire_avec(["K", "Q", "A", "10", "J", "A"])), -3)

    def test_niveau_borne(self):
        self.assertEqual(mises.niveau_avantage(memoire_avec(["5"] * 4 + ["4"] * 4 + ["6"] * 4 + ["3"] * 4)), 6)

    def test_paquet_bientot_renouvele(self):
        # 35 cartes sorties : il en reste 17, la prochaine main aura un paquet neuf.
        rangs = (["2", "3", "4", "5", "6"] * 4 + ["7", "8", "9"] * 4 + ["K", "Q", "J"])
        self.assertEqual(len(rangs), 35)
        self.assertEqual(mises.niveau_avantage(memoire_avec(rangs)), 0)


class TestPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.esperance = mises.planifier(COMPTES, "esperance", mains=20)
        cls.cible = mises.planifier(COMPTES, "cible:600", mains=20)

    def test_esperance_mise_forte_si_avantage(self):
        self.assertEqual(mises.choisir_mise(self.esperance, 1, 500, 1), 100)
        self.assertEqual(mises.choisir_mise(self.esperance, 1, 500, -1), 25)

    def test_dernier_calcul_a_la_main(self):
        # Une main restante, solde 500, niveau +1 : miser 100 vaut 0,6 × 600 + 0,4 × 400 = 520.
        # Vérifié indirectement : toute mise plus petite vaut moins (505, 510, 515).
        for mise, attendu in ((25, 505), (50, 510), (75, 515), (100, 520)):
            self.assertAlmostEqual(0.6 * (500 + mise) + 0.4 * (500 - mise), attendu)

    def test_mise_limitee_par_le_solde(self):
        self.assertEqual(mises.choisir_mise(self.esperance, 5, 60, 1), 50)
        self.assertEqual(mises.choisir_mise(self.esperance, 5, 25, 1), 25)
        self.assertIsNone(mises.choisir_mise(self.esperance, 5, 20, 1))

    def test_niveau_inconnu_reprend_le_plus_proche(self):
        self.assertEqual(mises.choisir_mise(self.esperance, 3, 500, 6), mises.choisir_mise(self.esperance, 3, 500, 1))
        self.assertEqual(mises.choisir_mise(self.esperance, 3, 500, -6), mises.choisir_mise(self.esperance, 3, 500, -1))

    def test_cible_atteinte_mise_minimale(self):
        # Solde déjà très au-dessus de la cible : on ne risque plus rien de trop.
        self.assertEqual(mises.choisir_mise(self.cible, 1, 1000, 1), 25)

    def test_cible_derniere_main_mise_juste_suffisante(self):
        # Une main restante, solde 550, cible 600 : il faut gagner au moins 50; la plus petite mise
        # qui suffit est gardée.
        self.assertEqual(mises.choisir_mise(self.cible, 1, 550, -1), 50)

    def test_mains_restantes_hors_plan(self):
        self.assertEqual(mises.choisir_mise(self.esperance, 5000, 500, 1), mises.choisir_mise(self.esperance, 20, 500, 1))

    def test_objectif_inconnu(self):
        with self.assertRaises(SystemExit):
            mises.planifier(COMPTES, "autre", mains=1)


class TestAvecLeMoteur(unittest.TestCase):
    def test_mains_reglees_avec_une_table_a5(self):
        random.seed(3)
        table = {}
        agent.jouer_mains(200, "TEST", "test", 0, table, mises.RECOMPENSES, True,
                          mises.Limits(50, 60, 30, 60), random.Random(3), methode="anticipation")
        avant = dict(table)
        source = mises.mains_reglees(table, random.Random(4))
        vues = [next(source) for _ in range(150)]
        source.close()
        self.assertEqual(table, avant)  # la table jouée reste figée
        self.assertTrue(all(-6 <= niveau <= 6 and issue in ("win", "tie", "loss") for niveau, issue in vues))
        self.assertEqual(vues[0][0], 0)  # première main d'une séance : paquet neuf

    def test_addition_des_comptes(self):
        total = mises.additionner([{0: [1, 2, 3], 1: [1, 0, 0]}, {0: [10, 20, 30]}])
        self.assertEqual(total, {0: [11, 22, 33], 1: [1, 0, 0]})
        self.assertAlmostEqual(mises.avantage_de(total, 0), (11 - 33) / 66)


class ClientSansMise:
    def start_hand(self, session_id, expected_revision, request_id):
        return ("sans", session_id, expected_revision)


class ClientAvecMise:
    def start_hand(self, session_id, expected_revision, request_id, bet=None):
        return ("avec", bet)


class TestMiseAuConcours(unittest.TestCase):
    OBSERVATION = {"session_id": "s", "revision": 4, "bankroll": 60,
                   "limits": {"max_hands": 1000, "hands_settled": 990}}

    def test_parametre_de_mise(self):
        self.assertIsNone(concours.parametre_de_mise(ClientSansMise()))
        self.assertEqual(concours.parametre_de_mise(ClientAvecMise()), "bet")

    def test_demarrer_main(self):
        self.assertEqual(concours.demarrer_main(ClientSansMise(), self.OBSERVATION), ("sans", "s", 4))
        self.assertEqual(concours.demarrer_main(ClientAvecMise(), self.OBSERVATION, 75), ("avec", 75))
        self.assertEqual(concours.demarrer_main(ClientAvecMise(), self.OBSERVATION), ("avec", None))

    def test_mise_fixe_limitee_par_le_solde(self):
        mise_de = concours.strategie_de_mise(mise_fixe=100)
        self.assertEqual(mise_de(self.OBSERVATION, None), 60)
        self.assertIsNone(concours.strategie_de_mise())
        with self.assertRaises(SystemExit):
            concours.strategie_de_mise(mise_fixe=10)


class TestPartieAvecLeMoteurRegleCommeLeConcours(unittest.TestCase):
    """Le moteur local 1.1.0 accepte start_hand(..., stake=N) et a un profil de règles du concours :
    la boucle de concours.py est essayée de bout en bout, sans serveur."""

    def jouer(self, mise_de, graine=12):
        random.seed(graine)
        client = mises.ClientConcoursLocal(seed=graine)
        observation = client.create_session("test", "test", "creation")
        lignes = []
        table = {((total, croupier), "hold"): (1, 0) for total in range(4, 22) for croupier in range(2, 12)}
        avant = dict(table)
        finale = concours.executer_agent(client, observation, table, None, False, mise_de,
                                         afficher=lambda *a: lignes.append(" ".join(map(str, a))))
        self.assertEqual(table, avant)  # jouée figée
        return observation, finale, lignes

    def test_parametre_de_mise_du_moteur_local(self):
        self.assertEqual(concours.parametre_de_mise(mises.ClientConcoursLocal()), "stake")
        self.assertEqual(concours.parametre_de_mise(mises.LocalClient(mises.LIMITES)), "stake")

    def test_depart_du_concours(self):
        client = mises.ClientConcoursLocal(seed=1)
        observation = client.create_session("test", "test", "creation")
        self.assertEqual((observation["bankroll"], observation["settled_bankroll"]), (500, 500))
        self.assertEqual(observation["limits"]["max_hands"], 1000)
        self.assertEqual(observation["ruleset_id"], "concours-blackjack-a26-v1")

    def test_mise_envoyee_et_reglee(self):
        client = mises.ClientConcoursLocal(seed=1)
        observation = client.create_session("test", "test", "creation")
        observation = concours.demarrer_main(client, observation, 75)
        while observation["legal_actions"]:
            observation = client.act(observation["session_id"], "hold", observation["revision"], "rester")
        resultat = observation["result"]
        self.assertEqual(resultat["stake"], 75)
        self.assertIn(resultat["net_gain"], (75, 0, -75))
        self.assertEqual(observation["settled_bankroll"], 500 + resultat["net_gain"])

    def test_partie_complete_mise_fixe_25(self):
        depart, finale, lignes = self.jouer(concours.strategie_de_mise(mise_fixe=25))
        self.assertIn(finale["end_reason"], ("ruin", "hand_limit"))
        self.assertEqual(finale["settled_bankroll"] % 25, 0)
        mains = [ligne for ligne in lignes if ligne.startswith("Main")]
        self.assertEqual(len(mains), finale["limits"]["hands_settled"])
        self.assertTrue(all("mise  25" in ligne for ligne in mains))
        if finale["end_reason"] == "ruin":  # ruine sous 25 GP après une mise explicite
            self.assertLess(finale["settled_bankroll"], 25)

    def test_partie_complete_sans_mise_explicite(self):
        depart, finale, lignes = self.jouer(None)
        mains = [ligne for ligne in lignes if ligne.startswith("Main")]
        self.assertTrue(all("mise  50" in ligne for ligne in mains))
        if finale["end_reason"] == "ruin":  # ruine sous 50 GP sans mise explicite
            self.assertLess(finale["settled_bankroll"], 50)

    def test_partie_complete_avec_le_plan(self):
        plans = mises.planifier(COMPTES, "esperance")

        def mise_de(observation, memoire):
            limites = observation["limits"]
            return mises.choisir_mise(plans, limites["max_hands"] - limites["hands_settled"],
                                      observation["bankroll"], mises.niveau_avantage(memoire))
        depart, finale, lignes = self.jouer(mise_de)
        self.assertIn(finale["end_reason"], ("ruin", "hand_limit"))
        mains = [ligne for ligne in lignes if ligne.startswith("Main")]
        self.assertEqual(len(mains), finale["limits"]["hands_settled"])


class ClientConcoursHorsLigne(connexion_blackjack.LocalClient):
    """Le vrai client du concours (validation du contrat, journal de reprise), dont seul l'envoi
    réseau est remplacé par le moteur local réglé comme le concours. Aucun appel au serveur."""

    def __init__(self, journal, seed, local=None):
        super().__init__("cle-de-test", journal_path=journal)
        # `local` joue le rôle du serveur : le partager entre deux clients imite deux lancements.
        self.local = local or mises.ClientConcoursLocal(seed=seed)
        self.envoyes = []

    def _send(self, method, path, payload, session_id):
        if method == "GET" and path.endswith("/me/active-run"):
            # Partie active connue du « serveur » : la dernière créée, si elle n'est pas terminée.
            derniere = getattr(self.local, "derniere", None)
            active = derniere is not None and self.local.observe(derniere)["session_status"] == "active"
            return {"session_id": derniere if active else None}
        if method == "GET":
            return connexion_blackjack.validate(self.local.observe(session_id))
        self.envoyes.append((path, payload))
        champs = {k: v for k, v in payload.items() if k != "protocol_version"}
        service = self.local._service
        commande = {"hands": "start", "actions": "act", "close": "close"}.get(path.rsplit("/", 1)[-1], "create")
        observation = connexion_blackjack.validate(mises.unwrap(service.command("local", commande, payload, session_id)))
        if commande == "create":
            self.local.derniere = observation["session_id"]
        return observation


class TestClientDuConcours(unittest.TestCase):
    """Client du concours publié avec les règles de mise (connexion_blackjack.py du 2026-11-25)."""

    def commande(self, mise):
        return {"operation": "start", "session_id": "a" * 32,
                "payload": {"protocol_version": connexion_blackjack.PROTOCOL, "request_id": "r1",
                            "expected_revision": 0, "stake": mise}}

    def test_contrat_accepte_les_mises_de_25_a_100(self):
        for mise in (25, 63, 100):
            connexion_blackjack.validate_command(self.commande(mise))
        for mise in (24, 101, "50", True):
            with self.assertRaises(ValueError):
                connexion_blackjack.validate_command(self.commande(mise))

    def test_observation_locale_conforme_au_contrat(self):
        client = mises.ClientConcoursLocal(seed=3)
        observation = client.create_session("test", "test", "creation")
        connexion_blackjack.validate(observation)
        observation = client.start_hand(observation["session_id"], observation["revision"], "main", stake=25)
        while observation["legal_actions"]:
            observation = client.act(observation["session_id"], "hold", observation["revision"], "rester")
        connexion_blackjack.validate(observation)  # un solde de 475 ou 525 est accepté
        self.assertEqual(observation["settled_bankroll"] % 25, 0)

    def test_partie_complete_par_le_client_du_concours(self):
        random.seed(8)
        with tempfile.TemporaryDirectory() as dossier:
            client = ClientConcoursHorsLigne(Path(dossier) / "reprise.json", seed=8)
            self.assertEqual(concours.parametre_de_mise(client), "stake")
            observation = client.create_session("esc-concours", "test", "creation")
            table = {((total, croupier), "hold"): (1, 0) for total in range(4, 22) for croupier in range(2, 12)}
            lignes = []
            finale = concours.executer_agent(client, observation, table, None, False,
                                             concours.strategie_de_mise(mise_fixe=100),
                                             afficher=lambda *a: lignes.append(" ".join(map(str, a))))
            client.close()
        self.assertIn(finale["end_reason"], ("ruin", "hand_limit"))
        departs = [charge for chemin, charge in client.envoyes if chemin.endswith("/hands")]
        self.assertEqual(len(departs), finale["limits"]["hands_settled"])
        # Chaque distribution a porté une mise explicite, jamais plus que le solde.
        self.assertTrue(all(25 <= charge["stake"] <= 100 for charge in departs))
        self.assertEqual(departs[0]["stake"], 100)


class TestSerieDeParties(unittest.TestCase):
    """Option --parties de concours.py, hors ligne (vrai client, envoi remplacé par le moteur local)."""

    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        self.addCleanup(self.dossier.cleanup)
        racine = Path(self.dossier.name)
        self.table = racine / "essai-table.json"
        self.table.write_text(json.dumps(
            [{"etat": [total, croupier], "action": "hold", "N": 1, "S": 0}
             for total in range(4, 22) for croupier in range(2, 12)]), encoding="utf-8")
        self.journal = racine / "parties.csv"
        self.clients = []
        self.lignes = []
        self.serveur = mises.ClientConcoursLocal(seed=8)

    def fabrique(self, cle):
        client = ClientConcoursHorsLigne(Path(self.dossier.name) / "reprise.json", seed=8, local=self.serveur)
        self.clients.append(client)
        return client

    def jouer(self, **options):
        random.seed(8)
        return concours.main("cle-de-test", chemin_table=self.table, apprendre=False,
                             mise_de=concours.strategie_de_mise(mise_fixe=100), description_mise="fixe 100",
                             journal_parties=self.journal, fabrique_client=self.fabrique,
                             afficher=lambda *a: self.lignes.append(" ".join(map(str, a))), **options)

    def creations(self):
        return sum(1 for client in self.clients for chemin, _ in client.envoyes if chemin.endswith("/sessions"))

    def test_trois_parties_d_affilee(self):
        soldes = self.jouer(parties=3)
        self.assertEqual(len(soldes), 3)
        self.assertEqual(self.creations(), 3)  # trois parties créées, donc trois tentatives
        lignes_csv = self.journal.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lignes_csv), 4)  # en-tête + une ligne par partie
        self.assertTrue(lignes_csv[1].endswith(("ruin", "hand_limit")))
        self.assertTrue(any("Bilan : 3 partie(s) terminée(s) sur 3" in ligne for ligne in self.lignes))
        self.assertEqual(json.loads(self.table.read_text(encoding="utf-8"))[0]["N"], 1)  # table figée

    def test_sans_option_une_seule_partie_et_pas_de_bilan(self):
        soldes = self.jouer()
        self.assertEqual((len(soldes), self.creations()), (1, 1))
        self.assertFalse(any("Bilan" in ligne for ligne in self.lignes))

    def test_partie_finie_non_remplacee_sans_parties(self):
        self.jouer()                      # première partie, terminée
        soldes = self.jouer()             # même journal de reprise : la partie finie est relue
        self.assertEqual(soldes, [])
        self.assertEqual(self.creations(), 1)  # aucune nouvelle tentative
        self.assertTrue(any("Run terminée" in ligne for ligne in self.lignes))

    def test_serie_apres_une_partie_finie_en_lance_de_nouvelles(self):
        self.jouer()
        soldes = self.jouer(parties=2)
        self.assertEqual(len(soldes), 2)
        self.assertEqual(self.creations(), 3)

    def test_erreur_en_cours_de_serie_garde_le_bilan(self):
        fabrique = self.fabrique

        def fabrique_limitee(cle):
            client = fabrique(cle)
            creer = client.create_session
            compte = {"n": 0}

            def create_session(*arguments):
                compte["n"] += 1
                if compte["n"] > 2:
                    raise connexion_blackjack.GameError("daily_quota_exhausted")
                return creer(*arguments)
            client.create_session = create_session
            return client
        self.fabrique = fabrique_limitee
        with self.assertRaises(connexion_blackjack.GameError):
            self.jouer(parties=5)
        self.assertTrue(any("Bilan : 2 partie(s) terminée(s) sur 5" in ligne for ligne in self.lignes))
        self.assertEqual(len(self.journal.read_text(encoding="utf-8").splitlines()), 3)


if __name__ == "__main__":
    unittest.main()
