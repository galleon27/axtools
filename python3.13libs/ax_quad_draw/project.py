"""Reference surface queries and symmetry for AX Quad Draw."""
import hou
import numpy as np

from . import mesh as qm

_references = {}  # node session id -> Reference


def parm_value(node, name, default=None):
    """Value of a parm, or `default` when an older instance doesn't have it."""
    parm = node.parm(name)
    return default if parm is None else parm.eval()


class Reference:
    """Frozen copy of the reference geometry with fast ray and closest-point queries."""

    def __init__(self, geometry):
        self.geometry = geometry.freeze(True)
        self._verb = hou.sopNodeTypeCategory().nodeVerb("ray")
        self._verb.setParms({"method": 0, "putnml": 1})
        self._triangles = None  # (points, corners), built by the first slice

    def center(self):
        return tuple(self.geometry.boundingBox().center())

    def normal(self, position):
        """Surface normal closest to a position."""
        source, result = hou.Geometry(), hou.Geometry()
        source.createPoint().setPosition(hou.Vector3(position))
        self._verb.execute(result, [source, self.geometry])
        return qm.normalize(result.pointFloatAttribValues("N"))

    def _mesh(self):
        if self._triangles is None:
            points = np.array(self.geometry.pointFloatAttribValues("P")).reshape(-1, 3)
            corners = []
            for prim in self.geometry.prims():
                if prim.type() == hou.primType.Polygon and prim.isClosed():
                    ids = [v.point().number() for v in prim.vertices()]
                    corners.extend((ids[0], ids[i], ids[i + 1]) for i in range(1, len(ids) - 1))
            self._triangles = points, np.array(corners, dtype=int).reshape(-1, 3)
        return self._triangles

    def slice(self, origin, normal):
        """Lines where a plane cuts the surface, as [(positions, closed)]."""
        points, corners = self._mesh()
        height = (points - np.array(origin)) @ np.array(normal)
        above = height >= 0.0
        sides = above[corners]
        crossed = corners[sides.any(axis=1) & ~sides.all(axis=1)]
        links = {}  # crossed edge -> the edges a segment joins it to
        for triangle in crossed.tolist():
            ends = [(min(a, b), max(a, b)) for a, b in qm.face_edges(triangle)
                    if above[a] != above[b]]
            links.setdefault(ends[0], []).append(ends[1])
            links.setdefault(ends[1], []).append(ends[0])

        def position(edge):
            a, b = edge
            t = height[a] / (height[a] - height[b])
            return tuple((points[a] + (points[b] - points[a]) * t).tolist())

        lines = []
        # Open lines first, so each is walked from an end.
        for start in sorted(links, key=lambda e: len(links[e]) != 1):
            if not links[start]:
                continue
            chain = [start]
            while links[chain[-1]]:
                current = chain[-1]
                following = links[current].pop()
                links[following].remove(current)
                chain.append(following)
            closed = len(chain) > 2 and chain[-1] == start
            lines.append(([position(e) for e in (chain[:-1] if closed else chain)], closed))
        return lines

    def raycast(self, origin, direction):
        """(position, normal) of the first hit, normal facing the ray origin, or None."""
        pos, normal, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
        hit = self.geometry.intersect(hou.Vector3(origin), hou.Vector3(direction),
                                      pos, normal, uvw)
        if hit < 0:
            return None
        normal = qm.normalize(tuple(normal))
        if qm.dot(normal, direction) > 0:
            normal = qm.mul(normal, -1.0)
        return tuple(pos), normal

    def hides(self, origin, point, slack):
        """True if the surface blocks the view of `point` from `origin`."""
        to_point = qm.sub(point, origin)
        hit = self.raycast(origin, qm.normalize(to_point))
        return hit is not None and qm.length(qm.sub(hit[0], origin)) < qm.length(to_point) - slack

    def project(self, positions, offset=0.0):
        """Closest surface position for each input position, raised by `offset`."""
        positions = list(positions)
        if not positions:
            return []
        source, result = hou.Geometry(), hou.Geometry()
        source.createPoints([hou.Vector3(p) for p in positions])
        self._verb.execute(result, [source, self.geometry])
        flat = result.pointFloatAttribValues("P")
        out = [tuple(flat[i:i + 3]) for i in range(0, len(flat), 3)]
        if offset and result.findPointAttrib("N"):
            flat = result.pointFloatAttribValues("N")
            out = [qm.add(p, qm.mul(qm.normalize(flat[i * 3:i * 3 + 3]), offset))
                   for i, p in enumerate(out)]
        return out


def reference(node):
    """Cached Reference for input 1, rebuilt when the input recooks. None without an input."""
    source = node.input(0)
    if source is None:
        _references.pop(node.sessionId(), None)
        return None
    geometry = node.inputGeometry(0)
    if geometry is None or not geometry.intrinsicValue("primitivecount"):
        return None
    key = (source.sessionId(), source.cookCount(), node.inputConnectors()[0][0].outputIndex())
    cached = _references.get(node.sessionId())
    if cached is None or cached[0] != key:
        cached = (key, Reference(geometry))
        _references[node.sessionId()] = cached
    return cached[1]


def clear_cache(node=None):
    if node is None:
        _references.clear()
    else:
        _references.pop(node.sessionId(), None)


class Symmetry:
    """Mirror plane read from the node's parms. Only the positive half is stored."""

    def __init__(self, node):
        self.enabled = bool(parm_value(node, "symmetry", 0))
        self.axis = int(parm_value(node, "sym_axis", 0))
        self.origin = float(parm_value(node, "sym_origin", 0.0))
        self.tolerance = float(parm_value(node, "sym_tolerance", 0.0))

    def is_negative(self, pos):
        return self.enabled and pos[self.axis] < self.origin

    def reflect(self, pos):
        out = list(pos)
        out[self.axis] = 2.0 * self.origin - out[self.axis]
        return tuple(out)

    def reflect_direction(self, direction):
        out = list(direction)
        out[self.axis] = -out[self.axis]
        return tuple(out)

    def on_plane(self, pos):
        """True for positions that belong on the plane, including any past it."""
        return self.enabled and pos[self.axis] - self.origin <= self.tolerance

    def flatten(self, pos):
        out = list(pos)
        out[self.axis] = self.origin
        return tuple(out)


def settle(positions, ref, symmetry, offset=0.0):
    """Project positions onto the reference while keeping seam points on the mirror plane."""
    positions = list(positions)
    seam = [symmetry.on_plane(p) for p in positions]
    # The second pass brings flattened seam points back to the surface.
    for _ in range(2 if any(seam) else 1):
        positions = [symmetry.flatten(p) if s else p for p, s in zip(positions, seam)]
        if ref is not None:
            positions = ref.project(positions, offset)
    return [symmetry.flatten(p) if s else p for p, s in zip(positions, seam)]
