"""Memory & Index · The storage explainer — a BODY, not a panel.

This module deliberately registers NO panel; see the note at the bottom of the
file for why that matters (two center panels fight over one surface). It just
builds the explainer tree, and ``panels_memory`` renders it at
``section=storage`` inside the single center panel.
"""
from __future__ import annotations

import logging

from imperal_sdk import ui

from app import (
    MAX_ENTRIES,
    NOTE_CHARS,
    load_repo_summaries,
)
from panels_common import _err, _nav

log = logging.getLogger("memory-index")

# Where these two stores live: ONE Tenant Vault file per repo holds the code
# index and the durable notes together. Everything ELSE a repo leaves (working
# memory, plans, conclusions, …) is in other vault sections — card 4 below, and
# forget_ops.purge_repo, which erases all of it.
_VAULT_FILE = "Tenant Vault, repos/{repo key} — one file per repo"


async def storage_body(ctx, back_repo: str = ""):
    """The explainer tree, renderable from ANYWHERE (not only its own panel).

    Exists as a function rather than only a panel because a second
    ``slot="center"`` panel is not reliably mounted as an overlay target, so
    the button in the left panel routes to the memory panel with
    ``section=storage`` instead — one center surface, sections inside it. That
    is the same shape the admin extension uses (one center panel, ``section=``
    parameter), and it is what makes the button actually open something.

    ``back_repo`` renders a way back to the repo the user came from; empty
    means it was opened without repo context (from the inventory), where there
    is nothing to go back to.
    """
    try:
        rows, _ = await load_repo_summaries(ctx)
    except Exception as e:
        log.error("storage panel load error: %s", e)
        return _err("Could not read your storage summary — try again shortly.")

    index_keys = {r["repo_key"] for r in rows if r.get("has_index") and r.get("repo_key")}
    note_keys = {r["repo_key"] for r in rows if r.get("has_notes") and r.get("repo_key")}
    total_notes = sum(int(r.get("note_count") or 0) for r in rows)
    total_chunks = sum(int(r.get("embedded_chunks") or 0) for r in rows if r.get("has_index"))
    orphans = sorted(note_keys - index_keys)

    stores = [
        ui.Card(title="1. Code index — the structural map",
                content=ui.Stack(direction="v", gap=1, children=[
                    ui.KeyValue(items=[
                        {"key": "Stored at", "value": _VAULT_FILE},
                        {"key": "Written by", "value": "the terminal coding agent, while indexing"},
                        {"key": "Updates", "value": "on every indexing pass — fully rebuilt, never patched"},
                        {"key": "Holds", "value": "file/language counts, symbol counts, key symbols "
                                                  "with file:line, semantic-chunk count, the commit"},
                        {"key": "Your repos here", "value": str(len(index_keys))},
                    ]),
                    ui.Text(content="Read-only on purpose: it is derived from your source tree, "
                                    "so a hand edit would vanish on the next pass."),
                ])),
        ui.Card(title="2. Durable notes — what Webbee learned",
                content=ui.Stack(direction="v", gap=1, children=[
                    ui.KeyValue(items=[
                        {"key": "Stored at", "value": _VAULT_FILE},
                        {"key": "Written by", "value": "the distiller, at the tail of a coding turn"},
                        {"key": "Updates", "value": "same fact re-confirmed = refreshed in place, "
                                                    "moved to newest"},
                        {"key": "Kept for", "value": "no expiry — until replaced, deleted or erased"},
                        {"key": "Caps", "value": f"{MAX_ENTRIES} newest notes per repo, "
                                                 f"{NOTE_CHARS} chars each"},
                        {"key": "Your notes", "value": f"{total_notes} across {len(note_keys)} repo(s)"},
                    ]),
                    ui.Text(content="Editable by you. Secrets are stripped and prompt-fence "
                                    "characters defused before anything is saved, because notes "
                                    "are fed back to the coding agent on later turns."),
                ])),
        ui.Card(title="3. Semantic chunks — meaning search",
                content=ui.Stack(direction="v", gap=1, children=[
                    ui.KeyValue(items=[
                        {"key": "Stored", "value": "inside the code index, as vectors"},
                        {"key": "Updates", "value": "together with the index"},
                        {"key": "Used for", "value": "finding code by meaning, not just by name"},
                        {"key": "Your chunks",
                         "value": str(total_chunks)},
                    ]),
                ])),
        ui.Card(title="4. Everything else Webbee holds",
                content=ui.Stack(direction="v", gap=1, children=[
                    ui.Text(content=(
                        "Besides the index and the notes, the vault keeps working memory, "
                        "goals and plans, proven conclusions, saved command outputs, "
                        "conversations, session snapshots, rules, the context graph and "
                        "extension data — per repo and for your account. All of it is "
                        "shown, as stored, under 'Everything Webbee holds', and every delete "
                        "goes through one forget door and is checked by reading it all again.")),
                    ui.Button(label="Everything Webbee holds", variant="secondary", size="sm",
                              icon="Database", on_click=_nav(section="everything")),
                ])),
    ]

    children = []
    if back_repo:
        children.append(ui.Button(label="← Back to repo", variant="ghost", size="sm",
                                  on_click=_nav(repo=back_repo)))
    children += [
        ui.Header(text="Where your repo memory lives",
                  subtitle="Every store, who writes it, and when it changes"),
        ui.Stats(children=[
            ui.Stat(label="Indexed repos", value=str(len(index_keys))),
            ui.Stat(label="Repos with notes", value=str(len(note_keys))),
            ui.Stat(label="Total notes", value=str(total_notes)),
            ui.Stat(label="Retention", value="no expiry"),
        ]),
    ]
    children.extend(stores)

    children.append(ui.Card(title="Repo identity — why memory can look 'lost'",
                            content=ui.Stack(direction="v", gap=1, children=[
        ui.Text(content=(
            "Both stores are keyed by a repo key derived from the repository's "
            "git remote. A repo without a remote falls back to a hash of its path, "
            "so the same code in a different folder or worktree gets a different "
            "key — and its earlier notes stay under the old one.")),
        (ui.Alert(type="warning", message=(
            f"{len(orphans)} repo(s) have notes but no code index: "
            f"{', '.join(k[:12] for k in orphans[:8])}. Their notes are intact, "
            "just filed under an identity that is not indexed right now."))
         if orphans else
         ui.Alert(type="success", message="Every repo with notes also has a live code index.")),
    ])))

    return ui.Stack(direction="v", gap=2, children=children)


# NO @ext.panel HERE — deliberately, and this is the whole bug of this round.
#
# Two panels declaring slot="center" compete for ONE center surface, and the
# one registered FIRST wins it. This extension had exactly that: `storage` and
# `memory` both center. Whichever imported first took the slot, and the other
# one's responses went nowhere:
#
#   * round 1: `memory` registered first -> repo view rendered, and the
#     "How is this stored?" button appeared to do nothing.
#   * round 2: panels_memory started importing `storage_body` from here, which
#     imports THIS module before `memory` is registered -> `storage` took the
#     slot, so the explainer showed and the repo view went blank.
#
# So the two symptoms were never two bugs; they were the same zero-sum fight
# over one slot, and each "fix" only swapped the winner. The extensions that
# work (admin, billing, automations) each register exactly ONE center panel and
# switch views with a parameter inside it. That is what this file does now: the
# explainer is a FUNCTION rendered by the memory panel at section=storage, so
# no second center panel exists to steal the surface.
__all__ = ["storage_body"]
