"""Reads and writes the drawn mesh in the node's hidden `meshdata` parm."""
import uuid

import hou

from . import project
from .mesh import QuadMesh

REVISION = "__quad_draw_rev"  # detail attribute; the HDA removes it from the output


def to_geometry(mesh, revision=""):
    geometry = hou.Geometry()
    points, faces = mesh.compact()
    if points:
        created = geometry.createPoints([hou.Vector3(p) for p in points])
        if faces:
            # Houdini winds front faces clockwise, QuadMesh counter-clockwise.
            geometry.createPolygons([[created[i] for i in reversed(face)] for face in faces])
    geometry.addAttrib(hou.attribType.Global, REVISION, "", create_local_variable=False)
    geometry.setGlobalAttribValue(REVISION, revision)
    return geometry


def from_geometry(geometry):
    """QuadMesh from the closed polygons and points of a geometry."""
    if geometry is None:
        return QuadMesh()
    flat = geometry.pointFloatAttribValues("P")
    points = [tuple(flat[i:i + 3]) for i in range(0, len(flat), 3)]
    faces = []
    for prim in geometry.prims():
        if prim.type() == hou.primType.Polygon and prim.isClosed() and prim.numVertices() > 2:
            faces.append(tuple(v.point().number() for v in reversed(prim.vertices())))
    return QuadMesh(points, faces)


def revision(node):
    """Id of the stored mesh. Changes with every write, undo and redo."""
    parm = node.parm("meshdata")
    geometry = parm.eval() if parm is not None else None
    if geometry is None or geometry.findGlobalAttrib(REVISION) is None:
        return ""
    return geometry.attribValue(REVISION)


def load(node):
    parm = node.parm("meshdata")
    return from_geometry(parm.eval() if parm is not None else None)


def save(node, mesh, label=None):
    """Store the mesh and return its revision. With a label it is one undo step; without one it
    leaves the undo stack alone (used while dragging)."""
    rev = uuid.uuid4().hex
    geometry = to_geometry(mesh, rev)
    if label:
        with hou.undos.group(label):
            node.parm("meshdata").set(geometry)
    else:
        with hou.undos.disabler():
            node.parm("meshdata").set(geometry)
    return rev


def is_sound(mesh):
    return mesh._valid(mesh.faces)


def load_from_input(node):
    """Replace the drawn mesh with input 2. Returns the mesh."""
    geometry = node.inputGeometry(1) if node.input(1) is not None else None
    if geometry is None:
        raise hou.NodeError("Connect a mesh to the second input first.")
    mesh = from_geometry(geometry)
    if not mesh.faces:
        raise hou.NodeError("The second input has no closed polygons.")
    if not is_sound(mesh):
        raise hou.NodeError("The second input has non-manifold edges or flipped faces. "
                            "Clean it up before loading.")
    save(node, mesh, "Load Existing Mesh")
    return mesh


def reproject(node):
    """Move every stored point to the closest position on the reference."""
    project.clear_cache(node)
    ref = project.reference(node)
    if ref is None:
        raise hou.NodeError("Connect a reference surface to the first input first.")
    mesh = load(node)
    symmetry = project.Symmetry(node)
    offset = project.parm_value(node, "surface_offset", 0.0)
    # Points beyond the mirror plane are unused while symmetry is on, so leave them alone.
    ids = [p for p, pos in mesh.points.items() if not symmetry.enabled
           or pos[symmetry.axis] >= symmetry.origin - symmetry.tolerance]
    mesh.move(dict(zip(ids, project.settle([mesh.points[p] for p in ids], ref, symmetry, offset))))
    save(node, mesh, "Reproject Mesh")


def reload(node):
    """Drop cached reference data and write the stored mesh again so the output regenerates."""
    project.clear_cache(node)
    save(node, load(node))


def clear(node):
    save(node, QuadMesh(), "Clear Mesh")
