"""AX Quad Draw: Maya-style quad drawing on a reference surface.

The AX_quad_draw HDA holds the interface; its buttons and viewer state call into this package.
"""
import hou

STATE_NAME = "ax_quad_draw_state"


def _confirm(message):
    if not hou.isUIAvailable():
        return True
    return hou.ui.displayMessage(message, buttons=("OK", "Cancel"), close_choice=1,
                                 title="AX Quad Draw") == 0


def _run(action, node):
    """Run a store action, showing its errors in a dialog when there is a UI."""
    try:
        action(node)
    except hou.NodeError as error:
        if not hou.isUIAvailable():
            raise
        hou.ui.displayMessage(error.instanceMessage(), title="AX Quad Draw",
                              severity=hou.severityType.Error)


def ensure_state(node_type):
    """Register the viewer state if Houdini has not done so when it loaded the asset."""
    if hou.isUIAvailable() and not hou.ui.isRegisteredViewerState(STATE_NAME):
        import viewerstate.utils
        viewerstate.utils.register_pystate_embedded(node_type)


def draw(node):
    """Show the node in a scene viewer and enter its state."""
    viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    if viewer is None:
        hou.ui.displayMessage("Open a Scene View pane first.", title="AX Quad Draw")
        return
    ensure_state(node.type())
    viewer.setIsCurrentTab()
    viewer.setPwd(node.parent())
    node.setCurrent(True, clear_all_selected=True)
    node.setDisplayFlag(True)
    viewer.enterCurrentNodeState()


def reload(node):
    from . import store
    _run(store.reload, node)


def load_input(node):
    from . import store
    if store.load(node).points and not _confirm(
            "Replace the drawn mesh with the one from the second input?"):
        return
    _run(store.load_from_input, node)


def reproject(node):
    from . import store
    _run(store.reproject, node)


def clear(node):
    from . import store
    if store.load(node).points and _confirm("Delete the whole drawn mesh?"):
        _run(store.clear, node)


def dev_reload():
    """Reload the submodules after editing them and register the state again, which updates its
    menu and hotkeys. Leave the state first."""
    import importlib
    from . import mesh, project, store, pick, cut, selection, contour, strokes, state
    for module in (mesh, project, store, pick, cut, selection, contour, strokes, state):
        importlib.reload(module)
    node_type = hou.nodeType(hou.sopNodeTypeCategory(), "AX_quad_draw")
    if hou.isUIAvailable() and node_type is not None:
        if hou.ui.isRegisteredViewerState(STATE_NAME):
            hou.ui.unregisterViewerState(STATE_NAME)
        ensure_state(node_type)
