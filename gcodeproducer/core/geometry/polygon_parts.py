"""Polygon members of Shapely results, excluding empty and non-area parts."""


def polygons(shape):
    """Every non-empty Polygon in a shapely geometry, whatever it is a collection of."""
    if shape.geom_type == "Polygon":
        if not shape.is_empty:
            yield shape
    elif hasattr(shape, "geoms"):
        for child in shape.geoms:
            yield from polygons(child)
