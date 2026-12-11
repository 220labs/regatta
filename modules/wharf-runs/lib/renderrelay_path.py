"""Locate and load bin/renderrelay.py for wharf-runs adapters (even under bare `__file__`)."""
import os
import sys
from pathlib import Path
from typing import Any, Optional

import core_path


def load(adapter_file: Optional[str] = None, respect_council: bool = False) -> Any:
    """Import bin/renderrelay.py for an adapter (even when loaded by bare `__file__` under bin/harness), or None."""
    core_path.add()
    common = None
    try:
        import common as _c
        common = _c
    except ImportError:
        pass
    if respect_council and not (common and common.unattended_caller()) and "COUNCIL_RENDER_RELAY" in os.environ:
        ov = os.environ["COUNCIL_RENDER_RELAY"]
        if not ov or not os.path.isfile(ov):
            return None
        if common:
            return common.load_source("renderrelay", ov)
        d = os.path.dirname(os.path.abspath(ov))
        if d not in sys.path:
            sys.path.insert(0, d)   # cq: path-load load overridden renderrelay script
        import renderrelay
        return renderrelay
    if "renderrelay" in sys.modules:
        return sys.modules["renderrelay"]
    dirs = []
    if adapter_file and os.sep in adapter_file:
        dirs.append(os.path.dirname(os.path.dirname(os.path.abspath(adapter_file))))
    if "__file__" in globals():
        dirs.append(str(Path(__file__).resolve().parents[1] / "bin"))
    if common:
        found = common.tool("renderrelay.py")
        if found:
            dirs.append(os.path.dirname(str(found)))
    for d in dirs:
        candidate = os.path.join(d, "renderrelay.py")
        if os.path.isfile(candidate):
            if common:
                return common.load_source("renderrelay", candidate)
            if d not in sys.path:
                sys.path.insert(0, d)   # cq: path-load load wharf-runs bin renderrelay
            import renderrelay
            return renderrelay
    return None
