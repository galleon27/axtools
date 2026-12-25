"""Reference surface queries and symmetry for AX Quad Draw."""
import hou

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
