'''Batch selector. Penalised binary energy (QUBO-compatible once the capacity hinge uses slack bits).
Runs on a classical CPU today: greedy baseline, simulated annealing, exact search for small sets.
The greedy baseline is feasible by construction and the solver never returns anything worse.'''
import math
import random
import time

EXACT_LIMIT = 16


def _check_limits(capacity, seed, max_seconds):
    if not isinstance(capacity, int) or isinstance(capacity, bool) or not 1 <= capacity <= 1000000:
        raise ValueError('invalid capacity')
    if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed <= 2 ** 32 - 1:
        raise ValueError('invalid seed')
    if (not isinstance(max_seconds, (int, float)) or isinstance(max_seconds, bool)
            or not math.isfinite(max_seconds) or not 0 < max_seconds <= 60):
        raise ValueError('invalid max_seconds')


def energy(x, cand, capacity, a_pen, b_pen):
    gain = sum(c['p'] for c, on in zip(cand, x) if on)
    effort = sum(c['e'] for c, on in zip(cand, x) if on)
    over = max(0, effort - capacity)
    viol = sum(1 for i, c in enumerate(cand) if x[i] for j in c['deps'] if not x[j])
    return -gain + a_pen * over * over + b_pen * viol


def feasible(x, cand, capacity):
    effort = sum(c['e'] for c, on in zip(cand, x) if on)
    return effort <= capacity and all(x[j] for i, c in enumerate(cand) if x[i] for j in c['deps'])


def greedy(cand, capacity, order):
    x = [False] * len(cand)
    used = 0
    for i in order:
        c = cand[i]
        if used + c['e'] <= capacity and all(x[j] for j in c['deps']):
            x[i] = True
            used += c['e']
    return x


def exact(cand, capacity, a_pen, b_pen):
    if not isinstance(capacity, int) or isinstance(capacity, bool) or not 1 <= capacity <= 1000000:
        raise ValueError('invalid capacity')
    best, best_e = None, None
    for mask in range(1 << len(cand)):
        x = [bool(mask >> i & 1) for i in range(len(cand))]
        if not feasible(x, cand, capacity):
            continue
        e = energy(x, cand, capacity, a_pen, b_pen)
        if best_e is None or e < best_e - 1e-12:
            best, best_e = x, e
    return best, best_e


def anneal(cand, capacity, a_pen, b_pen, start, seed=7, max_seconds=3.0):
    _check_limits(capacity, seed, max_seconds)
    rng = random.Random(seed)
    x = list(start)
    cur = energy(x, cand, capacity, a_pen, b_pen)
    best, best_e = list(x), cur
    n = len(cand)
    if n == 0:
        return best, best_e
    top = max(c['p'] for c in cand) or 1.0
    steps = min(20000, 400 * n)
    deadline = time.monotonic() + max_seconds
    for step in range(steps):
        if step % 128 == 0 and time.monotonic() > deadline:
            break
        temp = top * (0.01 ** (step / steps))
        i = rng.randrange(n)
        x[i] = not x[i]
        new = energy(x, cand, capacity, a_pen, b_pen)
        if new <= cur or rng.random() < pow(2.718281828, -(new - cur) / max(temp, 1e-9)):
            cur = new
            if feasible(x, cand, capacity) and cur < best_e - 1e-12:
                best, best_e = list(x), cur
        else:
            x[i] = not x[i]
    return best, best_e


def solve(cand, capacity, order, seed=7, max_seconds=3.0):
    _check_limits(capacity, seed, max_seconds)
    top = max([c['p'] for c in cand] + [1.0])
    a_pen = b_pen = 10.0 * (top + 1.0)
    base = greedy(cand, capacity, order)
    base_e = energy(base, cand, capacity, a_pen, b_pen)
    diag = {'greedy_energy': round(base_e, 3), 'anneal_energy': None, 'exact_energy': None}
    options = [('greedy', base, base_e)]
    sa, sa_e = anneal(cand, capacity, a_pen, b_pen, base, seed, max_seconds)
    if feasible(sa, cand, capacity):
        diag['anneal_energy'] = round(sa_e, 3)
        options.append(('anneal', sa, sa_e))
    if len(cand) <= EXACT_LIMIT:
        ex, ex_e = exact(cand, capacity, a_pen, b_pen)
        if ex is not None:
            diag['exact_energy'] = round(ex_e, 3)
            options.append(('exact', ex, ex_e))
    pick = min(options, key=lambda o: (round(o[2], 9), ['greedy', 'exact', 'anneal'].index(o[0])))
    diag['chosen'] = pick[0]
    diag['label'] = 'SIMULATED_CLASSICAL_CPU'
    return pick[1], diag
