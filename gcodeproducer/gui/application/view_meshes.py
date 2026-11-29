"""ViewMeshes — the reduced copies large models are drawn from in the Prepare view."""

from __future__ import annotations

from gcodeproducer.core.geometry.mesh import Mesh
from gcodeproducer.core.geometry.mesh_reduction import to_count


class ViewMeshes:
    """Gives, for a loaded mesh, the mesh to draw: itself, or a copy with fewer triangles.

    Only the picture uses the copy. The limit (Settings, Large models) is for
    everything on the plate together: when the models have more triangles
    than that between them, each is drawn with its share by size (``share``
    is called first with all of them). A copy is made once per mesh and kept
    until its share or the settings change, or the mesh leaves the plate. It
    is placed with the frame of the real mesh (Placement.frame), so it lies
    exactly where the model does.
    """

    def __init__(self, window):
        self.w = window
        self._most = {}  # id of a mesh: the most triangles it may be drawn with (None: as it is)
        self._kept = {}  # id of a mesh: (the mesh, its copy, the count it was made for)

    def share(self, meshes):
        """Set what each of the meshes on the plate may be drawn with, and drop the copies of any that left."""
        prefs = self.w.preferences
        most = int(prefs.get("view_max_triangles", 0) or 0) if prefs.get("view_reduce", True) else 0
        meshes = [m for m in meshes if m is not None]
        unique = {id(m): m for m in meshes}
        total = sum(len(m.triangles) for m in meshes)  # copies of one model share its mesh and are each drawn
        self._most = {
            key: (max(1, most * len(m.triangles) // total) if 0 < most < total else None) for key, m in unique.items()
        }
        self._kept = {key: kept for key, kept in self._kept.items() if key in unique}

    def drawn(self, mesh: Mesh) -> Mesh:
        """The mesh to draw for ``mesh``."""
        most = self._most.get(id(mesh))
        if most is None or len(mesh.triangles) <= most:
            return mesh
        kept = self._kept.get(id(mesh))
        if kept is None or kept[0] is not mesh or kept[2] != most:
            reduced = to_count(mesh, most)
            self.w.log(
                f"Prepare view: drawing {len(reduced.triangles):,} of a model's {len(mesh.triangles):,} triangles "
                "(Settings \u2192 Large models)"
            )
            kept = self._kept[id(mesh)] = (mesh, reduced, most)
        return kept[1]

    def placed(self, mesh: Mesh, placement, auto_xy) -> Mesh:
        """The mesh to draw, where ``placement`` puts the real one."""
        drawn = self.drawn(mesh)
        if drawn is mesh:
            return placement.apply(mesh, auto_xy)
        return Mesh(placement.frame(mesh, auto_xy).to_world(drawn.vertices), drawn.triangles)
