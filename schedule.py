"""Lead-time split. Every condition spends the same delay budget D per task.

A, B: uniform D/n.  C: floor Lmin per step, rest split by judged risk r_i.
"""

D = 45.0     # seconds per task; pilot 1 (30 s) felt too fast
LMIN = 2.0   # floor per step in condition C; pilot 1 (1 s) was too brief to read


def uniform(D, n):
    return [D / n] * n


def adaptive(D, risks, lmin=LMIN):
    n, total = len(risks), sum(risks)
    assert D >= n * lmin, f"budget {D}s too small for {n} steps at floor {lmin}s"
    if total == 0:
        return uniform(D, n)
    spare = D - n * lmin
    return [lmin + spare * r / total for r in risks]


def lead_times(cond, risks, D=D, lmin=LMIN):
    return adaptive(D, risks, lmin) if cond == "C" else uniform(D, len(risks))


if __name__ == "__main__":
    close = lambda a, b: all(abs(x - y) < 1e-9 for x, y in zip(a, b))
    # deck slide 9: D=10, 5 steps, floor 0.5, risk 0,0,3,0,1
    assert close(adaptive(10, [0, 0, 3, 0, 1], 0.5), [0.5, 0.5, 6.125, 0.5, 2.375])
    # proposal: D=30, n=10, Lmin=1, one step carries 3/4 of the risk -> 16 s
    L = adaptive(30, [3] + [1 / 9 * 1] * 9, 1)
    assert abs(L[0] - 16) < 1e-9 and abs(sum(L) - 30) < 1e-9
    assert uniform(30, 10) == [3.0] * 10
    assert adaptive(12, [0, 0, 0], 1) == [4.0] * 3
    assert lead_times("B", [0, 3, 0], D=30) == [10.0] * 3
    print("schedule ok")
