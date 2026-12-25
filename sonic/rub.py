"""The eraser: rubs out the bit of a mark it passes over, the way it does on paper. Knows nothing but points."""
import math


def thick(path, step):
    """The way of the eraser with no gaps longer than step."""
    out = [path[0]]
    for a, b in zip(path, path[1:]):
        n = max(1, math.ceil(math.dist(a, b) / step))
        out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(1, n + 1)]
    return out


def reach(path, r, box, more=0):
    """The points of the way that can touch what lies in box (x0, y0, x1, y1)."""
    m = r + more
    return [p for p in path if box[0] - m <= p[0] <= box[2] + m and box[1] - m <= p[1] <= box[3] + m]


def bounds(pts):
    x, y = [p[0] for p in pts], [p[1] for p in pts]
    return min(x), min(y), max(x), max(y)


def stroke(pts, width, path, r):
    """What is left of a line of this width: a list of lines, or None when it was not touched."""
    near = reach(path, r, bounds(pts), width / 2)
    if not near:
        return None
    if len(pts) < 2 or math.dist(*bounds_ends(pts)) < 1e-6:
        return [] if any(math.dist(p, pts[0]) <= r + width / 2 for p in near) else None
    side, step = r + width / 2, max(r / 5, 1e-3)
    out, cur, cut, s = [], [], False, 0
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        if L < 1e-9:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        close = [p for p in near if min(a[0], b[0]) - side <= p[0] <= max(a[0], b[0]) + side and min(a[1], b[1]) - side <= p[1] <= max(a[1], b[1]) + side]
        gone = []                                          # the parts of this piece that are rubbed out, from .. to
        for p in close:
            dx, dy = p[0] - a[0], p[1] - a[1]
            off = abs(dx * uy - dy * ux) / side
            if off < 1:
                h, t = r * math.sqrt(1 - off * off), dx * ux + dy * uy
                if t + h > 0 and t - h < L:
                    gone.append((t - h, t + h))
        at = 0
        cur = cur or [a]
        for x, y in merged(gone, step):
            cut = True
            if x > at:
                cur.append((a[0] + ux * x, a[1] + uy * x))
            if x > 0 or len(cur) > 1:
                out.append(cur)
            cur, at = [], y
            if y < L:
                cur = [(a[0] + ux * y, a[1] + uy * y)]
        if at < L:
            cur.append(b)
    if len(cur) > 1:
        out.append(cur)
    if not cut:
        return None
    return [l for l in out if len(l) > 1 and length(l) > r * .3]          # no crumbs


def bounds_ends(pts):
    b = bounds(pts)
    return (b[0], b[1]), (b[2], b[3])


def length(l):
    return sum(math.dist(a, b) for a, b in zip(l, l[1:]))


def merged(spans, gap=0):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def quad(q, path, r):
    """A marked line of text, eight numbers: upper left, upper right, lower left, lower right. What is left of it, or None."""
    (ax, ay), (bx, by), (cx, cy) = q[0:2], q[2:4], q[4:6]
    L, H = math.hypot(bx - ax, by - ay), math.hypot(cx - ax, cy - ay)
    if L < 1e-6 or H < 1e-6:
        return None
    ux, uy, vx, vy = (bx - ax) / L, (by - ay) / L, (cx - ax) / H, (cy - ay) / H
    gone = []
    for x, y in reach(path, r, bounds([q[i:i + 2] for i in (0, 2, 4, 6)])):
        t, v = (x - ax) * ux + (y - ay) * uy, (x - ax) * vx + (y - ay) * vy
        if -r / 2 < v < H + r / 2 and -r < t < L + r:       # half its size over the edge: the line above is left alone
            gone.append((t - r, t + r))
    if not gone:
        return None
    out, at = [], 0
    for a, b in merged(gone, r / 5) + [[L, L]]:
        if a - at > max(r * .3, .5):
            out.append([ax + ux * at, ay + uy * at, ax + ux * a, ay + uy * a, cx + ux * at, cy + uy * at, cx + ux * a, cy + uy * a])
        at = max(at, b)
    return out


def oval(x0, y0, x1, y1, n=96):
    return [((x0 + x1) / 2 + (x1 - x0) / 2 * math.cos(2 * math.pi * i / n), (y0 + y1) / 2 + (y1 - y0) / 2 * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
