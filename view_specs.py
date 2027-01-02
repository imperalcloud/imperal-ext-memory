"""Canonical Zero-Worker ViewSpec v1 declarations (Master Spec §5.2).

Pure JSON-serializable ViewSpec contracts rendered natively by @imperal/ui-kit/view-spec
(Panel, Webbee Desktop, Webbee Mobile) without invoking a Python worker per click.
"""
from __future__ import annotations

from typing import Any

VIEW_SPECS: list[dict[str, Any]] = [
    {
        "schema_version": 1,
        "view_id": "memory_repos",
        "title": "Memory & Index",
        "subtitle": "Indexed repositories and code graphs",
        "slot": "left",
        "icon": "BrainCircuit",
        "layout": "list",
        "source": {
            "kind": "command",
            "command": "list_repos",
            "filters": {},
            "limit": 100
        },
        "columns": [
            {
                "key": "repo_id",
                "label": "Repository",
                "kind": "code",
                "sortable": False,
                "align": "left"
            },
            {
                "key": "symbols",
                "label": "Symbols",
                "kind": "number",
                "sortable": False,
                "align": "right"
            }
        ],
        "fields": [],
        "actions": [
            {
                "id": "overview",
                "label": "Overview",
                "command": "memory_overview",
                "params": {},
                "variant": "secondary",
                "destructive": False,
                "scope": "global"
            },
            {
                "id": "delete_repo",
                "label": "Delete",
                "command": "delete_repo",
                "params": {},
                "variant": "danger",
                "confirm": "Delete this indexed repo?",
                "destructive": True,
                "scope": "row"
            }
        ],
        "blocks": [],
        "refresh": "manual",
        "refresh_signals": [],
        "empty_state": "No repositories indexed yet.",
        "center_overlay": False,
        "priority": "critical",
        "skeleton": {
            "variant": "list",
            "rows": 5
        }
    },
    {
        "schema_version": 1,
        "view_id": "memory_workspace",
        "title": "Repo Memory & Facts",
        "subtitle": "Notes, cross-repo contracts, and user facts",
        "slot": "center",
        "icon": "BrainCircuit",
        "layout": "dashboard",
        "columns": [],
        "fields": [],
        "actions": [],
        "blocks": [
            {
                "id": "memory_metrics",
                "kind": "metrics",
                "title": "Memory Overview",
                "source": {
                    "kind": "command",
                    "command": "memory_overview",
                    "filters": {}
                },
                "columns": [],
                "fields": [],
                "actions": [],
                "priority": "critical",
                "skeleton": {
                    "variant": "metrics",
                    "rows": 2,
                    "columns": 3
                }
            },
            {
                "id": "notes_table",
                "kind": "table",
                "title": "Memory Notes",
                "source": {
                    "kind": "command",
                    "command": "list_notes",
                    "filters": {},
                    "limit": 100
                },
                "columns": [
                    {
                        "key": "title",
                        "label": "Note",
                        "kind": "text",
                        "sortable": False,
                        "align": "left"
                    },
                    {
                        "key": "scope",
                        "label": "Scope",
                        "kind": "badge",
                        "sortable": False,
                        "align": "left"
                    },
                    {
                        "key": "updated_at",
                        "label": "Updated",
                        "kind": "date",
                        "sortable": False,
                        "align": "left"
                    }
                ],
                "fields": [],
                "actions": [
                    {
                        "id": "add_note",
                        "label": "Add Note",
                        "command": "add_note",
                        "params": {},
                        "variant": "primary",
                        "destructive": False,
                        "scope": "global"
                    },
                    {
                        "id": "delete_note",
                        "label": "Delete",
                        "command": "delete_note",
                        "params": {},
                        "variant": "danger",
                        "confirm": "Delete this note?",
                        "destructive": True,
                        "scope": "row"
                    }
                ],
                "priority": "normal",
                "skeleton": {
                    "variant": "table",
                    "rows": 5,
                    "columns": 3
                }
            },
            {
                "id": "facts_table",
                "kind": "table",
                "title": "User Facts",
                "source": {
                    "kind": "command",
                    "command": "list_user_facts",
                    "filters": {},
                    "limit": 100
                },
                "columns": [
                    {
                        "key": "key",
                        "label": "Key",
                        "kind": "code",
                        "sortable": False,
                        "align": "left"
                    },
                    {
                        "key": "value",
                        "label": "Fact",
                        "kind": "text",
                        "sortable": False,
                        "align": "left"
                    }
                ],
                "fields": [],
                "actions": [
                    {
                        "id": "add_fact",
                        "label": "Add Fact",
                        "command": "add_user_fact",
                        "params": {},
                        "variant": "secondary",
                        "destructive": False,
                        "scope": "global"
                    }
                ],
                "priority": "deferred",
                "skeleton": {
                    "variant": "table",
                    "rows": 4,
                    "columns": 2
                }
            }
        ],
        "refresh": "manual",
        "refresh_signals": [],
        "center_overlay": False,
        "priority": "normal",
        "skeleton": {
            "variant": "card",
            "rows": 4
        }
    }
]


def register_view_specs(ext: Any) -> list[dict[str, Any]]:
    """Register canonical ViewSpec declarations on ``ext`` when the runtime SDK supports ``ext.views``."""
    try:
        from imperal_sdk.view_spec import validate_view_spec
        validated = [validate_view_spec(item) for item in VIEW_SPECS]
        views_map = getattr(ext, "views", None)
        if isinstance(views_map, dict):
            for spec in validated:
                views_map[spec.view_id] = spec
        return [spec.to_manifest() for spec in validated]
    except Exception:
        # Backward-compatible with pre-6.20 SDK worker venvs during rolling upgrades.
        return [dict(item) for item in VIEW_SPECS]
