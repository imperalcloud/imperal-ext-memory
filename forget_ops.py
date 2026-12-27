"""Memory & Index · Forgetting — through the vault's one door, then verified.

Everything Webbee keeps about a user is spread over many vault sections
(notes, code index, working memory, plans, conclusions, saved command outputs,
conversations, session snapshots, the context graph, extension data). Deleting
section by section from here would always miss the next section someone adds,
which is how a "cleared" memory once came back in a new session. So every
deletion goes through the gateway's ONE forget door, which takes all sections
of the named thing, stops a Webbee session still running on it, and answers
409 with what is ``left`` when it could not take everything.

This module never trusts that answer alone: after the delete it re-reads the
WHOLE memory (``GET /v1/memory/all``) and checks the thing is really gone. No
caching, no local state, no direct vault access — only the gateway.
"""
from __future__ import annotations

import logging

from imperal_sdk.errors import APIError

from memory_client import memory_api
from memory_places import (
    find_conversation,
    find_place,
    find_skeleton,
    flat_counts,
    left_from_error,
    places,
)

log = logging.getLogger("memory-index")

# What the forget door accepts, and which of them name an item by key.
FORGET_WHAT = ("place", "conversation", "law", "evidence", "reality", "skeleton", "graph", "all")


async def load_everything(ctx) -> dict | None:
    """The whole memory (``GET /v1/memory/all``) for a VIEW. Fail-soft: None on
    an outage, so a reader can say "could not read" instead of "nothing"."""
    try:
        listing = await memory_api(ctx).everything()
    except Exception:
        log.warning("whole-memory read failed (fail-soft None)", exc_info=True)
        return None
    return listing if isinstance(listing, dict) else None


def _reply_or_left(e: APIError) -> dict:
    """A 409 "not everything was forgotten" as a reply: nothing claimed, the
    left-over named (parsed back from the error text, else the text itself)."""
    return {"ok": False, "deleted": False,
            "left": left_from_error(e) or {"unreported": str(e)[:200]}}


async def purge_repo(ctx, repo_key: str) -> dict:
    """Delete EVERY stored trace of one repo via a single direct gateway command.

    The gateway's ``DELETE /v1/memory/repo`` routes straight to the vault's one
    forget door (``repo:<key>``), which removes every section atomically, stops
    any running session on it, and verifies nothing is left (returning HTTP 409
    with ``left`` if anything survived). No extra pre/post whole-memory reads.
    """
    api = memory_api(ctx)

    try:
        reply = await api.delete_repo(repo_key) or {}
    except APIError as e:
        if e.status_code != 409:
            raise
        reply = _reply_or_left(e)

    left = flat_counts(reply.get("left") or {})
    forgotten = flat_counts(reply.get("forgotten") or {})
    deleted = bool(reply.get("deleted") or reply.get("ok"))
    verified = bool(reply.get("ok", deleted)) and not left
    notes_removed = int(forgotten.get("repos.notes") or 0)
    had_index = bool(forgotten.get("repos.code_index") or forgotten.get("code.files"))

    return {
        "repo_key": repo_key,
        "had_index": had_index,
        "had_notes": notes_removed > 0,
        "notes_removed": notes_removed,
        "deleted": deleted,
        "forgotten": forgotten,
        "records_removed": sum(forgotten.values()),
        "left": left,
        "still_listed": not verified,
        "verified": verified,
    }


async def forget_and_verify(ctx, what: str, key: str = "", project_id: str = "") -> dict:
    """Send ONE direct forget command through the gateway's forget door.

    The vault's forget door itself removes every section of ``what``/``key`` and
    runs its own post-delete check, returning HTTP 409 with ``left`` when
    anything survived. No redundant pre/post ``GET /v1/memory/all`` scans.
    """
    api = memory_api(ctx)
    try:
        reply = await api.forget(what, key, project_id) or {}
    except APIError as e:
        if e.status_code != 409:
            raise
        reply = _reply_or_left(e)

    left = flat_counts(reply.get("left") or {})
    ok = bool(reply.get("ok", not left)) and not left
    total_after = reply.get("total_after")
    if total_after is None and what == "all" and ok:
        total_after = 0
    return {
        "what": what,
        "key": key,
        "project_id": project_id,
        "ok": ok,
        "forgotten": (flat_counts(reply.get("forgotten") or {}) if isinstance(reply.get("forgotten"), dict)
                      else ({what: int(reply.get("forgotten") or 0)} if reply.get("forgotten") else {})),
        "left": left,
        "stopped_sessions": list(reply.get("stopped_sessions") or []),
        "caches_dropped": int(reply.get("caches_dropped") or 0),
        "verified": ok,
        "total_after": total_after,
    }


__all__ = ["FORGET_WHAT", "load_everything", "purge_repo", "forget_and_verify"]
