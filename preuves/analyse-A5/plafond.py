"""Estimation rapide de la marge : stratégie de base contre jeu exact selon les cartes non vues.
Simulateur maison (mêmes règles que REGLES.md), hors projet : sert seulement à décider quoi construire."""
import random
import sys
import time
from multiprocessing import Pool


def dealer_dist(up, c, n):
    """Distribution du total final du croupier [17,18,19,20,21,bust], carte cachée non naturelle."""
    out = [0.0] * 6

    def rec(h, ace, p, n):
        best = h + 10 if ace and h + 10 <= 21 else h
        if best >= 17:
            out[best - 17 if best <= 21 else 5] += p
            return
        for r in range(1, 11):
            k = c[r]
            if k:
                c[r] = k - 1
                rec(h + r, ace or r == 1, p * k / n, n - 1)
                c[r] = k

    forb = 10 if up == 1 else (1 if up == 10 else 0)
    w = n - (c[forb] if forb else 0)
    for hcard in range(1, 11):
        k = c[hcard]
        if k and hcard != forb:
            c[hcard] = k - 1
            rec(up + hcard, up == 1 or hcard == 1, k / w, n - 1)
            c[hcard] = k
    return out


def ev_stand(best, d):
    if best > 21:
        return -1.0
    win = d[5] + sum(d[:max(0, best - 17)])
    lose = sum(d[max(0, best - 16):5])
    return win - lose


def draw_probs(up, c, n):
    """Probabilité marginale de la prochaine carte du joueur (la carte cachée est parmi les non vues)."""
    forb = 10 if up == 1 else (1 if up == 10 else 0)
    if not forb:
        return [0.0] + [c[r] / n for r in range(1, 11)]
    w = n - c[forb]
    # P(r) = sum_h P(h) (c_r - [h=r]) / (n-1)
    probs = [0.0] * 11
    for r in range(1, 11):
        if not c[r]:
            continue
        if r == forb:
            probs[r] = c[r] / (n - 1)
        else:
            probs[r] = (c[r] * (w - 1)) / (w * (n - 1))
    return probs


def ev_hit(h, ace, up, c, n):
    probs = draw_probs(up, c, n)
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
        total += p * value(nh, nace, up, c, n - 1)
        c[r] += 1
    return total


def value(h, ace, up, c, n):
    soft = ace and h + 10 <= 21
    best = h + 10 if soft else h
    if best <= 11:
        return ev_hit(h, ace, up, c, n)
    s = ev_stand(best, dealer_dist(up, c, n))
    if best == 21 or (not soft and best >= 18) or (soft and best >= 20):
        return s
    return max(s, ev_hit(h, ace, up, c, n))


def exact(h, ace, up, c, n):
    soft = ace and h + 10 <= 21
    best = h + 10 if soft else h
    if best <= 11:
        return True
    if (not soft and best >= 18) or (soft and best >= 20):
        return False
    s = ev_stand(best, dealer_dist(up, c, n))
    return ev_hit(h, ace, up, c, n) > s


def basic(h, ace, up, c, n):
    soft = ace and h + 10 <= 21
    best = h + 10 if soft else h
    upv = 11 if up == 1 else up
    if soft:
        return not (best >= 19 or (best == 18 and upv <= 8))
    return not (best >= 17 or (13 <= best <= 16 and upv <= 6) or (best == 12 and 4 <= upv <= 6))


POLICIES = {"basic": basic, "exact": exact}
DECK = [min(r, 10) for r in range(1, 14)] * 4


def simulate(args):
    name, seed, hands = args
    policy = POLICIES[name]
    rng = random.Random(seed)
    net = 0
    wins = ties = losses = 0
    deck, pos = [], 52
    c, n = None, 0
    for _ in range(hands):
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
        res = None
        if pnat or dnat:
            res = 0 if (pnat and dnat) else (1 if pnat else -1)
        else:
            while True:
                best = h + 10 if ace and h + 10 <= 21 else h
                if best == 21:
                    break
                if not policy(h, ace, up, c, n):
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
        c[hole] -= 1
        n -= 1
        if res is None:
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
        net += res
        if res > 0:
            wins += 1
        elif res < 0:
            losses += 1
        else:
            ties += 1
    return name, hands, wins, ties, losses


if __name__ == "__main__":
    per, procs = int(sys.argv[1]), int(sys.argv[2])
    t = time.time()
    jobs = [(name, 1000 + i, per) for i in range(procs) for name in POLICIES]
    tot = {}
    with Pool(16) as pool:
        for name, hands, w, ti, l in pool.imap_unordered(simulate, jobs):
            a = tot.setdefault(name, [0, 0, 0, 0])
            a[0] += hands; a[1] += w; a[2] += ti; a[3] += l
    for name, (hands, w, ti, l) in tot.items():
        g = (w - l) / hands
        se = ((w + l) / hands - g * g) ** 0.5 / hands ** 0.5
        print(f"{name}: {hands} mains, {w}/{ti}/{l}, gain {50*g:+.3f} ± {50*se:.3f} crédits/main")
    print(f"{time.time()-t:.0f} s")
