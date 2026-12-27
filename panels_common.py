"""Memory & Index · Shared panel helpers.

Split out of ``panels.py`` (the deploy validator warns above 300 lines).
Panels register via the ``@ext.panel`` decorator at import time, so
``panels.py`` imports every part — importing it registers all three panels
exactly as before.
"""
from __future__ import annotations

import logging

from imperal_sdk import ui

from app import (
    age,
    load_repo_summaries,
    repo_name,
)
from app import ts as app_ts   # aliased: bare `ts` reads as a variable at call sites

log = logging.getLogger("memory-index")


_VIEW_STATE = ("repo", "section", "forget", "confirm", "node_id", "token", "cat", "delete_fact", "lifecycle",
               "fwhat", "fkey", "fproj", "page")


def _nav(_omit: tuple = (), **state):
    """A SELF-DESCRIBING navigation into the memory panel.

    Every view-state param is sent on every click — the ones not named by the
    caller are sent as empty strings rather than omitted. That is the whole
    point: params from a click are merged onto the panel's current state, so an
    omitted param KEEPS its old value. That is how "How is this stored?" broke
    repo clicks — it set section=storage, and a later click carrying only
    repo=... left section=storage in place, so the explainer stayed on screen
    and the repo never opened.

    Sending the full set makes each click describe the whole view instead of a
    delta, which fixes the bug whether or not the host merges — no guessing
    about host behaviour required.

    ``_omit`` drops a key from the payload entirely, for the one case where
    something else owns it: ui.Graph injects the clicked node's id as
    ``node_id``, so that key must not be pinned to "" by the action itself.
    """
    unknown = set(state) - set(_VIEW_STATE)
    if unknown:  # a typo'd param would silently never reach the panel
        raise ValueError(f"unknown view-state param(s): {sorted(unknown)}")
    params = {k: str(state.get(k) or "") for k in _VIEW_STATE if k not in _omit}
    return ui.Call("__panel__memory", **params)


def _back(label: str, action) -> ui.UINode:
    """The one back control, so every view's ← looks and behaves the same.

    Lives here rather than in panels_memory because three different views need
    it now — the repo view, the storage explainer and the clicked-node card.
    """
    return ui.Button(label=f"← {label}", variant="ghost", size="sm",
                     icon="ArrowLeft", on_click=action)


def _err(message: str) -> ui.Stack:
    return ui.Stack(children=[ui.Alert(message=message, type="error")])


def _empty(title: str, message: str) -> ui.Stack:
    """Empty state. ui.Empty carries only the message, so the headline is a
    separate ui.Header — the component takes (message, icon, action) and
    silently has no title/description slot."""
    return ui.Stack(direction="v", gap=2, children=[
        ui.Header(text=title, level=3),
        ui.Empty(message=message, icon="BrainCircuit"),
    ])


async def _inventory(ctx) -> list[dict]:
    """Lightweight per-repo inventory (names and counts only, no N+1 graph/note fetches)."""
    rows, _ = await load_repo_summaries(ctx)
    return rows
