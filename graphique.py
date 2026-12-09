"""Tracer les courbes A1/A2/B1/B2 depuis mes-resultats.csv (repris de demo.py, dossier 38-Graphique-ESC).
Entrée : CSV UTF-8 avec configuration, mains_entrainement, victoires, nulles, defaites.
Sortie : mes-resultats.png à côté du CSV, puis affichage de la figure.
"""
import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt

chemin_csv = Path(__file__).with_name('mes-resultats.csv')
with chemin_csv.open(encoding='utf-8', newline='') as fichier:
    lignes = list(csv.DictReader(fichier))

fig, ax = plt.subplots(figsize=(10, 5.5), layout='constrained')
for nom, couleur, marqueur in [('A1', '#223451', 'o'), ('A2', '#2F9E99', 's'), ('B1', '#D9822B', '^'), ('B2', '#8E44AD', 'D')]:
    mesures = sorted((l for l in lignes if l['configuration'] == nom),
                     key=lambda l: int(l['mains_entrainement']))
    if not mesures:
        continue
    x = [int(l['mains_entrainement']) for l in mesures]
    taux = [100 * int(l['victoires']) /
            sum(int(l[c]) for c in ['victoires', 'nulles', 'defaites']) for l in mesures]
    ax.plot(x, taux, label=nom, color=couleur, marker=marqueur)

ax.set(title='ESC Blackjack — A1, A2, B1 et B2 · 500 mains de mesure par point (epsilon = 0, sans apprentissage)',
       xlabel="Mains d’entraînement", ylabel='Taux de victoire en mesure (%)',
       xticks=[0, 2000, 4000, 6000, 8000, 10000], ylim=(0, 100))
ax.grid(alpha=0.25)
ax.legend(title='Configuration')
fig.savefig(chemin_csv.with_suffix('.png'), dpi=160)
if '--sans-affichage' not in sys.argv:
    plt.show()

print('Graphique créé : ' + chemin_csv.with_suffix('.png').name)
