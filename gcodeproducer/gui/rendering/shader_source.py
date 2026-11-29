"""GLSL sources of the viewers, kept as files beside this module (``shaders/*.glsl``)."""

from __future__ import annotations

from functools import cache
from pathlib import Path


@cache
def shader(name: str) -> str:
    """The source of ``shaders/<name>.glsl``, with its ``#include "file.glsl"`` lines replaced by those files."""
    folder = Path(__file__).with_name("shaders")
    text = (folder / f"{name}.glsl").read_text(encoding="utf-8")
    out = []
    for line in text.split("\n"):
        if line.startswith("#include "):
            out.append(shader(line.split('"')[1].removesuffix(".glsl")).strip("\n"))
        else:
            out.append(line)
    return "\n".join(out)
