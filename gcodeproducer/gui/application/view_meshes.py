"""ViewMeshes — the reduced copies large models are drawn from in the Prepare view."""

from __future__ import annotations

from gcodeproducer.core.geometry.mesh import Mesh
from gcodeproducer.core.geometry.mesh_reduction import to_count


class ViewMeshes:
    """Gives, for a loaded mesh, the mesh to draw: itself, or a copy with fewer triangles.

    Only the picture uses the copy. It is made once per mesh and kept until
    the settings change or the mesh is no longer on the plate. A copy is
    placed with the frame of the real mesh (Placement.frame), so it lies
    exactly where the model does.
    """

    def __init__(self, window):
        self.w = window
        self._kept = {}  # id of a mesh: (the mesh, its copy, the settings it was made with)

    def settings(self):
        prefs = self.w.preferences
        return bool(prefs.get("view_reduce", True)), int(prefs.get("view_max_triangles", 0) or 0)

    def drawn(self, mesh: Mesh) -> Mesh:
        """The mesh to draw for ``mesh``."""
        on, most = self.settings()
        if not on or len(mesh.triangles) <= most:
            return mesh
        kept = self._kept.get(id(mesh))
        if kept is None or kept[0] is not mesh or kept[2] != (on, most):
            reduced = to_count(mesh, most)
            self.w.log(
                f"Prepare view: drawing {len(reduced.triangles):,} of the model's {len(mesh.triangles):,} triangles "
                "(Settings \u2192 Large models)"
            )
            kept = self._kept[id(mesh)] = (mesh, reduced, (on, most))
        return kept[1]

    def placed(self, mesh: Mesh, placement, auto_xy) -> Mesh:
        """The mesh to draw, where ``placement`` puts the real one."""
        drawn = self.drawn(mesh)
        if drawn is mesh:
            return placement.apply(mesh, auto_xy)
        return Mesh(placement.frame(mesh, auto_xy).to_world(drawn.vertices), drawn.triangles)

    def forget(self, meshes):
        """Drop the copies of meshes that are not among ``meshes`` (those still on the plate)."""
        alive = {id(m) for m in meshes}
        self._kept = {key: kept for key, kept in self._kept.items() if key in alive}
