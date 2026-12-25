"""Finds the point, edge or face under the cursor.

Distances are measured across the view ray, so they match what the eye sees, with a depth limit
that keeps parts of the mesh on the far side of the reference out of reach.
"""
import numpy as np


class Picker:
    def __init__(self, mesh):
        self.mesh = mesh
        self.ids = list(mesh.points)
        index = {p: i for i, p in enumerate(self.ids)}
        self.pos = np.array(list(mesh.points.values()), dtype=float).reshape(-1, 3)
        self.edges = list(mesh.edges)
        self.edge_index = np.array([(index[a], index[b]) for a, b in self.edges],
                                   dtype=int).reshape(-1, 2)

    @staticmethod
    def _split(vectors, direction):
        """(distance across the ray, distance along the ray) for vectors from the hit."""
        along = vectors @ direction
        across = np.linalg.norm(vectors - along[:, None] * direction, axis=1)
        return across, np.abs(along)

    def point(self, hit, direction, radius, skip=()):
        """Nearest point id within radius, or None."""
        if not self.ids:
            return None
        across, along = self._split(self.pos - np.array(hit), np.array(direction))
        across[along > radius * 4.0] = np.inf
        for i in np.argsort(across)[:len(skip) + 1]:
            if across[i] > radius:
                return None
            if self.ids[i] not in skip:
                return self.ids[i]
        return None

    def point_near_ray(self, origin, direction, pixel_size, pixels):
        """Frontmost point within `pixels` of a ray that missed the reference, or None.
        `pixel_size(position)` gives the size of a pixel there."""
        if not self.ids:
            return None
        direction = np.array(direction)
        offsets = self.pos - np.array(origin)
        across, _ = self._split(offsets, direction)
        depth = offsets @ direction
        across[depth <= 0] = np.inf
        near = [i for i in np.argsort(across)[:8] if np.isfinite(across[i])
                and across[i] <= pixels * pixel_size(tuple(self.pos[i]))]
        return self.ids[min(near, key=lambda i: depth[i])] if near else None

    def near(self, hit, radius):
        """{point id: distance} within a sphere around the hit."""
        if not self.ids:
            return {}
        dist = np.linalg.norm(self.pos - np.array(hit), axis=1)
        return {self.ids[i]: float(dist[i]) for i in np.nonzero(dist <= radius)[0]}

    def nearest(self, hit, count):
        if not self.ids:
            return []
        dist = np.linalg.norm(self.pos - np.array(hit), axis=1)
        return [self.ids[i] for i in np.argsort(dist)[:count]]

    def _closest_on_edges(self, hit, direction):
        """Per edge: parameter of the point closest to the ray, and its offset from the hit."""
        a = self.pos[self.edge_index[:, 0]] - np.array(hit)
        d = self.pos[self.edge_index[:, 1]] - np.array(hit) - a
        flat_a = a - (a @ direction)[:, None] * direction
        flat_d = d - (d @ direction)[:, None] * direction
        size = np.einsum("ij,ij->i", flat_d, flat_d)
        t = -np.einsum("ij,ij->i", flat_a, flat_d) / np.where(size > 1e-18, size, 1.0)
        t = np.clip(t, 0.0, 1.0)
        return t, a + t[:, None] * d, np.linalg.norm(d, axis=1)

    def edge(self, hit, direction, radius):
        """((a, b), t) of the nearest edge within radius, or None."""
        if not self.edges:
            return None
        direction = np.array(direction)
        t, offset, size = self._closest_on_edges(hit, direction)
        across, along = self._split(offset, direction)
        across[along > radius * 4.0 + size * 0.25] = np.inf
        i = int(np.argmin(across))
        return (self.edges[i], float(t[i])) if across[i] <= radius else None

    def edge_parameter(self, edge, hit, direction):
        """Parameter along one edge closest to the cursor, from its first point."""
        a, b = (np.array(self.mesh.points[p]) - np.array(hit) for p in edge)
        direction = np.array(direction)
        d = b - a
        flat_a, flat_d = a - (a @ direction) * direction, d - (d @ direction) * direction
        return float(np.clip(-(flat_a @ flat_d) / max(flat_d @ flat_d, 1e-18), 0.0, 1.0))

    def face(self, hit, direction):
        """Face id under the cursor, or None."""
        if not self.edges:
            return None
        direction = np.array(direction)
        _, offset, _ = self._closest_on_edges(hit, direction)
        order = np.argsort(np.linalg.norm(offset, axis=1))[:8]
        x = np.cross(direction, (1.0, 0.0, 0.0) if abs(direction[0]) < 0.9 else (0.0, 1.0, 0.0))
        y = np.cross(direction, x)
        for fid in dict.fromkeys(f for i in order for f in self.mesh.edges[self.edges[i]]):
            rel = [np.array(self.mesh.points[p]) - np.array(hit) for p in self.mesh.faces[fid]]
            inside = False
            for i, p in enumerate(rel):
                q = rel[i - 1]
                px, py, qx, qy = p @ x, p @ y, q @ x, q @ y
                if (py > 0) != (qy > 0) and 0 < (qx - px) * (0 - py) / (qy - py) + px:
                    inside = not inside
            if inside:
                return fid
        return None
