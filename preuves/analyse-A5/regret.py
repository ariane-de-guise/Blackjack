"""Regret exact (lemme de différence de performance) de plusieurs politiques candidates.
Regret par main = somme, sur les décisions de la politique, de max Q* − Q*(action jouée)."""
import math
import random
import sys
import time
from multiprocessing import Pool

from plafond import DECK, basic, dealer_dist, draw_probs, ev_hit, ev_stand

K_LISSAGE = 50


def f_none(c, n):
    return 0


def hilo(c, n):
    low = c[2] + c[3] + c[4] + c[5] + c[6]
    high = c[1] + c[10]
    return (high - low) * 52 / n  # compte vrai : positif = paquet riche en 10 et as


def f_hilo2(c, n):
    return max(-4, min(4, math.floor((hilo(c, n) + 1) / 2)))


def f_hilo1(c, n):
    return max(-8, min(8, math.floor(hilo(c, n) + 0.5)))


def f_2d(c, n):
    t = c[10] / n - 16 / 52
    l = (c[2] + c[3] + c[4] + c[5] + c[6]) / n - 20 / 52
    return (max(-3, min(3, math.floor(t / 0.05 + 0.5))), max(-3, min(3, math.floor(l / 0.05 + 0.5))))


FEATURES = {"none": f_none, "hilo2": f_hilo2, "hilo1": f_hilo1, "2d": f_2d}


class Model:
    def __init__(self, feat, exact_draw=True):
        self.feat = FEATURES[feat]
        self.cells = {}
        self.ups = {}
        self.exact_draw = exact_draw

    def learn(self, up, c, n, d):
        for key, store in (((up, self.feat(c, n)), self.cells), (up, self.ups)):
            row = store.get(key)
            if row is None:
                row = store[key] = [0] * 6
            row[d] += 1

    def dist(self, up, c, n):
        base = self.ups.get(up)
        if base is None:
            return None
        nb = sum(base)
        cell = self.cells.get((up, self.feat(c, n)))
        if cell is None:
            return [x / nb for x in base]
        nc = sum(cell)
        return [(cell[i] + K_LISSAGE * base[i] / nb) / (nc + K_LISSAGE) for i in range(6)]

    def hold(self, best, up, c, n):
        d = self.dist(up, c, n)
        return 0.0 if d is None else ev_stand(best, d)

    def hit(self, h, ace, up, c, n):
        probs = draw_probs(up, c, n) if self.exact_draw else [0.0] + [c[r] / n for r in range(1, 11)]
        total = 0.0
        for r in range(1, 11):
            p = probs[r]
            if not p:
                continue
            nh, nace = h + r, ace or r == 1
            if nh > 21:
                total -= p
                continue
            c[r] -= 1
            total += p * self.value(nh, nace, up, c, n - 1)
            c[r] += 1
        return total

    def value(self, h, ace, up, c, n):
        soft = ace and h + 10 <= 21
        best = h + 10 if soft else h
        if best <= 11:
            return self.hit(h, ace, up, c, n)
        s = self.hold(best, up, c, n)
        if best == 21 or (not soft and best >= 18) or (soft and best >= 20):
            return s
        return max(s, self.hit(h, ace, up, c, n))

    def policy(self, h, ace, up, c, n):
        soft = ace and h + 10 <= 21
        best = h + 10 if soft else h
        return self.hit(h, ace, up, c, n) > self.hold(best, up, c, n)


def run(args):
    name, seed, train, hands = args
    rng = random.Random(seed)
    model = None
    if name != "basic":
        feat, _, draw = name.partition("/")
        model = Model(feat, draw != "naif")
    regret_sum = regret_sq = 0.0
    deck, pos, c, n = [], 52, None, 0
    for i in range(train + hands):
        measuring = i >= train
        if 52 - pos < 18:
            deck = DECK[:]
            rng.shuffle(deck)
            pos = 0
            c = [0, 4, 4, 4, 4, 4, 4, 4, 4, 4, 16]
            n = 52
        p1, up, p2, hole = deck[pos:pos + 4]
        pos += 4
        for x in (p1, up, p2):
            c[x] -= 1
        n -= 3
        h, ace = p1 + p2, p1 == 1 or p2 == 1
        pnat = ace and h == 11
        dnat = (up == 1 and hole == 10) or (up == 10 and hole == 1)
        bust = False
        regret = 0.0
        if not (pnat or dnat):
            while True:
                soft = ace and h + 10 <= 21
                best = h + 10 if soft else h
                if best == 21:
                    break
                if best <= 11:
                    hit = True
                elif (not soft and best >= 18) or (soft and best >= 20):
                    hit = False
                else:
                    # Pendant l'apprentissage du modèle du croupier, on joue la stratégie de base (rapide).
                    hit = basic(h, ace, up, c, n) if (model is None or not measuring) else model.policy(h, ace, up, c, n)
                    if measuring:
                        qs = ev_stand(best, dealer_dist(up, c, n))
                        qh = ev_hit(h, ace, up, c, n)
                        regret += max(qs, qh) - (qh if hit else qs)
                if not hit:
                    break
                x = deck[pos]
                pos += 1
                c[x] -= 1
                n -= 1
                h += x
                ace = ace or x == 1
                if h > 21:
                    bust = True
                    break
        if not (pnat or dnat or bust):
            ckey, nkey = c[:], n
            c[hole] -= 1
            n -= 1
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
            if model is not None and not measuring:
                model.learn(up, ckey, nkey, dbest - 17 if dbest <= 21 else 5)
        else:
            c[hole] -= 1
            n -= 1
        if measuring:
            regret_sum += regret
            regret_sq += regret * regret
    return name, hands, regret_sum, regret_sq


if __name__ == "__main__":
    train, hands, reps = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    names = sys.argv[4:]
    t = time.time()
    jobs = [(name, 5000 + i, train, hands) for i in range(reps) for name in names]
    tot = {}
    with Pool(18) as pool:
        for name, hds, s, sq in pool.imap_unordered(run, jobs):
            a = tot.setdefault(name, [0, 0.0, 0.0])
            a[0] += hds; a[1] += s; a[2] += sq
    for name in names:
        hds, s, sq = tot[name]
        m = s / hds
        se = math.sqrt(max(0.0, sq / hds - m * m) / hds)
        print(f"{name}: regret {50*m:.3f} ± {50*se:.3f} crédits/main ({hds} mains)")
    print(f"{time.time()-t:.0f} s")
