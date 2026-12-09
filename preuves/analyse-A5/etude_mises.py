"""Étude de la mise variable du concours (25 à 100 GP) : quel indicateur prédit l'avantage de la
prochaine main, et que donne chaque règle de mise sur 1 000 mains à partir de 500 GP ?
Simulateur maison, jeu de la main par le modèle A5 (« none » de regret.py)."""
import math
import random
import sys
import time
from multiprocessing import Pool

from plafond import DECK, basic  # etude_mises.py : étude préalable de la mise (simulateur maison)
from regret import Model, hilo

BASE = [0, 4 / 52, 4 / 52, 4 / 52, 4 / 52, 4 / 52, 4 / 52, 4 / 52, 4 / 52, 4 / 52, 16 / 52]


class Sim:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.pos, self.deck, self.c, self.n = 52, [], None, 0

    def avant_main(self):
        if 52 - self.pos < 18:
            self.deck = DECK[:]
            self.rng.shuffle(self.deck)
            self.pos = 0
            self.c = [0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 16]
            self.n = 52
        return self.c, self.n

    def main(self, policy, model=None):
        deck, c = self.deck, self.c
        pos, n = self.pos, self.n
        p1, up, p2, hole = deck[pos:pos + 4]
        pos += 4
        for x in (p1, up, p2):
            c[x] -= 1
        n -= 3
        h, ace = p1 + p2, p1 == 1 or p2 == 1
        pnat = ace and h == 11
        dnat = (up == 1 and hole == 10) or (up == 10 and hole == 1)
        res = None
        if pnat or dnat:
            res = 0 if (pnat and dnat) else (1 if pnat else -1)
        else:
            while True:
                soft = ace and h + 10 <= 21
                best = h + 10 if soft else h
                if best == 21:
                    break
                if best <= 11 or (soft and best <= 16):
                    hit = True
                else:
                    hit = policy(h, ace, up, c, n)
                if not hit:
                    break
                x = deck[pos]
                pos += 1
                c[x] -= 1
                n -= 1
                h += x
                ace = ace or x == 1
                if h > 21:
                    res = -1
                    break
        if res is None:
            ckey, nkey = c[:], n
            c[hole] -= 1
            n -= 1
            best = h + 10 if ace and h + 10 <= 21 else h
            dh, dace = up + hole, up == 1 or hole == 1
            while True:
                dbest = dh + 10 if dace and dh + 10 <= 21 else dh
                if dbest >= 17:
                    break
                x = deck[pos]
                pos += 1
                c[x] -= 1
                n -= 1
                dh += x
                dace = dace or x == 1
            res = 1 if dbest > 21 or best > dbest else (0 if best == dbest else -1)
            if model is not None:
                model.learn(up, ckey, nkey, dbest - 17 if dbest <= 21 else 5)
        else:
            c[hole] -= 1
            n -= 1
        self.pos, self.n = pos, n
        return res


def modele_a5(sim, mains=150000):
    model = Model("none", exact_draw=False)
    for _ in range(mains):
        sim.avant_main()
        sim.main(basic, model)
    return model


def niveau_hilo(c, n):
    return max(-12, min(12, math.floor(hilo(c, n) + 0.5)))


def traits(c, n):
    return [1.0] + [c[r] / n - BASE[r] for r in range(2, 11)]  # as omis : les fractions somment à 1


def apprendre(args):
    seed, mains = args
    sim = Sim(seed)
    model = modele_a5(sim)
    tab = {}
    k = 10
    xtx = [[0.0] * k for _ in range(k)]
    xty = [0.0] * k
    for _ in range(mains):
        c, n = sim.avant_main()
        niv = niveau2(c, n)
        x = traits(c, n)
        res = sim.main(model.policy)
        a = tab.setdefault(niv, [0, 0, 0, 0])
        a[0] += 1
        a[1] += res
        a[2 if res > 0 else 3] += res != 0
        for i in range(k):
            xi = x[i]
            xty[i] += xi * res
            row = xtx[i]
            for j in range(k):
                row[j] += xi * x[j]
    return tab, xtx, xty


def resoudre(a, b):
    k = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for i in range(k):
        m[i][i] += 1e-9
        piv = max(range(i, k), key=lambda r: abs(m[r][i]))
        m[i], m[piv] = m[piv], m[i]
        for r in range(k):
            if r != i:
                f = m[r][i] / m[i][i]
                for cc in range(i, k + 1):
                    m[r][cc] -= f * m[i][cc]
    return [m[i][k] / m[i][i] for i in range(k)]


def niveau2(c, n):
    return max(-6, min(6, math.floor(hilo(c, n) / 2 + 0.5)))


# nom : (source de l'avantage, mise basse, mise haute, seuil d'avantage, cible éventuelle)
REGLES = {
    "fixe50": (None, 50, 50, 0, None), "fixe25": (None, 25, 25, 0, None), "fixe100": (None, 100, 100, 0, None),
    "h2 25/100 >0": ("h", 25, 100, 0.0, None), "lin 25/100 >0": ("l", 25, 100, 0.0, None),
    "h2 25/100 >-2%": ("h", 25, 100, -0.02, None), "h2 25/100 >-3%": ("h", 25, 100, -0.03, None),
    "h2 25/100 >-4%": ("h", 25, 100, -0.04, None), "h2 25/100 >-5%": ("h", 25, 100, -0.05, None),
    "h2 50/100 >0": ("h", 50, 100, 0.0, None), "h2 50/100 >-3%": ("h", 50, 100, -0.03, None),
    "audace<1500": ("h", 25, 100, -0.04, 1500), "audace<1000": ("h", 25, 100, -0.04, 1000),
    "fixe100<1500": ("h", 100, 100, 0.0, 1500),
    "dp esperance": None, "dp cible 1000": None, "dp cible 2000": None, "dp racine": None, "dp carre": None,
}


def mise(regle, solde, e_hilo, e_lin):
    source, basse, haute, seuil, cible = REGLES[regle]
    if cible is not None and solde >= cible:
        basse, haute, seuil = 25, 100, 0.0
    e = e_lin if source == "l" else e_hilo
    return min(haute if e > seuil else basse, solde)


BMAX, NIV = 480, 13
OBJECTIFS = {"dp esperance": lambda b: 25.0 * b, "dp cible 1000": lambda b: 1.0 if b >= 40 else 0.0,
             "dp cible 2000": lambda b: 1.0 if b >= 80 else 0.0, "dp racine": lambda b: (25.0 * b) ** 0.5,
             "dp carre": lambda b: (25.0 * b) ** 2}


def planifier(tab, utilite, mains=1000):
    """Programmation dynamique : mise optimale selon (mains restantes, solde, niveau), niveaux tirés
    indépendamment selon leur fréquence apprise. Soldes en unités de 25 GP."""
    total = sum(v[0] for v in tab.values())
    niveaux = []
    for niv in range(-6, 7):
        v = tab.get(niv)
        if v:
            niveaux.append((niv + 6, v[0] / total, v[2] / v[0], v[3] / v[0]))
    V = [utilite(b) for b in range(BMAX + 5)]
    plans = [None] * (mains + 1)
    for k in range(1, mains + 1):
        plan = bytearray((BMAX + 1) * NIV)
        W = V[:]
        for b in range(1, BMAX + 1):
            vb = V[b]
            tot = 0.0
            base = b * NIV
            for idx, pi, pw, pl in niveaux:
                pt = 1.0 - pw - pl
                best, arg = -1e300, 1
                for bet in (1, 2, 3, 4):
                    if bet > b:
                        break
                    q = pw * V[b + bet] + pt * vb + pl * V[b - bet]
                    if q > best + 1e-12:
                        best, arg = q, bet
                tot += pi * best
                plan[base + idx] = arg
            W[b] = tot
        for b in range(BMAX + 1, BMAX + 5):
            W[b] = W[BMAX] + (utilite(b) - utilite(BMAX))
        V = W
        plans[k] = plan
    return plans


def concours(args):
    seed, parties, tab, w = args
    sim = Sim(seed)
    model = modele_a5(sim)
    q_hilo = {niv: v[1] / v[0] for niv, v in tab.items()}
    plans = {nom: planifier(tab, u) for nom, u in OBJECTIFS.items()}
    out = {r: [] for r in REGLES}
    stats = {r: [0, 0.0] for r in REGLES}  # mains jouées, gain total
    for _ in range(parties):
        soldes = {r: 500 for r in REGLES}
        sim.pos = 52
        for reste in range(1000, 0, -1):
            actives = [r for r in REGLES if soldes[r] >= 25]
            if not actives:
                break
            c, n = sim.avant_main()
            niv = niveau2(c, n)
            e_h = q_hilo.get(niv, -1.0)
            x = traits(c, n)
            e_l = sum(wi * xi for wi, xi in zip(w, x))
            res = sim.main(model.policy)
            for r in actives:
                if r in plans:
                    b = 25 * plans[r][reste][(soldes[r] // 25) * NIV + niv + 6] if soldes[r] // 25 <= BMAX else 25
                else:
                    b = mise(r, soldes[r], e_h, e_l)
                soldes[r] += b * res
                stats[r][0] += 1
                stats[r][1] += b * res
        for r in REGLES:
            out[r].append(soldes[r])
    return out, stats


if __name__ == "__main__":
    mains, parties = int(sys.argv[1]), int(sys.argv[2])
    t = time.time()
    P = 18
    with Pool(P) as pool:
        res = pool.map(apprendre, [(100 + i, mains) for i in range(P)])
        tab = {}
        k = 10
        xtx = [[0.0] * k for _ in range(k)]
        xty = [0.0] * k
        for tb, a, b in res:
            for niv, vals in tb.items():
                e = tab.setdefault(niv, [0, 0, 0, 0])
                for i in range(4):
                    e[i] += vals[i]
            for i in range(k):
                xty[i] += b[i]
                for j in range(k):
                    xtx[i][j] += a[i][j]
        w = resoudre(xtx, xty)
        total = sum(v[0] for v in tab.values())
        print(f"apprentissage : {total} mains, {time.time()-t:.0f} s")
        print("niveau Hi-Lo : part des mains, avantage moyen (en mises)")
        for niv in sorted(tab):
            nn, s = tab[niv][:2]
            print(f"  {niv:+3d} : {100*nn/total:5.2f} %  {100*s/nn:+6.2f} %  (N = {nn})")
        print("régression : constante", f"{100*w[0]:+.2f} %", "poids par carte retirée (en % pour un paquet de 52) :")
        # effet d'ôter une carte de valeur r sur un paquet complet ≈ −(w_r − moyenne pondérée)/51
        wr = [0.0] + w[1:]  # as = 0 par référence
        moy = sum(BASE[r + 1] * wr[r] for r in range(10))
        print("  ", " ".join(f"{('A' if r == 0 else r + 1)}:{-100*(wr[r]-moy)/51:+.2f}" for r in range(10)))
        res = pool.map(concours, [(900 + i, parties, tab, w) for i in range(P)])
    print(f"\nconcours simulé : {P*parties} parties de 1 000 mains, 500 GP au départ, ruine sous 25 GP")
    print(f"{'règle':<16} {'moyenne':>8} {'ruine':>7} {'≥500':>6} {'≥1000':>6} {'P90':>6} {'P99':>6} {'max10':>6} {'max50':>6} {'max':>6} {'GP/main':>8}")
    for r in REGLES:
        v = sorted(x for out, _ in res for x in out[r])
        hands = sum(st[r][0] for _, st in res)
        gain = sum(st[r][1] for _, st in res)
        nb = len(v)
        seuil = 50 if r == "fixe50" else 25
        emax = lambda k: sum(x * (((i + 1) / nb) ** k - (i / nb) ** k) for i, x in enumerate(v))
        print(f"{r:<16} {sum(v)/nb:8.1f} {100*sum(x < seuil for x in v)/nb:6.1f}% "
              f"{100*sum(x >= 500 for x in v)/nb:5.1f}% {100*sum(x >= 1000 for x in v)/nb:5.1f}% "
              f"{v[int(nb*0.9)]:6d} {v[int(nb*0.99)]:6d} {emax(10):6.0f} {emax(50):6.0f} {v[-1]:6d} {gain/hands:+8.3f}")
    print(f"{time.time()-t:.0f} s")
