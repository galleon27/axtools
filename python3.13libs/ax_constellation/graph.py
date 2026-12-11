"""Skeleton to star graph (numpy only).

A skeleton is a bool array. Pixels are linked to their 4-neighbours, and to a diagonal
neighbour only when both pixels they share are empty, so staircases don't form triangles.
"""
import math

import numpy as np

JOIN_STEPS = 6     # default: junction pixels this close (in skeleton steps) become one junction


def _adjacency(skel):
    """dict pixel (r, c) -> list of neighbouring skeleton pixels."""
    h, w = skel.shape
    adj = {}
    rows, cols = np.nonzero(skel)
    for r, c in zip(rows.tolist(), cols.tolist()):
        nbrs = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            rr, cc = r + dr, c + dc
            if 0 <= rr < h and 0 <= cc < w and skel[rr, cc]:
                nbrs.append((rr, cc))
        for dr, dc in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            rr, cc = r + dr, c + dc
            if 0 <= rr < h and 0 <= cc < w and skel[rr, cc] and not skel[r + dr, c] and not skel[r, c + dc]:
                nbrs.append((rr, cc))
        adj[(r, c)] = nbrs
    return adj


def skeleton_graph(skel, join_steps=JOIN_STEPS):
    """Trace a skeleton into (nodes, edges).

    Junction pixels within join_steps skeleton steps of each other merge into one node, because
    thinning splits a crossing of two thick strokes into junctions about a stroke width apart.
    nodes: list of {"rc": (r, c), "pixels": set of pixels}. A node is an end point (one
    neighbour) or a junction (three or more, touching junction pixels merged).
    edges: list of (i, j, path), path = list of (r, c) from node i to node j.
    """
    adj = _adjacency(skel)
    junction = {p for p, n in adj.items() if len(n) >= 3}
    # Join junction pixels within join_steps skeleton steps of each other, together with the
    # pixels between them.
    uf = {}

    def find(p):
        uf.setdefault(p, p)
        while uf[p] != p:
            uf[p] = uf[uf[p]]
            p = uf[p]
        return p

    for p in junction:
        find(p)
        parent, frontier = {p: None}, [p]
        for _ in range(join_steps):
            nxt = []
            for q in frontier:
                for n in adj[q]:
                    if n in parent:
                        continue
                    parent[n] = q
                    nxt.append(n)
                    if n in junction:
                        k = n
                        while k is not None:        # join the whole path back to p
                            uf[find(k)] = find(p)
                            k = parent[k]
            frontier = nxt
    is_node = {p for p, n in adj.items() if len(n) == 1} | set(uf)
    groups = {}
    for p in sorted(uf):
        groups.setdefault(find(p), set()).add(p)
    cluster = {}
    nodes = []
    for members in [{p} for p in sorted(is_node - set(uf))] + [groups[r] for r in sorted(groups)]:
        cy = sum(m[0] for m in members) / len(members)
        cx = sum(m[1] for m in members) / len(members)
        rc = min(sorted(members), key=lambda m: (m[0] - cy) ** 2 + (m[1] - cx) ** 2)
        for m in members:
            cluster[m] = len(nodes)
        nodes.append({"rc": rc, "pixels": members})

    edges = []
    visited = set()      # directed starts already walked, as (pixel, first step)
    seen = set()         # interior pixels already walked

    def walk(start, first):
        path = [start]
        prev, cur = start, first
        while cur not in cluster:
            path.append(cur)
            seen.add(cur)
            nxt = [n for n in adj[cur] if n != prev]
            if not nxt:
                return path, None, prev
            prev, cur = cur, nxt[0]
        path.append(cur)
        return path, cur, prev

    for i, node in enumerate(nodes):
        for u in sorted(node["pixels"]):
            for v in adj[u]:
                if v in node["pixels"] or (u, v) in visited:
                    continue
                path, end, last = walk(u, v)
                if end is None:
                    continue
                visited.add((u, v))
                visited.add((end, last))
                j = cluster[end]
                if i == j and len(path) < 4:
                    continue
                path[0] = nodes[i]["rc"]
                path[-1] = nodes[j]["rc"]
                edges.append((i, j, path))

    # Closed loops without any node.
    for p in sorted(adj):
        if p in cluster or p in seen:
            continue
        nodes.append({"rc": p, "pixels": {p}})
        idx = len(nodes) - 1
        cluster[p] = idx
        first = adj[p][0]
        path, end, _ = walk(p, first)
        if end is not None:
            edges.append((idx, cluster[end], path))
    return nodes, edges


def _edge_length(path):
    return sum(math.hypot(path[k][0] - path[k - 1][0], path[k][1] - path[k - 1][1])
               for k in range(1, len(path)))


def _degrees(nodes, edges):
    deg = [0] * len(nodes)
    for i, j, _ in edges:
        deg[i] += 1
        deg[j] += 1
    return deg


def prune_spurs(nodes, edges, min_len_px):
    """Remove short branches (a free end hanging off a junction), twice, then tidy up.

    Free-standing short strokes are kept: only spurs are noise. Nodes left with exactly two
    edges are merged away and nodes without edges are dropped.
    """
    edges = list(edges)
    for _ in range(2):
        deg = _degrees(nodes, edges)
        kept = []
        for i, j, path in edges:
            spur = (deg[i] == 1 and deg[j] >= 3) or (deg[j] == 1 and deg[i] >= 3)
            if spur and _edge_length(path) < min_len_px:
                continue
            kept.append((i, j, path))
        edges = kept
    # Merge nodes left with two edges.
    changed = True
    while changed:
        changed = False
        deg = _degrees(nodes, edges)
        for n in range(len(nodes)):
            if deg[n] != 2:
                continue
            inc = [k for k, e in enumerate(edges) if e[0] == n or e[1] == n]
            if len(inc) != 2:
                continue            # a loop attached to itself
            (i1, j1, p1), (i2, j2, p2) = edges[inc[0]], edges[inc[1]]
            if j1 != n:
                i1, j1, p1 = j1, i1, p1[::-1]
            if i2 != n:
                i2, j2, p2 = j2, i2, p2[::-1]
            merged = (i1, j2, p1 + p2[1:])
            edges = [e for k, e in enumerate(edges) if k not in inc] + [merged]
            changed = True
            break
    used = sorted({n for e in edges for n in e[:2]})
    remap = {old: new for new, old in enumerate(used)}
    new_nodes = [nodes[n] for n in used]
    new_edges = [(remap[i], remap[j], p) for i, j, p in edges]
    return new_nodes, new_edges


def rdp(path, eps):
    """Ramer-Douglas-Peucker. Returns the sorted indices of the vertices to keep."""
    pts = np.asarray(path, float)
    n = len(pts)
    if n <= 2:
        return list(range(n))
    keep = np.zeros(n, bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        lo, hi = stack.pop()
        if hi - lo < 2:
            continue
        a, b = pts[lo], pts[hi]
        ab = b - a
        seg = pts[lo + 1:hi] - a
        length = math.hypot(ab[0], ab[1])
        if length < 1e-9:
            dist = np.hypot(seg[:, 0], seg[:, 1])
        else:
            dist = np.abs(ab[0] * seg[:, 1] - ab[1] * seg[:, 0]) / length
        k = int(np.argmax(dist))
        if dist[k] > eps:
            idx = lo + 1 + k
            keep[idx] = True
            stack.append((lo, idx))
            stack.append((idx, hi))
    return [int(i) for i in np.nonzero(keep)[0]]


def _build_once(nodes, edges, thick, eps_px, min_spacing_px):
    """One simplification pass. Returns (stars, links)."""
    deg = _degrees(nodes, edges)
    tmax = float(thick.max()) if thick.size and thick.max() > 0 else 1.0
    stars, node_star, links = [], {}, []

    def add_star(rc, role):
        r, c = rc
        imp = {"junction": 2.0, "end": 1.5, "bend": 0.5}[role] + float(thick[r, c]) / tmax
        stars.append({"rc": (int(r), int(c)), "importance": imp, "role": role})
        return len(stars) - 1

    def node_role(n):
        return "junction" if deg[n] >= 3 else ("end" if deg[n] == 1 else "bend")

    for n in range(len(nodes)):
        if deg[n] > 0:
            node_star[n] = add_star(nodes[n]["rc"], node_role(n))
    for i, j, path in edges:
        keep = rdp(path, eps_px)
        chain = [node_star[i]]
        for k in keep[1:-1]:
            chain.append(add_star(path[k], "bend"))
        chain.append(node_star[j])
        links.extend(zip(chain[:-1], chain[1:]))

    # Merge stars closer than the spacing. The most important star of a cluster stays.
    n = len(stars)
    rep = [-1] * n
    for s in sorted(range(n), key=lambda k: -stars[k]["importance"]):
        if rep[s] >= 0:
            continue
        rep[s] = s
        for t in range(n):
            if rep[t] < 0 and math.hypot(stars[s]["rc"][0] - stars[t]["rc"][0],
                                         stars[s]["rc"][1] - stars[t]["rc"][1]) < min_spacing_px:
                rep[t] = s
    keep_ids = sorted(set(rep))
    new_id = {old: new for new, old in enumerate(keep_ids)}
    out_stars = [stars[k] for k in keep_ids]
    seen, out_links = set(), []
    for a, b in links:
        a, b = new_id[rep[a]], new_id[rep[b]]
        key = (min(a, b), max(a, b))
        if a != b and key not in seen:
            seen.add(key)
            out_links.append(key)
    return out_stars, out_links


def figure_from_skeleton(skel, thick, eps_px, min_spacing_px, spur_px, max_stars):
    """Skeleton to (stars, links, warnings).

    stars: [{"rc": (r, c), "importance": float, "role": "end" | "junction" | "bend"}]
    links: [(a, b)] star indices. When there are more than max_stars stars, the simplify
    tolerance grows by 25% and the figure is rebuilt (up to 20 times).
    """
    warnings = []
    tmax = float(thick.max()) if thick.size else 0.0
    join = int(min(max(round(2.5 * tmax), JOIN_STEPS), 25))
    nodes, edges = skeleton_graph(skel, join)
    nodes, edges = prune_spurs(nodes, edges, spur_px)
    if not edges:
        return [], [], ["The skeleton is empty or only a single point."]
    stars, links = _build_once(nodes, edges, thick, eps_px, min_spacing_px)
    eps = eps_px
    for _ in range(20):
        if len(stars) <= max_stars:
            break
        eps *= 1.25
        stars, links = _build_once(nodes, edges, thick, eps, min_spacing_px)
    if len(stars) > max_stars:
        warnings.append("A figure still has %d stars after simplifying; the limit is %d."
                        % (len(stars), max_stars))
    return stars, links, warnings
