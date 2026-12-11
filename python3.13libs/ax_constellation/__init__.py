"""AX Constellation: turns a silhouette image into astronomically plausible constellations.

Called from the buttons of the AX_constellation HDA:
    import ax_constellation; ax_constellation.rebuild(kwargs["node"])
"""
import importlib

from . import image, graph, astro, build

__all__ = ["cook", "rebuild", "clear_cache", "dev_reload"]


def cook(sop):
    """Body of the Python SOP `catalog` inside the HDA: build the catalog geometry."""
    build.cook(sop)


def rebuild(node):
    """Reload button: drop the cached image masks and recook the catalog."""
    build.rebuild(node)


def clear_cache(node=None):
    """Clear button: drop cached image masks."""
    build.clear_cache(node)


def dev_reload():
    """Reload every submodule after editing them (module order matters)."""
    for mod in (image, graph, astro, build):
        importlib.reload(mod)
