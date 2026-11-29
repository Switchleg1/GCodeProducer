"""Chaining picked edges (pairs of vertex indices) into polylines."""

from __future__ import annotations


def chains(edges):
    """Vertex-index polylines. Stop at branches; preserve open and closed edges."""
    adjacency = {}
    remaining = set()
    for a, b in edges:
        a, b = int(a), int(b)
        remaining.add(tuple(sorted((a, b))))
        adjacency.setdefault(a, set()).add(b)
        adjacency.setdefault(b, set()).add(a)
    result = []
    ends = sorted(v for v in adjacency if len(adjacency[v]) != 2)
    while remaining:
        while ends and not any(tuple(sorted((ends[-1], v))) in remaining for v in adjacency[ends[-1]]):
            ends.pop()
        if ends:
            a = ends[-1]
            b = min(v for v in adjacency[a] if tuple(sorted((a, v))) in remaining)
        else:
            a, b = next(iter(remaining))
        path = [a, b]
        remaining.remove(tuple(sorted((a, b))))
        while b != a and len(adjacency[b]) == 2:
            candidates = [v for v in adjacency[b] if tuple(sorted((b, v))) in remaining]
            if not candidates:
                break
            c = min(candidates)
            remaining.remove(tuple(sorted((b, c))))
            path.append(c)
            b = c
        result.append(path)
    return result
