"""Contract tests for Zero-Worker ViewSpec v1 declarations (Master Spec §5.2)."""
from __future__ import annotations

import json
from pathlib import Path

from view_specs import VIEW_SPECS

ROOT = Path(__file__).resolve().parent.parent


def test_view_specs_match_manifest_and_schema():
    manifest = json.loads((ROOT / "imperal.json").read_text(encoding="utf-8"))
    views = manifest.get("views")
    assert isinstance(views, list) and len(views) == len(VIEW_SPECS)
    assert len(views) >= 1

    tool_names = {t["name"] for t in manifest.get("tools", []) if isinstance(t, dict) and "name" in t}
    seen_ids = set()
    for view in views:
        assert view.get("schema_version") == 1
        vid = view.get("view_id")
        assert isinstance(vid, str) and vid and vid not in seen_ids
        seen_ids.add(vid)
        assert isinstance(view.get("title"), str) and view["title"].strip()
        assert view.get("slot") in ("left", "center", "right", "overlay")
        src = view.get("source")
        if isinstance(src, dict) and src.get("kind") == "command":
            assert src["command"] in tool_names, f"unknown source command: {src['command']}"
        for action in view.get("actions", []):
            cmd = action.get("command")
            if cmd:
                assert cmd in tool_names, f"unknown action command: {cmd}"
        for block in view.get("blocks", []):
            bsrc = block.get("source")
            if isinstance(bsrc, dict) and bsrc.get("kind") == "command":
                assert bsrc["command"] in tool_names, f"unknown block command: {bsrc['command']}"
            for action in block.get("actions", []):
                cmd = action.get("command")
                if cmd:
                    assert cmd in tool_names, f"unknown block action command: {cmd}"

    # Validate against canonical Pydantic ViewSpec when imperal-sdk >= 6.20 is present
    try:
        from imperal_sdk.view_spec import validate_view_spec
    except ImportError:
        return
    for view in views:
        validated = validate_view_spec(view)
        assert validated.view_id == view["view_id"]
