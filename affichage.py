"""Affichage du joueur dans le terminal.

Fichier 100 % généré par IA (Claude, Anthropic). Il ne contient aucune logique
d'apprentissage : il ne fait que présenter ce que agent.py lui transmet.
"""

import os

# Couleurs du terminal (os.system("") les active dans la console Windows).
os.system("")
VERT, ROUGE, JAUNE, GRIS, GRAS, FIN = "\033[32m", "\033[31m", "\033[33m", "\033[90m", "\033[1m", "\033[0m"
ISSUES = {"win": f"{VERT}VICTOIRE{FIN}", "tie": f"{JAUNE}NUL{FIN}", "loss": f"{ROUGE}DÉFAITE{FIN}"}


def afficher_titre(nom, epsilon, rewards, points, mains_mesure, version):
    """Rappel de la configuration au début d'une expérience."""
    print(f"{GRAS}══ Configuration {nom} · epsilon = {epsilon:g} · récompenses {rewards} ══{FIN}")
    print(f"{GRIS}   mesures à {points} · {mains_mesure} mains par mesure · agent.py {version}{FIN}")


def afficher_point(nom, point, mesure, couples):
    """Une ligne par point de mesure : comptes, taux de victoire et vérification de la table."""
    v, n, d = mesure["victoires"], mesure["nulles"], mesure["defaites"]
    taux = 100 * v / (v + n + d)
    ok = f"{VERT}table identique{FIN}" if mesure["table_identique"] else f"{ROUGE}TABLE MODIFIÉE{FIN}"
    gain = 50 * (v - d) / (v + n + d)
    print(f"  {nom} │ {point:>7} mains │ {VERT}{v:>4} V{FIN} · {JAUNE}{n:>4} N{FIN} · {ROUGE}{d:>4} D{FIN}"
          f" │ {GRAS}{taux:5.1f} %{FIN} │ gain net {gain:+6.2f}/main │ interruptions {mesure['interruptions']}"
          f" │ {couples:>4} couples │ {ok}", flush=True)


def afficher_entete(titre, numero, total, epsilon):
    """En-tête d'une séance : mode, numéro et epsilon."""
    numero = f"{numero}/{total}" if total else numero
    print(f"\n{GRAS}══ {titre} · séance {numero} · epsilon = {epsilon:g} ══{FIN}")


def afficher_main(numero, croupier, observation, trajectory, outcome, reward):
    """Une ligne par main : décisions prises, totaux finaux et issue."""
    if trajectory:
        decisions = f"{' → '.join(f'{s[0]} {a}' for s, a in trajectory):<28}"
    else:
        decisions = f"{GRIS}{'(aucune décision)':<28}{FIN}"
    ligne = (f"  Main {numero:>2} │ croupier montre {croupier:>2} │ {decisions} │ "
             f"{observation['player_total']:>2} contre {observation['dealer_total']:>2} │ {ISSUES[outcome]}")
    if reward is not None:
        ligne += f" {GRIS}(R = {reward:+g}){FIN}"
    print(ligne)


def afficher_details(pairs, before, table, q_value):
    """Option --details : N,S avant -> après pour chaque couple mis à jour."""
    for p in pairs:
        print(f"{GRIS}         {p} : N,S {before[p]} -> {table[p]}, Q = {q_value(table, p):g}{FIN}")


def afficher_bilan_seance(observation, results):
    """Bilan d'une séance : victoires, nuls, défaites, réserve et raison de fin."""
    v, n, d = results.count("win"), results.count("tie"), results.count("loss")
    print(f"  {GRIS}──{FIN} {VERT}{v} V{FIN} · {JAUNE}{n} N{FIN} · {ROUGE}{d} D{FIN}"
          f"  · réserve {observation['bankroll']}  · fin : {observation['end_reason']}")


def afficher_verification(identique):
    """Résultat de la comparaison de la table avant et après la mesure."""
    couleur = VERT if identique else ROUGE
    print(f"\n{couleur}{GRAS}Table identique après la mesure : {identique}{FIN}")


def afficher_table(table):
    """Table apprise en colonnes alignées, Q coloré selon son signe."""
    print(f"\n{GRAS}══ Table apprise ({len(table)} couples) ══{FIN}")
    print(f"  {'état':<10} {'action':<7} {'N':>3} {'S':>4} {'Q':>6}")
    for (s, action), (n, total) in sorted(table.items()):
        q = total / n
        couleur = VERT if q > 0 else ROUGE if q < 0 else JAUNE
        print(f"  {str(s):<10} {action:<7} {n:>3} {total:>4} {couleur}{q:>6.2f}{FIN}")
