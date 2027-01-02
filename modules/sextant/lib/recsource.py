"""Recording-source rig loader for sextant (`API = 1`).

Loads a conferencing platform's rig module by name through the `regatta` core (`common.module_path`
and `common.load_source`), checks `API == 1` and the five interface calls (`listed`, `look`, `fetch`,
`captions`, `notes`), and refuses any other API or incomplete rig. Names no platform itself (R23).
"""
from __future__ import annotations

import importlib.util
import re
import stat
import sys
import threading
from pathlib import Path
from types import ModuleType
from typing import Any

API = 1
REQUIRED_CALLS = ("listed", "look", "fetch", "captions", "notes")
_RIG_NAME_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
_LOAD_LOCK = threading.Lock()
_CACHE: dict[tuple[str, str, int, int, int], ModuleType] = {}


class Refused(Exception):
    """Raised when a recording rig cannot be resolved, loaded, or fails the API contract."""


def _parse_rig_name(name: str) -> tuple[str, str]:
    """Return `(module_name, lib_stem)` for a rig name (`<stem>` or `<stem>-rig`), else raise Refused."""
    if not isinstance(name, str) or not _RIG_NAME_RE.fullmatch(name):
        raise Refused(f"invalid recording rig name: {name!r}")
    if name.endswith("-rig"):
        stem = name[:-4]
        module_name = name
    else:
        stem = name
        module_name = f"{name}-rig"
    if not stem or stem.endswith("-rig") or not _RIG_NAME_RE.fullmatch(stem):
        raise Refused(f"invalid recording rig name: {name!r}")
    return module_name, stem.replace("-", "_")


def _load_sibling_find_core() -> ModuleType:
    fc_path = Path(__file__).resolve().parent / "find_core.py"
    if not fc_path.is_file():
        raise Refused(f"regatta core locator missing at {fc_path}")
    spec = importlib.util.spec_from_file_location("sextant_recsource_find_core", str(fc_path))
    if spec is None or spec.loader is None:
        raise Refused(f"regatta core locator unreadable at {fc_path}")
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)  # cq: path-load loads sibling find_core when loaded by path
    except (OSError, ImportError, SyntaxError, ValueError) as exc:
        raise Refused(f"regatta core locator failed to load ({exc})") from exc
    return mod


def _is_regatta_core(mod: Any) -> bool:
    return (
        mod is not None
        and callable(getattr(mod, "module_path", None))
        and callable(getattr(mod, "load_source", None))
    )


def _load_core(core: ModuleType | None = None) -> ModuleType:
    if core is not None:
        if not _is_regatta_core(core):
            raise Refused("regatta core missing required module_path/load_source interface")
        return core
    with _LOAD_LOCK:
        existing = sys.modules.get("common")
        if _is_regatta_core(existing):
            try:
                import common  # type: ignore[import-not-found]
            except (ImportError, OSError, SyntaxError, ValueError) as exc:
                raise Refused(f"regatta core failed to load ({exc})") from exc
            if _is_regatta_core(common):
                return common
        fc = _load_sibling_find_core()
        hooks_dir = fc.find_hooks()
        if not hooks_dir:
            raise Refused("regatta core unavailable")
        if hooks_dir in sys.path:
            sys.path.remove(hooks_dir)
        sys.path.insert(0, hooks_dir)  # cq: path-load places regatta core hooks ahead of unrelated common modules
        if "common" not in sys.modules:
            try:
                import common  # type: ignore[import-not-found]
            except (ImportError, OSError, SyntaxError, ValueError) as exc:
                raise Refused(f"regatta core failed to load ({exc})") from exc
            if _is_regatta_core(common):
                return common
            raise Refused("regatta core missing required module_path/load_source interface")
        cached = sys.modules.get("regatta_core_common")
        if _is_regatta_core(cached):
            return cached
        common_path = Path(hooks_dir) / "common.py"
        spec = importlib.util.spec_from_file_location("regatta_core_common", str(common_path))
        if spec is None or spec.loader is None:
            raise Refused(f"regatta core unreadable at {common_path}")
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)  # cq: path-load loads regatta core when sys.modules['common'] is unrelated
        except (OSError, ImportError, SyntaxError, ValueError) as exc:
            raise Refused(f"regatta core failed to load ({exc})") from exc
        if not _is_regatta_core(mod):
            raise Refused("regatta core missing required module_path/load_source interface")
        sys.modules["regatta_core_common"] = mod
        return mod


def validate(source: Any, *, name: str = "source") -> Any:
    """Verify `source` implements recording-source `API == 1` and all five required callables."""
    api = getattr(source, "API", None)
    if isinstance(api, bool) or api != API:
        raise Refused(f"recording source {name!r} has API {api!r}, expected {API}")
    missing = [call for call in REQUIRED_CALLS if not callable(getattr(source, call, None))]
    if missing:
        raise Refused(f"recording source {name!r} is missing required call(s): {', '.join(missing)}")
    return source


def load(name: str, *, core: ModuleType | None = None) -> ModuleType:
    """Load recording rig `name` (`<stem>` or `<stem>-rig`) through the core and validate `API == 1`."""
    module_name, lib_stem = _parse_rig_name(name)
    common = _load_core(core)
    try:
        mod_root = common.module_path(module_name)
    except (OSError, AttributeError, ValueError) as exc:
        raise Refused(f"recording rig {module_name!r} lookup failed ({exc})") from exc
    if not mod_root:
        raise Refused(f"recording rig {module_name!r} is not installed")
    lib_path = Path(mod_root) / "lib" / f"{lib_stem}lib.py"
    try:
        st = lib_path.stat()
        real_path = str(lib_path.resolve(strict=True))
    except (OSError, RuntimeError) as exc:
        raise Refused(f"recording rig {module_name!r} library unreadable at {lib_path} ({exc})") from exc
    if not stat.S_ISREG(st.st_mode):
        raise Refused(f"recording rig {module_name!r} library is not a regular file at {lib_path}")
    cache_key = (module_name, real_path, st.st_ino, st.st_mtime_ns, st.st_size)
    mod_key = f"regatta_recsource_{lib_stem}"
    with _LOAD_LOCK:
        cached = _CACHE.get(cache_key)
        if cached is not None:
            return cached
        sys.modules.pop(mod_key, None)
        try:
            mod = common.load_source(mod_key, str(lib_path))
        except Exception as exc:  # cq: broad-except arbitrary rig module code may raise at import
            sys.modules.pop(mod_key, None)
            raise Refused(f"recording rig {module_name!r} failed to load ({exc})") from exc
        try:
            validated = validate(mod, name=module_name)
        except Refused:
            sys.modules.pop(mod_key, None)
            raise
        _CACHE[cache_key] = validated
        return validated


def available(name: str, *, core: ModuleType | None = None) -> bool:
    """Return True when rig `name` resolves and passes API validation, False otherwise."""
    try:
        load(name, core=core)
    except Refused:
        return False
    return True
