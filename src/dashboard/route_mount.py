"""Mount instance routes around the core router list.

A routes entry is a module path string, or a dict with "module" and an optional
early flag. early: true mounts that module before the core list so it can beat
a core catch-all on the same prefix. Every other entry stays after the core
list, in config order. A failed import is a warning and does not stop startup.
"""

import importlib


def _route_module_path(route_def):
    """Module path from a routes entry. A string is the path. A dict uses "module"."""
    if isinstance(route_def, dict):
        return route_def.get("module", "")
    return route_def


def _route_is_early(route_def) -> bool:
    """True only for a dict whose early flag is boolean true."""
    return isinstance(route_def, dict) and route_def.get("early") is True


def _include_config_route(app, module_path) -> None:
    """Mount one instance route. A failed import is a warning, not a startup error."""
    try:
        mod = importlib.import_module(f"src.{module_path}")
        if hasattr(mod, "router"):
            app.include_router(mod.router)
            print(f"[app] Registered route: {module_path}")
    except Exception as e:
        print(f"[app] Warning: Failed to load route {module_path}: {e}")


def mount_configured_routes(app, core_routers, route_defs) -> None:
    """Mount early instance routes, then the core list, then the remaining instance routes.

    Each early module is mounted once and skipped in the later pass.
    """
    route_defs = list(route_defs or [])
    mounted_early = set()
    for route_def in route_defs:
        if not _route_is_early(route_def):
            continue
        module_path = _route_module_path(route_def)
        if module_path in mounted_early:
            continue
        mounted_early.add(module_path)
        _include_config_route(app, module_path)

    for router_module in core_routers:
        app.include_router(router_module.router)

    for route_def in route_defs:
        if _route_is_early(route_def):
            continue
        module_path = _route_module_path(route_def)
        if module_path in mounted_early:
            continue
        _include_config_route(app, module_path)
