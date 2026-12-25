"""Editable polygon mesh for AX Quad Draw. Pure Python, no hou import.

Points and faces live in dicts keyed by ids that stay stable while editing. Every edit that
changes faces goes through `_commit`, which refuses results that are not a consistently wound
manifold and leaves the mesh untouched.
"""
from heapq import heappop, heappush
from itertools import combinations
from math import acos, atan2, cos, degrees, hypot, pi, sin, sqrt

CUT_SNAP_END = 0.02  # a cut this close to an edge's end uses the end point


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def length(a):
    return sqrt(dot(a, a))


def normalize(a):
    size = length(a)
    return mul(a, 1.0 / size) if size > 1e-12 else (0.0, 0.0, 0.0)


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def edge_key(a, b):
    return (a, b) if a < b else (b, a)


def face_edges(face):
    """Directed edges of a face."""
    return [(face[i], face[(i + 1) % len(face)]) for i in range(len(face))]


def _rotated(face, first):
    i = face.index(first)
    return face[i:] + face[:i]


def _after(face, a, b):
    """The face starting at `b`, where it follows `a`. Points may repeat."""
    i = next(i for i, p in enumerate(face) if p == b and face[i - 1] == a)
    return face[i:] + face[:i]


def _segments_cross(p, q, r, s):
    """True if the open 2D segments pq and rs cross."""
    def side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return side(p, q, r) * side(p, q, s) < 0 and side(r, s, p) * side(r, s, q) < 0


def _inside_convex(poly, p):
    """True if 2D point p is strictly inside a counter-clockwise convex polygon."""
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        if (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) <= 1e-12:
            return False
    return True


def line_length(line, closed=False):
    pairs = face_edges(line) if closed else zip(line, line[1:])
    return sum(length(sub(b, a)) for a, b in pairs)


def centroid(line):
    return mul(tuple(sum(c) for c in zip(*line)), 1.0 / len(line))


def resample(line, closed, count, phase=0.0):
    """Points spread evenly by arc length over a polyline cut into `count` segments.

    A closed line gives `count` points, shifted along it by `phase` segments. An open line gives
    `count` + 1 points, ends included.
    """
    path = list(line) + ([line[0]] if closed else [])
    at = [0.0]
    for a, b in zip(path, path[1:]):
        at.append(at[-1] + length(sub(b, a)))
    out, k = [], 1
    goals = [at[-1] * (i + (phase % 1.0 if closed else 0.0)) / count
             for i in range(count if closed else count + 1)]
    for goal in goals:
        while k < len(at) - 1 and at[k] < goal:
            k += 1
        t = (goal - at[k - 1]) / max(at[k] - at[k - 1], 1e-18)
        out.append(lerp(path[k - 1], path[k], min(max(t, 0.0), 1.0)))
    return out


def match_rings(a, b, closed):
    """(order, score) pairing two rings of equal size: b[order[i]] goes with a[i].

    The rings are compared around their centres, so the distance between them doesn't count.
    """
    n = len(a)
    ca, cb = centroid(a), centroid(b)
    a, b = [sub(p, ca) for p in a], [sub(p, cb) for p in b]
    orders = [[(offset + step * i) % n for i in range(n)]
              for offset in range(n) for step in (1, -1)] if closed else [
                  list(range(n)), list(range(n - 1, -1, -1))]

    def score(order):
        return sum(length(sub(a[i], b[j])) ** 2 for i, j in enumerate(order))
    best = min(orders, key=score)
    return best, score(best)


def clip_line(line, closed, axis, value):
    """Pieces of a polyline on the positive side of an axis plane, as (positions, closed)."""
    if all(p[axis] >= value for p in line):
        return [(list(line), closed)]
    if closed:
        first = next(i for i, p in enumerate(line) if p[axis] < value)
        line = list(line[first:]) + list(line[:first + 1])
    pieces, piece = [], []
    for i, p in enumerate(line):
        inside = p[axis] >= value
        if i and inside != (line[i - 1][axis] >= value):
            a = line[i - 1]
            cross_at = list(lerp(a, p, (value - a[axis]) / (p[axis] - a[axis])))
            cross_at[axis] = value
            piece.append(tuple(cross_at))
            if not inside:
                pieces.append(piece)
                piece = []
        if inside:
            piece.append(p)
    pieces.append(piece)
    # A point lying on the plane is also where the line crosses it; keep it once.
    pieces = [[p for i, p in enumerate(piece) if not i or p != piece[i - 1]] for piece in pieces]
    return [(p, False) for p in pieces if len(p) > 1]


def strip_rails(line, normals, width, count):
    """(left, right) positions of a strip of `count` quads centred on a polyline.

    `normals` are the surface normals at the line's points, and the strip lies across them.
    """
    at = [0.0]
    for a, b in zip(line, line[1:]):
        at.append(at[-1] + length(sub(b, a)))
    centre, up, k = [], [], 1
    for i in range(count + 1):
        goal = at[-1] * i / count
        while k < len(at) - 1 and at[k] < goal:
            k += 1
        t = min(max((goal - at[k - 1]) / max(at[k] - at[k - 1], 1e-18), 0.0), 1.0)
        centre.append(lerp(line[k - 1], line[k], t))
        up.append(normalize(lerp(normals[k - 1], normals[k], t)))
    left, right = [], []
    for i, p in enumerate(centre):
        along = sub(centre[min(i + 1, count)], centre[max(i - 1, 0)])
        side = mul(normalize(cross(up[i], along)), width * 0.5)
        left.append(add(p, side))
        right.append(sub(p, side))
    return left, right


class QuadMesh:
    def __init__(self, points=(), faces=()):
        self.points = {i: tuple(p) for i, p in enumerate(points)}
        self.faces = {i: tuple(f) for i, f in enumerate(faces)}
        self._next_point = len(self.points)
        self._next_face = len(self.faces)
        self._edges = None
        self._point_faces = None

    def copy(self):
        other = QuadMesh()
        other.points = dict(self.points)
        other.faces = dict(self.faces)
        other._next_point = self._next_point
        other._next_face = self._next_face
        return other

    def compact(self):
        """(positions, faces) with points renumbered from 0."""
        index = {pid: i for i, pid in enumerate(self.points)}
        return (list(self.points.values()),
                [tuple(index[p] for p in face) for face in self.faces.values()])

    # ---- adjacency -------------------------------------------------------------------------

    def _touch(self):
        self._edges = None
        self._point_faces = None

    @property
    def edges(self):
        """Edge key -> list of face ids."""
        if self._edges is None:
            self._edges = {}
            for fid, face in self.faces.items():
                for a, b in face_edges(face):
                    self._edges.setdefault(edge_key(a, b), []).append(fid)
        return self._edges

    @property
    def point_faces(self):
        """Point id -> list of face ids."""
        if self._point_faces is None:
            self._point_faces = {pid: [] for pid in self.points}
            for fid, face in self.faces.items():
                for p in face:
                    self._point_faces[p].append(fid)
        return self._point_faces

    def point_edges(self, pid):
        found = set()
        for fid in self.point_faces[pid]:
            found.update(edge_key(a, b) for a, b in face_edges(self.faces[fid]) if pid in (a, b))
        return found

    def is_loose(self, pid):
        return not self.point_faces[pid]

    def is_border_edge(self, edge):
        return len(self.edges.get(edge_key(*edge), ())) == 1

    def is_border_point(self, pid):
        return any(self.is_border_edge(e) for e in self.point_edges(pid))

    def face_normal(self, fid):
        face = self.faces[fid]
        total = (0.0, 0.0, 0.0)
        for a, b in face_edges(face):
            total = add(total, cross(self.points[a], self.points[b]))
        return normalize(total)

    def face_center(self, fid):
        face = self.faces[fid]
        total = (0.0, 0.0, 0.0)
        for p in face:
            total = add(total, self.points[p])
        return mul(total, 1.0 / len(face))

    # ---- validated edits -------------------------------------------------------------------

    @staticmethod
    def _valid(faces):
        directed = set()
        seen = set()
        for face in faces.values():
            if len(face) < 3 or len(set(face)) != len(face):
                return False
            key = frozenset(face)
            if key in seen:
                return False
            seen.add(key)
            for edge in face_edges(face):
                # A directed edge used twice is either a third face or flipped winding.
                if edge in directed:
                    return False
                directed.add(edge)
        return True

    def _commit(self, faces, drop=()):
        """Replace the faces if they are valid, then remove the points in `drop` that ended up
        unused."""
        if not self._valid(faces):
            return False
        self.faces = faces
        used = {p for face in faces.values() for p in face}
        for pid in drop:
            if pid not in used:
                self.points.pop(pid, None)
        self._touch()
        return True

    def _new_face(self, faces, face):
        faces[self._next_face] = tuple(face)
        self._next_face += 1
        return self._next_face - 1

    def add_point(self, pos):
        pid = self._next_point
        self._next_point += 1
        self.points[pid] = tuple(pos)
        self._touch()
        return pid

    def add_face(self, face, normal=None):
        """Add a face, wound to match its neighbours, or `normal` if it has none.
        Returns the face id, or None if refused."""
        face = tuple(face)
        directed = {e for f in self.faces.values() for e in face_edges(f)}
        wound = face_edges(face)
        if any(e in directed for e in wound):
            face = face[::-1]
        elif normal is not None and not any((b, a) in directed for a, b in wound):
            total = (0.0, 0.0, 0.0)
            for a, b in wound:
                total = add(total, cross(self.points[a], self.points[b]))
            if dot(total, normal) < 0:
                face = face[::-1]
        faces = dict(self.faces)
        fid = self._new_face(faces, face)
        return fid if self._commit(faces) else None

    def bridge(self, a, b, closed, normal=None):
        """Join two equally long runs of points with a band of quads. False if refused, which
        leaves the mesh as it was. `normal` winds the band when it touches no other face."""
        faces, following = dict(self.faces), self._next_face
        count = len(a)
        for i in range(count if closed else count - 1):
            j = (i + 1) % count
            if self.add_face((a[i], a[j], b[j], b[i]), normal) is None:
                self.faces, self._next_face = faces, following
                self._touch()
                return False
        return True

    def move(self, positions):
        """positions: point id -> new position. Topology and adjacency are unchanged."""
        for pid, pos in positions.items():
            self.points[pid] = tuple(pos)

    def weld(self, source, target):
        """Merge `source` into `target`, which keeps its position. False if refused."""
        if source == target:
            return False
        faces = {}
        touched = set()
        for fid, face in self.faces.items():
            if source not in face:
                faces[fid] = face
                continue
            touched.update(face)
            merged = [target if p == source else p for p in face]
            merged = [p for i, p in enumerate(merged) if p != merged[i - 1]]
            if len(merged) >= 3:
                faces[fid] = tuple(merged)
        if not self._valid(faces):
            return False
        self._commit(faces, drop=(touched | {source}) - {target})
        return True

    def delete_face(self, fid):
        """Delete a face and any point only it used."""
        faces = dict(self.faces)
        removed = faces.pop(fid)
        return self._commit(faces, drop=removed)

    def delete_point(self, pid):
        """Delete a loose dot."""
        if not self.is_loose(pid):
            return False
        del self.points[pid]
        self._touch()
        return True

    def delete_loose(self):
        for pid in [p for p in self.points if self.is_loose(p)]:
            del self.points[pid]
        self._touch()

    # ---- loops and rings -------------------------------------------------------------------

    def edge_ring(self, edge):
        """Edges crossed when walking over opposite sides of quads from `edge`.

        Returns (edges, faces, closed). Edges are directed so that all first points lie on the
        same side. A walk that comes back twisted is treated as open.
        """
        a, b = edge
        start = edge_key(a, b)
        edges, faces = [(a, b)], []
        used = {start}

        def walk(current, fid):
            out_edges, out_faces = [], []
            while fid is not None:
                face = self.faces[fid]
                if len(face) != 4 or fid in faces or fid in out_faces:
                    break
                u, v = current
                r = _rotated(face, u)
                following = (r[3], r[2]) if r[1] == v else (r[1], r[2])
                key = edge_key(*following)
                if key == start:
                    if following == (a, b):
                        return out_edges, out_faces + [fid], True
                    break
                if key in used:
                    break
                used.add(key)
                out_faces.append(fid)
                out_edges.append(following)
                fid = next((f for f in self.edges[key] if f != fid), None)
                current = following
            return out_edges, out_faces, False

        around = self.edges.get(start, [])
        if around:
            e, f, closed = walk((a, b), around[0])
            edges += e
            faces += f
            if closed:
                return edges, faces, True
        if len(around) > 1:
            e, f, _ = walk((a, b), around[1])
            edges = e[::-1] + edges
            faces = f[::-1] + faces
        return edges, faces, False

    def _turn(self, a, b, c):
        """Degrees by which a border turns at `b` on its way from `a` to `c`.

        Measured across the surface, so a border that only follows a curved surface is straight.
        """
        normal = (0.0, 0.0, 0.0)
        for fid in self.point_faces[b]:
            normal = add(normal, self.face_normal(fid))
        normal = normalize(normal)
        raw = [sub(self.points[b], self.points[a]), sub(self.points[c], self.points[b])]
        flat = [sub(d, mul(normal, dot(d, normal))) for d in raw]
        if any(length(f) < 1e-6 * length(d) for f, d in zip(flat, raw)):
            flat = raw
        u, v = map(normalize, flat)
        return degrees(acos(min(max(dot(u, v), -1.0), 1.0)))

    def _next_loop_edge(self, edge, corner=180.0, skip=None):
        """Edge continuing the loop past the second point of a directed edge, or None.

        A border stops where it turns by more than `corner` degrees, and before edges for which
        `skip(edge)` is true. With `corner` None it stops at points used by a single face, as
        Houdini's own loop selection does.
        """
        a, b = edge
        around = self.point_edges(b)
        faces = self.point_faces[b]
        if self.is_border_edge(edge):
            border = [e for e in around if self.is_border_edge(e) and e != edge_key(a, b)]
            following = border[0] if len(border) == 1 else None
            if following is not None:
                c = following[0] if following[1] == b else following[1]
                # The small allowance keeps regular polygons from stopping at rounding errors.
                if corner is None:
                    stop = len(faces) == 1
                else:
                    stop = corner < 180.0 and self._turn(a, b, c) > corner + 1e-3
                if stop or (skip and skip(following)):
                    following = None
        elif len(around) == 4 and len(faces) == 4 and not self.is_border_point(b):
            near = set()
            for fid in self.edges[edge_key(a, b)]:
                near.update(edge_key(*e) for e in face_edges(self.faces[fid]))
            opposite = [e for e in around if e not in near]
            following = opposite[0] if len(opposite) == 1 else None
        else:
            following = None
        if following is None:
            return None
        return (b, following[0] if following[1] == b else following[1])

    def edge_loop(self, edge, corner=180.0, skip=None):
        """Directed edges of the loop through `edge`, in order. Follows the border for a border
        edge, up to its corners (see `_next_loop_edge`). Returns (edges, closed)."""
        edge = tuple(edge)
        start = edge_key(*edge)
        loop, used = [edge], {start}
        current = self._next_loop_edge(edge, corner, skip)
        while current:
            key = edge_key(*current)
            if key == start:
                return loop, True
            if key in used:
                break
            used.add(key)
            loop.append(current)
            current = self._next_loop_edge(current, corner, skip)
        current = self._next_loop_edge(edge[::-1], corner, skip)
        while current and edge_key(*current) not in used:
            used.add(edge_key(*current))
            loop.insert(0, current[::-1])
            current = self._next_loop_edge(current, corner, skip)
        return loop, False

    def border_loop(self, edge, corner=180.0, skip=None):
        """Directed border edges connected to `edge`, up to its corners. Returns
        (edges, closed)."""
        if not self.is_border_edge(edge):
            return [], False
        return self.edge_loop(edge, corner, skip)

    @staticmethod
    def _between(edges, closed, start, end):
        """The part of an ordered loop from one edge to another, the shorter way if closed.
        None if the loop does not contain both."""
        keys = [edge_key(*e) for e in edges]
        if edge_key(*start) not in keys or edge_key(*end) not in keys:
            return None
        i, j = sorted((keys.index(edge_key(*start)), keys.index(edge_key(*end))))
        inside = keys[i:j + 1]
        outside = keys[j:] + keys[:i + 1]
        return outside if closed and len(outside) < len(inside) else inside

    def edge_span(self, start, end):
        """Edge keys connecting two edges, both included.

        Follows the edge loop or the row of parallel edges they share, then the border, and
        otherwise the shortest path. None if the edges are not connected.
        """
        ring, _, ring_closed = self.edge_ring(start)
        for edges, closed in (self.edge_loop(start, None), (ring, ring_closed),
                              self.border_loop(start)):
            found = self._between(edges, closed, start, end)
            if found:
                return found
        # Dijkstra over the number of edges, then length.
        queue = [(0, 0.0, p) for p in start]
        came, done = {p: None for p in start}, set()
        best = {p: (0, 0.0) for p in start}
        while queue:
            steps, size, p = heappop(queue)
            if p in done:
                continue
            done.add(p)
            if p in end:
                path = {edge_key(*start), edge_key(*end)}
                while came[p] is not None:
                    path.add(edge_key(p, came[p]))
                    p = came[p]
                return sorted(path)
            for a, b in self.point_edges(p):
                q = b if a == p else a
                cost = steps + 1, size + length(sub(self.points[q], self.points[p]))
                if q not in done and cost < best.get(q, (len(self.points) + 1, 0.0)):
                    best[q], came[q] = cost, p
                    heappush(queue, (*cost, q))
        return None

    def full_span(self, start, end):
        """Edge keys of the whole row shared by two parallel edges, else of the loop through
        `end`."""
        ring = [edge_key(*e) for e in self.edge_ring(start)[0]]
        if edge_key(*start) != edge_key(*end) and edge_key(*end) in ring:
            return ring
        return [edge_key(*e) for e in self.edge_loop(end, None)[0]]

    def _face_rows(self, face):
        """The rows of quads through a face, one per direction, as (faces, closed)."""
        ids = self.faces[face]
        if len(ids) != 4:
            return []
        rings = [self.edge_ring(ids[i:i + 2]) for i in (0, 1)]
        return [(faces, closed) for _, faces, closed in rings]

    def face_row(self, face, pos):
        """Faces of the row that leaves `face` over the side nearest to `pos`."""
        def distance(side):
            a, b = (self.points[p] for p in side)
            along = sub(b, a)
            t = dot(sub(pos, a), along) / (dot(along, along) or 1.0)
            return length(sub(pos, lerp(a, b, min(max(t, 0.0), 1.0))))

        if len(self.faces[face]) != 4:
            return [face]
        return self.edge_ring(min(face_edges(self.faces[face]), key=distance))[1]

    def full_face_span(self, start, end):
        """All faces of the row two faces share, or None if they share none."""
        if start == end:
            return None
        rows = [r for r in self._face_rows(start) if end in r[0]]
        if not rows:
            return None
        # Two faces can share both rows, on a small closed shape: take the more direct one.
        return min(rows, key=lambda r: len(self._face_section(*r, start, end)))[0]

    @staticmethod
    def _face_section(faces, closed, start, end):
        i, j = sorted((faces.index(start), faces.index(end)))
        inside, outside = faces[i:j + 1], faces[j:] + faces[:i + 1]
        return outside if closed and len(outside) < len(inside) else inside

    def face_span(self, start, end):
        """Faces connecting two faces, both included: along the row they share, otherwise the
        shortest path over shared edges. None if they are not connected."""
        if start == end:
            return [start]
        sections = [self._face_section(*r, start, end)
                    for r in self._face_rows(start) if end in r[0]]
        if sections:
            return min(sections, key=len)
        came, level = {start: None}, [start]
        while level and end not in came:
            following = []
            for fid in level:
                for edge in face_edges(self.faces[fid]):
                    for other in self.edges[edge_key(*edge)]:
                        if other not in came:
                            came[other] = fid
                            following.append(other)
            level = following
        if end not in came:
            return None
        path = [end]
        while came[path[-1]] is not None:
            path.append(came[path[-1]])
        return path[::-1]

    def insert_loop(self, edge, t=0.5):
        """Split the quads of the ring through `edge` at fraction `t` from its first point, or
        at several fractions if `t` is a list.

        Where the ring stops at a face that is not a quad, that face gains a point so no crack
        opens. Returns the new point ids loop by loop, in ring order, or None if refused.
        """
        if edge_key(*edge) not in self.edges:
            return None
        cuts = sorted(t) if isinstance(t, (list, tuple)) else [t]
        ring, ring_faces, _ = self.edge_ring(edge)
        backup = self.copy()
        mids = {}
        for a, b in ring:
            mids[a, b] = [self.add_point(lerp(self.points[a], self.points[b], c)) for c in cuts]
            mids[b, a] = mids[a, b][::-1]
        faces = {}
        split = set(ring_faces)
        for fid, face in self.faces.items():
            if fid in split:
                crossed = [i for i, (p, q) in enumerate(face_edges(face))
                           if (p, q) in mids]
                # The ring crosses opposite sides; pick the pair, even if it self-crosses.
                i = next((i for i in crossed if (i + 2) % 4 in crossed), None)
                if i is not None and len(crossed) == 2:
                    p, q, r, s = face[i:] + face[:i]
                    near, far = [p, *mids[p, q], q], [s, *mids[s, r], r]
                    faces[fid] = (p, near[1], far[1], s)
                    for k in range(1, len(near) - 1):
                        self._new_face(faces, (near[k], near[k + 1], far[k + 1], far[k]))
                    continue
            out = []
            for p, q in face_edges(face):
                out.append(p)
                out += mids.get((p, q), ())
            faces[fid] = tuple(out)
        if not self._commit(faces):
            self._restore(backup)
            return None
        return [mids[e][k] for k in range(len(cuts)) for e in ring]

    def _restore(self, other):
        self.points, self.faces = other.points, other.faces
        self._next_point, self._next_face = other._next_point, other._next_face
        self._touch()

    def dissolve_loop(self, edge):
        """Remove the loop through an interior edge, merging the faces on both sides."""
        if len(self.edges.get(edge_key(*edge), ())) != 2:
            return False
        return self.dissolve_edges(self.edge_loop(edge)[0])

    def dissolve_edges(self, edges):
        """Remove interior edges, merging the faces on both sides. False if refused."""
        faces = dict(self.faces)
        for u, v in edges:
            left = next((f for f, face in faces.items() if (u, v) in face_edges(face)), None)
            right = next((f for f, face in faces.items() if (v, u) in face_edges(face)), None)
            if left is None or right is None:
                return False
            if left == right:
                # Both sides were merged already: the edge is a spur inside one face.
                face = faces[left]
                n = len(face)
                i = next((i for i in range(n) if face[i - 1] == face[(i + 1) % n]
                          and {face[i], face[i - 1]} == {u, v}), None)
                if i is None:
                    return False
                faces[left] = (face[i:] + face[:i])[2:]
                continue
            # left runs v ... u, right runs u ... v
            merged = _after(faces[left], u, v) + _after(faces[right], v, u)[1:-1]
            faces[left] = merged
            del faces[right]
        loop_points = {p for e in edges for p in e}
        neighbours = {p: set() for p in loop_points}
        for face in faces.values():
            for a, b in face_edges(face):
                if a in neighbours:
                    neighbours[a].add(b)
                if b in neighbours:
                    neighbours[b].add(a)
        spare = {p for p, around in neighbours.items() if len(around) <= 2}
        for fid, face in faces.items():
            if spare.intersection(face):
                faces[fid] = tuple(p for p in face if p not in spare)
        return self._commit(faces, drop=spare)

    def slide_rails(self, edge, corner=180.0, skip=None):
        """For each point of the loop through `edge`: (point, left target, right target).
        A target is None where the loop has no face on that side."""
        loop, _ = self.edge_loop(edge, corner, skip)
        left, right = {}, {}
        for u, v in loop:
            for fid in self.edges[edge_key(u, v)]:
                face = self.faces[fid]
                n = len(face)
                i, j = face.index(u), face.index(v)
                if face[(i + 1) % n] == v:
                    left.setdefault(u, face[i - 1])
                    left.setdefault(v, face[(j + 1) % n])
                else:
                    right.setdefault(v, face[j - 1])
                    right.setdefault(u, face[(i + 1) % n])
        return [(p, left.get(p), right.get(p)) for p in dict.fromkeys(q for e in loop for q in e)]

    def slide(self, rails, t):
        """Positions for `rails` slid by t in -1..1: positive goes left, negative goes right."""
        out = {}
        for p, left, right in rails:
            target = left if t >= 0 else right
            if target is not None:
                out[p] = lerp(self.points[p], self.points[target], abs(t))
        return out

    def extend_edges(self, edges, offset=(0.0, 0.0, 0.0)):
        """Grow a quad from each border edge. `offset` moves the new points.
        Returns old point id -> new point id, or None if refused."""
        if not edges or not all(self.is_border_edge(e) for e in edges):
            return None
        backup = self.copy()
        grown = {}
        for p in dict.fromkeys(q for e in edges for q in e):
            grown[p] = self.add_point(add(self.points[p], offset))
        faces = dict(self.faces)
        for u, v in edges:
            owner = self.faces[self.edges[edge_key(u, v)][0]]
            if (u, v) not in face_edges(owner):
                u, v = v, u
            self._new_face(faces, (v, u, grown[u], grown[v]))
        if not self._commit(faces):
            self._restore(backup)
            return None
        return grown

    # ---- edits on a selection --------------------------------------------------------------

    def linked_groups(self, edges, faces):
        """Sets of points connected through the given edges and face ids."""
        groups = []
        for piece in [set(e) for e in edges] + [set(self.faces[f]) for f in faces]:
            apart = []
            for group in groups:
                if group & piece:
                    piece |= group
                else:
                    apart.append(group)
            groups = apart + [piece]
        return groups

    def collapse(self, groups):
        """Merge each set of points into one point at its centre. The sets must not overlap.
        Returns the remaining point of each set, or None if refused."""
        keep, centers = {}, {}
        for group in groups:
            first = min(group)
            keep.update(dict.fromkeys(group, first))
            total = (0.0, 0.0, 0.0)
            for p in group:
                total = add(total, self.points[p])
            centers[first] = mul(total, 1.0 / len(group))
        faces = {}
        touched = set(keep)
        for fid, face in self.faces.items():
            if not any(p in keep for p in face):
                faces[fid] = face
                continue
            touched.update(face)
            merged = [keep.get(p, p) for p in face]
            merged = [p for i, p in enumerate(merged) if p != merged[i - 1]]
            if len(merged) >= 3:
                faces[fid] = tuple(merged)
        if not self._commit(faces, drop=touched - set(centers)):
            return None
        self.move(centers)
        return list(centers)

    @staticmethod
    def edge_paths(edges):
        """Join edges into runs. Returns (point ids, closed) pairs. Runs end where edges branch."""
        around = {}
        for a, b in edges:
            around.setdefault(a, set()).add(b)
            around.setdefault(b, set()).add(a)
        left = {edge_key(a, b) for a, b in edges}
        paths = []

        def walk(a, b):
            path = [a, b]
            left.discard(edge_key(a, b))
            while len(around[b]) == 2 and b != path[0]:
                a, b = b, next(p for p in around[b] if p != a)
                left.discard(edge_key(a, b))
                path.append(b)
            return path

        for start in [p for p in around if len(around[p]) != 2]:
            for following in sorted(around[start]):
                if edge_key(start, following) in left:
                    path = walk(start, following)
                    closed = path[0] == path[-1]
                    paths.append((path[:-1] if closed else path, closed))
        while left:
            paths.append((walk(*min(left))[:-1], True))
        return paths

    def face_outline(self, fids):
        """Edges on the outside of a set of faces."""
        directed = {e for f in fids for e in face_edges(self.faces[f])}
        return [(a, b) for a, b in directed if (b, a) not in directed]

    def _distances(self, path, closed=False):
        """Distance along the path at each point, and at the end again if it is closed."""
        out = [0.0]
        for a, b in face_edges(path) if closed else zip(path, path[1:]):
            out.append(out[-1] + length(sub(self.points[b], self.points[a])))
        return out

    def space(self, path, closed=False):
        """Positions that spread a path's points evenly along its present shape. The first point
        stays put, and so does the last one of an open path."""
        at = self._distances(path, closed)
        line = [self.points[p] for p in path] + ([self.points[path[0]]] if closed else [])
        out = {}
        for i in range(1, len(line) - 1):
            goal = at[-1] * i / (len(line) - 1)
            k = next(k for k in range(1, len(at)) if at[k] >= goal)
            out[path[i]] = lerp(line[k - 1], line[k],
                                (goal - at[k - 1]) / max(at[k] - at[k - 1], 1e-18))
        return out

    def straighten(self, path):
        """Positions on the line between the path's ends, with the same relative spacing."""
        at = self._distances(path)
        a, b = self.points[path[0]], self.points[path[-1]]
        return {p: lerp(a, b, d / max(at[-1], 1e-18)) for p, d in zip(path[1:-1], at[1:-1])}

    def circle(self, path, reflect=None):
        """Positions that make a closed path a circle in its average plane.

        `reflect` mirrors a position. Give it for an open path that ends on the mirror plane:
        the path and its mirror image then form the circle.
        """
        line = [self.points[p] for p in path]
        if reflect:
            line += [reflect(p) for p in line[-2:0:-1]]
        n = len(line)
        center = mul((sum(p[0] for p in line), sum(p[1] for p in line),
                      sum(p[2] for p in line)), 1.0 / n)
        offsets = [sub(p, center) for p in line]
        normal = (0.0, 0.0, 0.0)
        for i, offset in enumerate(offsets):
            normal = add(normal, cross(offsets[i - 1], offset))
        normal = normalize(normal)
        if not any(normal):
            return {}
        x = normalize(cross((1.0, 0.0, 0.0) if abs(normal[0]) < 0.9 else (0.0, 1.0, 0.0), normal))
        y = cross(normal, x)
        flat = [(dot(o, x), dot(o, y)) for o in offsets]
        radius = sum(hypot(u, v) for u, v in flat) / n
        # Turn the even spacing to fit the present points as closely as possible.
        spread = [atan2(v, u) - 2.0 * pi * i / n for i, (u, v) in enumerate(flat)]
        start = atan2(sum(map(sin, spread)), sum(map(cos, spread)))
        out = {}
        for i, p in enumerate(path):
            angle = start + 2.0 * pi * i / n
            out[p] = add(center, add(mul(x, radius * cos(angle)), mul(y, radius * sin(angle))))
        return out

    # ---- cuts ------------------------------------------------------------------------------
    #
    # A cut is a chain of anchors: ("point", id), ("edge", (a, b), t) or ("face", fid, pos).

    def anchor_position(self, anchor):
        if anchor[0] == "point":
            return self.points[anchor[1]]
        if anchor[0] == "edge":
            (a, b), t = anchor[1:]
            return lerp(self.points[a], self.points[b], t)
        return anchor[2]

    def _anchor_faces(self, anchor):
        if anchor[0] == "point":
            return self.point_faces[anchor[1]]
        if anchor[0] == "edge":
            return self.edges.get(edge_key(*anchor[1]), [])
        return [anchor[1]]

    def _crossing(self, edge, origin, normal):
        """Anchor where an edge crosses a plane, or None. Close to an end, the end point."""
        a, b = edge
        da = dot(sub(self.points[a], origin), normal)
        db = dot(sub(self.points[b], origin), normal)
        if da * db > 0 or abs(da - db) < 1e-15:
            return None
        t = da / (da - db)
        if t < CUT_SNAP_END:
            return "point", a
        if t > 1.0 - CUT_SNAP_END:
            return "point", b
        return "edge", (a, b), t

    def trace_cut(self, start, end, view):
        """Anchors leading straight from start to end as seen along `view`, both included, or
        None if the mesh does not connect them along that line."""
        view = normalize(view)
        goal = self.anchor_position(end)
        end_faces = set(self._anchor_faces(end))
        chain, current, visited = [start], start, set()
        while not end_faces.intersection(self._anchor_faces(current)):
            here = self.anchor_position(current)
            ahead = sub(goal, here)
            ahead = sub(ahead, mul(view, dot(ahead, view)))
            distance = length(ahead)
            normal = cross(ahead, view)
            if distance < 1e-12:
                return None
            best = None
            for fid in self._anchor_faces(current):
                if fid in visited:
                    continue
                for edge in face_edges(self.faces[fid]):
                    if current[0] == "point" and current[1] in edge:
                        continue
                    if current[0] == "edge" and edge_key(*edge) == edge_key(*current[1]):
                        continue
                    crossing = self._crossing(edge, here, normal)
                    if crossing is None or crossing in chain:
                        continue
                    step = dot(sub(self.anchor_position(crossing), here), ahead) / distance
                    if 1e-6 * distance < step <= distance and (best is None or step < best[0]):
                        best = step, crossing, fid
            if best is None:
                return None
            _, current, fid = best
            visited.add(fid)
            chain.append(current)
        return chain + [end]

    def slice_cuts(self, origin, normal, inside, visible):
        """Two-anchor chains across every face the plane cuts. `inside(pos)` limits the cut to
        the drawn line, `visible(fid)` to the faces that should be cut."""
        chains, cache = [], {}
        for fid, face in self.faces.items():
            found = []
            for edge in face_edges(face):
                key = edge_key(*edge)
                if key not in cache:
                    crossing = self._crossing(key, origin, normal)
                    if crossing and not inside(self.anchor_position(crossing)):
                        crossing = None
                    cache[key] = crossing
                if cache[key] and cache[key] not in found:
                    found.append(cache[key])
            if len(found) < 2 or not visible(fid):
                continue
            line = cross(normal, self.face_normal(fid))
            found.sort(key=lambda a: dot(self.anchor_position(a), line))
            chains += [found[i:i + 2] for i in range(0, len(found) - 1, 2)]
        return chains

    def apply_cut(self, chains):
        """Split the faces along chains of anchors whose neighbours share a face.

        Ends that stop inside a face are trimmed. Returns the new point ids, or None with the
        mesh unchanged if the cut splits nothing or would break the mesh.
        """
        trimmed = []
        for chain in chains:
            chain = [a for i, a in enumerate(chain) if i == 0 or a != chain[i - 1]]
            while chain and chain[0][0] == "face":
                chain.pop(0)
            while chain and chain[-1][0] == "face":
                chain.pop()
            if len(chain) > 1:
                trimmed.append(chain)
        if not trimmed:
            return None
        backup = self.copy()

        # Split edges first, in every face that uses them, so no crack opens.
        splits, created = {}, []  # edge key -> [(t, new point id)]

        def boundary_id(anchor):
            if anchor[0] == "point":
                return anchor[1]
            (a, b), t = anchor[1:]
            key = edge_key(a, b)
            t = t if key == (a, b) else 1.0 - t
            if t < 1e-4 or t > 1.0 - 1e-4:
                return key[0] if t < 0.5 else key[1]
            row = splits.setdefault(key, [])
            for other, pid in row:
                if abs(other - t) < 1e-4:
                    return pid
            pid = self.add_point(lerp(self.points[key[0]], self.points[key[1]], t))
            created.append(pid)
            row.append((t, pid))
            return pid

        runs = []  # (start id, interior positions, end id, face the interior lies in)
        for chain in trimmed:
            start, inner, inner_face = boundary_id(chain[0]), [], None
            for anchor in chain[1:]:
                if anchor[0] == "face":
                    inner.append(anchor[2])
                    inner_face = anchor[1]
                    continue
                end = boundary_id(anchor)
                runs.append((start, inner, end, inner_face))
                start, inner, inner_face = end, [], None

        faces, owner = {}, {}
        for fid, face in self.faces.items():
            out = []
            for a, b in face_edges(face):
                out.append(a)
                row = sorted(splits.get(edge_key(a, b), ()))
                out += [pid for _, pid in (row if a < b else row[::-1])]
            faces[fid] = tuple(out)
            owner[fid] = fid

        divided = False
        for start, inner, end, inner_face in runs:
            if start == end and not inner:
                continue
            shared = [f for f, face in faces.items() if start in face and end in face
                      and inner_face in (None, owner[f])]
            if not inner and any(edge_key(start, end) == edge_key(*e)
                                 for f in shared for e in face_edges(faces[f])):
                continue  # runs along an edge that already exists
            if start == end or not shared:
                self._restore(backup)
                return None
            fid = shared[0]
            middle = [self.add_point(p) for p in inner]
            created += middle
            ring = _rotated(faces[fid], start)
            split = ring.index(end)
            faces[fid] = ring[:split + 1] + tuple(reversed(middle))
            other = self._new_face(faces, ring[split:] + (start,) + tuple(middle))
            owner[other] = owner[fid]
            divided = True
        if not divided or not self._commit(faces):
            self._restore(backup)
            return None
        return created

    # ---- relax and fill --------------------------------------------------------------------

    def relax(self, weights, strength=0.5):
        """New positions for `weights` (point id -> 0..1), pulled toward the neighbour average.
        Border points and loose dots stay put. Does not modify the mesh."""
        out = {}
        for pid, weight in weights.items():
            around = self.point_edges(pid)
            if not around or any(self.is_border_edge(e) for e in around):
                continue
            total = (0.0, 0.0, 0.0)
            for a, b in around:
                total = add(total, self.points[b if a == pid else a])
            out[pid] = lerp(self.points[pid], mul(total, 1.0 / len(around)), weight * strength)
        return out

    def find_fill_quad(self, cursor, normal, candidates, limit=10):
        """Best new face around `cursor` from loose dots and border points.

        Works in the plane through `cursor`. Falls back to a triangle only for a hole already
        bounded by three edges. Returns point ids in winding order around `normal`, or None.
        """
        normal = normalize(normal)
        axis = (1.0, 0.0, 0.0) if abs(normal[0]) < 0.9 else (0.0, 1.0, 0.0)
        x = normalize(cross(axis, normal))
        y = cross(normal, x)
        open_points = [p for p in candidates if self.is_loose(p) or self.is_border_point(p)]
        open_points.sort(key=lambda p: length(sub(self.points[p], cursor)))
        open_points = open_points[:limit]

        def flat(p):
            d = sub(self.points[p], cursor)
            return dot(d, x), dot(d, y)

        flat_pos = {p: flat(p) for p in open_points}
        near_faces = {f for p in open_points for f in self.point_faces[p]}
        near_edges = {edge_key(*e) for f in near_faces for e in face_edges(self.faces[f])}
        for a, b in near_edges:
            for p in (a, b):
                flat_pos.setdefault(p, flat(p))
        existing = {frozenset(f) for f in self.faces.values()}

        def edge_ok(a, b):
            count = len(self.edges.get(edge_key(a, b), ()))
            if count:
                return count == 1
            # A new edge joining two points of one face would cut across that face.
            if set(self.point_faces[a]) & set(self.point_faces[b]):
                return False
            return not any(_segments_cross(flat_pos[a], flat_pos[b], flat_pos[c], flat_pos[d])
                           for c, d in near_edges if not {a, b} & {c, d})

        centers = []
        for fid in near_faces:
            d = sub(self.face_center(fid), cursor)
            centers.append((dot(d, x), dot(d, y)))

        def search(size):
            best, best_score = None, None
            for combo in combinations(open_points, size):
                order = sorted(combo, key=lambda p: atan2(flat_pos[p][1], flat_pos[p][0]))
                poly = [flat_pos[p] for p in order]
                if not _inside_convex(poly, (0.0, 0.0)):
                    continue
                convex = all(_inside_convex([poly[i - 1], poly[i], poly[(i + 1) % size]],
                                            tuple(sum(c) / 3.0 for c in zip(
                                                poly[i - 1], poly[i], poly[(i + 1) % size])))
                             for i in range(size))
                if not convex or frozenset(order) in existing:
                    continue
                if any(_inside_convex(poly, flat_pos[p]) for p in open_points if p not in combo):
                    continue
                if any(_inside_convex(poly, c) for c in centers):
                    continue
                sides = face_edges(order)
                if size == 3 and not all(self.is_border_edge(e) for e in sides):
                    continue
                if not all(edge_ok(a, b) for a, b in sides):
                    continue
                score = sum(p[0] ** 2 + p[1] ** 2 for p in poly)
                score *= 0.8 ** sum(self.is_border_edge(e) for e in sides)
                if best is None or score < best_score:
                    best, best_score = tuple(order), score
            return best

        return search(3) or search(4)
