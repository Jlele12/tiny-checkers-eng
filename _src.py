#!/usr/bin/env python3
"""tiny-checkers entry: English draughts engine, fixed node budget, deterministic.

Board: 32 dark squares in env order (a1 c1 e1 g1 b2 ...). bytearray of 32:
0 empty, 1 black man, 2 black king, 3 white man, 4 white king.
Black moves first and advances toward rank 8.
"""
import json, os, sys, time, urllib.request

URL = os.environ.get("MAKEFUN_ENV_URL")
if not URL:
    sys.exit("MAKEFUN_ENV_URL is not set")

N = 32
XY = []
for i in range(N):
    r, c = i // 4, i % 4
    XY.append((c * 2 + (1 if r % 2 else 0), r))
IDX = {p: i for i, p in enumerate(XY)}
DIRS = ((1, 1), (1, -1), (-1, 1), (-1, -1))  # (dx, dy)
NB = []
for i in range(N):
    x, y = XY[i]
    lst = []
    for dx, dy in DIRS:
        j = IDX.get((x + dx, y + dy))
        if j is None:
            continue
        o = IDX.get((x + 2 * dx, y + 2 * dy))
        lst.append((dx, dy, j, -1 if o is None else o))
    NB.append(tuple(lst))
NAME = []
for i in range(N):
    r = i // 4 + 1
    NAME.append(("aceg" if r % 2 else "bdfh")[i % 4] + str(r))
POS = {nm: i for i, nm in enumerate(NAME)}
MATE = 100000

def jump(mv):
    return abs(XY[mv[0]][0] - XY[mv[1]][0]) == 2

def parse(s):
    bd = bytearray(N)
    for i, ch in enumerate(s[:32]):
        bd[i] = ".bBwW".index(ch)
    return bd, 0 if s[33] == "b" else 1

def gen_caps(b, side, i, seq, out):
    """extend capture sequence from square i; append complete sequences."""
    p = b[i]
    man = p in (1, 3)
    mine = (1, 2) if side == 0 else (3, 4)
    fwd = 1 if side == 0 else -1
    found = False
    for dx, dy, j, o in NB[i]:
        if o < 0 or b[j] == 0 or b[j] in mine or b[o] != 0:
            continue
        if man and dy * fwd < 0:
            continue
        found = True
        q = b[j]
        b[i] = 0
        b[j] = 0
        r = o // 4
        np, crowned = p, False
        if p == 1 and r == 7:
            np, crowned = 2, True
        elif p == 3 and r == 0:
            np, crowned = 4, True
        b[o] = np
        seq.append(o)
        if crowned or not gen_caps(b, side, o, seq, out):
            out.append(tuple(seq))
        seq.pop()
        b[o] = 0
        b[j] = q
        b[i] = p
    return found

def moves(b, side):
    """complete legal move sequences; captures compulsory."""
    caps = []
    mine = (1, 2) if side == 0 else (3, 4)
    for i in range(N):
        if b[i] in mine:
            gen_caps(b, side, i, [i], caps)
    if caps:
        return caps
    ms = []
    fwd = 1 if side == 0 else -1
    for i in range(N):
        p = b[i]
        if p not in mine:
            continue
        man = p in (1, 3)
        for dx, dy, j, o in NB[i]:
            if b[j] != 0:
                continue
            if man and dy * fwd < 0:
                continue
            ms.append((i, j))
    return ms

def child(b, side, mv):
    n = bytearray(b)
    p = n[mv[0]]
    n[mv[0]] = 0
    i = mv[0]
    for k in range(1, len(mv)):
        j = mv[k]
        x1, y1 = XY[i]
        x2, y2 = XY[j]
        if abs(x2 - x1) == 2:
            n[IDX[((x1 + x2) // 2, (y1 + y2) // 2)]] = 0
        i = j
    r = i // 4
    if p == 1 and r == 7:
        p = 2
    elif p == 3 and r == 0:
        p = 4
    n[i] = p
    return n

NODES = 0
CAP = 0
TT = {}

def evalb(b, side):
    sc = 0  # black-positive
    nb = nw = 0
    for i in range(N):
        p = b[i]
        if p == 0:
            continue
        r = i // 4
        if p == 1:
            nb += 1
            sc += 100 + 5 * r + (8 if r == 0 else 0)
        elif p == 2:
            nb += 1
            sc += 150 + (5 if 1 <= i % 4 <= 2 else 0) - (2 if r in (0, 7) else 0)
        elif p == 3:
            nw += 1
            sc -= 100 + 5 * (7 - r) + (8 if r == 7 else 0)
        else:
            nw += 1
            sc -= 150 + (5 if 1 <= i % 4 <= 2 else 0) - (2 if r in (0, 7) else 0)
    mat = nb - nw
    if mat:
        sc += mat * (24 - nb - nw) * 4  # trades favour the side ahead
    return sc if side == 0 else -sc

def search(b, side, depth, alpha, beta, ply):
    global NODES
    NODES += 1
    if NODES >= CAP:
        return evalb(b, side)
    ms = moves(b, side)
    if not ms:
        return -MATE + ply
    if depth <= 0 and not jump(ms[0]):
        return evalb(b, side)  # quiet leaf
    key = (bytes(b), side)
    e = TT.get(key)
    if e is not None and e[0] >= depth:
        fl, v = e[1], e[2]
        if fl == 0:
            return v
        if fl == 1:
            if v >= beta:
                return v
            if v > alpha:
                alpha = v
        elif v <= alpha:
            return v
        elif v < beta:
            beta = v
    a0 = alpha
    best = -MATE * 2
    for mv in ms:
        d = depth if jump(mv) else depth - 1  # search on through captures
        v = -search(child(b, side, mv), 1 - side, d, -beta, -alpha, ply + 1)
        if v > best:
            best = v
            if v > alpha:
                alpha = v
                if alpha >= beta:
                    break
    fl = 0
    if best <= a0:
        fl = 2
    elif best >= beta:
        fl = 1
    TT[key] = (depth, fl, best)
    return best

USED = [0]
LASTG = 0
TOTAL = 18000000
NS = 30000  # nodes/sec constant for the move-limit clamp

def think(b, side, game, games, plies):
    global NODES, CAP
    t0 = time.time()
    rem = (games - game) * 70 + max(0, 70 - plies)
    ours = max(2, rem // 2)
    cap = (TOTAL - USED[0]) // ours
    cap = min(cap, NS * 8)
    if cap < 400:
        cap = 400
    CAP = cap
    NODES = 0
    ms = moves(b, side)
    if not ms:
        return None
    if len(ms) == 1:
        USED[0] += 1
        return ms[0]
    ms.sort(key=lambda m: (not jump(m), -len(m)))
    best_mv, best_sc = ms[0], -MATE * 2
    prev_best = None
    for depth in range(1, 30):
        alpha = -MATE * 2
        beta = MATE * 2
        d_best, d_mv = -MATE * 2, None
        if prev_best is not None:
            ms.remove(prev_best)
            ms.insert(0, prev_best)
        done = True
        for mv in ms:
            v = -search(child(b, side, mv), 1 - side, depth if jump(mv) else depth - 1,
                        -beta, -alpha, 1)
            if v > d_best:
                d_best, d_mv = v, mv
                if v > alpha:
                    alpha = v
            if NODES >= CAP:
                done = False
                break
        if done:
            best_mv, best_sc = d_mv, d_best
            prev_best = d_mv
            if d_best > MATE - 100:
                break
        else:
            if d_mv is not None and d_best > best_sc:
                best_mv = d_mv
            break
    USED[0] += NODES
    print(f"g{game} p{plies} nodes={NODES}/{cap} {time.time()-t0:.2f}s used={USED[0]}", file=sys.stderr)
    return best_mv

def mvname(mv):
    return "".join(NAME[s] for s in mv)

def post(path, obj):
    req = urllib.request.Request(URL + path,
        data=json.dumps(obj).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

def main():
    global LASTG
    data = post("/game", {})
    while True:
        if data.get("status") == "done":
            break
        if data.get("status") == "over":
            print(f"game {data['game']} lvl{data['level']} {data['outcome']} "
                  f"{data['reason']} plies={data['plies']} clock_left={data['clock_left_ms']}",
                  file=sys.stderr)
            data = post("/game", {})
            continue
        if data["game"] != LASTG:
            TT.clear()
            LASTG = data["game"]
        legal = set(data["legal_moves"])
        bd, side = parse(data["position"])
        mv = think(bd, side, data["game"], data["games"], data["plies"])
        name = None
        if mv is not None:
            name = mvname(mv)
            if name not in legal:
                mine = {mvname(m) for m in moves(bd, side)}
                ok = mine & legal
                if ok:
                    caps = [m for m in ok if len(m) > 4]
                    name = sorted(caps or ok)[0]
                else:
                    name = sorted(legal)[0]
        if name is None:
            name = sorted(legal)[0]
        data = post("/move", {"game": data["game"], "move": name})

main()
