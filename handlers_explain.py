"""Memory & Index · The 'where is this actually stored' explainer.

Split out of ``handlers.py``: the deploy validator warns on modules over 300
lines, and the four concerns here (params, reads, explainer, writes) are
genuinely separate. ``handlers.py`` re-exports every name, so `import
handlers` and the tests that use it keep working unchanged.
"""
from __future__ import annotations

from app import (
    MAX_ENTRIES,
    NOTE_CHARS,
    ActionResult,
    _user_id,
    chat,
    load_repo_summaries,
    safe_err,
)
from handlers_params import EmptyParams
from models import MemoryExplainerRecord


@chat.function(
    "explain_memory",
    action_type="read",
    data_model=MemoryExplainerRecord,
    description=("Explain exactly where Webbee's memory about your code is stored, what "
                 "each store holds, who writes it and when it updates — with live counts "
                 "from your own account."),
)
async def fn_explain_memory(ctx, params: EmptyParams) -> ActionResult:
    """Plain-language map of the memory subsystem, filled with the caller's real numbers."""
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    try:
        rows, _ = await load_repo_summaries(ctx)
    except Exception as e:
        return ActionResult.error(f"Failed to inspect memory: {safe_err(e)}")

    index_keys = {r["repo_key"] for r in rows if r.get("has_index") and r.get("repo_key")}
    note_keys = {r["repo_key"] for r in rows if r.get("has_notes") and r.get("repo_key")}
    total_notes = sum(int(r.get("note_count") or 0) for r in rows)
    total_chunks = sum(int(r.get("embedded_chunks") or 0) for r in rows if r.get("has_index"))
    orphans = sorted(k for k in note_keys - index_keys if k)

    stores = [
        {
            "name": "Code index",
            "where": "Tenant Vault, repos/{repo_key} (one file per repo, with its notes)",
            "holds": ("File and language counts, how many functions/classes exist, key "
                      "symbols with file:line, semantic-chunk count, the exact commit."),
            "written_by": "The Webbee terminal coding agent, when it indexes a repo.",
            "updates": "Rebuilt from the source tree on each indexing pass.",
            "editable": False,
            "why_not_editable": ("It is derived from your actual files — the next pass "
                                 "would overwrite any edit, so editing could only mislead."),
            "your_count": len(index_keys),
        },
        {
            "name": "Durable notes",
            "where": "Tenant Vault, repos/{repo_key} (one file per repo, with its code index)",
            "holds": ("Prose facts learned while coding: conventions, architecture, "
                      "build/test commands, gotchas — with file citations."),
            "written_by": ("A distiller that runs at the tail of a coding turn, after the "
                           "answer was already delivered."),
            "updates": (f"Newest {MAX_ENTRIES} kept per repo; a re-confirmed fact replaces "
                        f"its older copy; each note is capped at {NOTE_CHARS} chars and "
                        f"kept with no expiry until it is replaced or deleted."),
            "editable": True,
            "why_not_editable": "",
            "your_count": total_notes,
        },
        {
            "name": "Semantic chunks",
            "where": "Vector store, referenced from the code index",
            "holds": "Embedded slices of your code used for meaning-based search.",
            "written_by": "The same indexing pass that builds the code index.",
            "updates": "Regenerated with the index; vectors_ready shows if search is live.",
            "editable": False,
            "why_not_editable": "Derived data — regenerated from your files.",
            "your_count": total_chunks,
        },
        {
            "name": "Everything else",
            "where": ("Tenant Vault, other sections — working memory, goals and plans, "
                      "proven conclusions, saved command outputs, conversations, session "
                      "snapshots, rules, context graph, extension data"),
            "holds": "What Webbee carries between turns and sessions, per repo and for the account.",
            "written_by": "Webbee while it works (kernel and terminal agent).",
            "updates": "Continuously; kept until forgotten.",
            "editable": False,
            "why_not_editable": ("Shown in full by memory_overview; removed only through "
                                 "forget_memory / delete_repo via the vault's one forget door."),
            "your_count": None,
        },
    ]

    data = {
        "stores": stores,
        "repo_count": len(index_keys | note_keys),
        "indexed_repo_count": len(index_keys),
        "note_repo_count": len(note_keys),
        "total_notes": total_notes,
        "max_notes_per_repo": MAX_ENTRIES,
        "note_char_limit": NOTE_CHARS,
        "orphan_note_repos": orphans,
    }

    orphan_line = ""
    if orphans:
        orphan_line = (f"\n⚠ {len(orphans)} repo(s) have notes but no current index "
                       f"(usually an older checkout path): {', '.join(k[:12] for k in orphans[:5])}")
    return ActionResult.success(
        data=data,
        summary=(f"Your repo memory: {len(index_keys)} code index(es), "
                 f"{total_notes} durable note(s) across {len(note_keys)} repo(s).\n"
                 f"• Code index — rebuilt from your files each indexing pass (read-only)\n"
                 f"• Durable notes — distilled after coding turns, newest {MAX_ENTRIES} per "
                 f"repo, no expiry (editable)\n"
                 f"• Semantic chunks — regenerated with the index (read-only)\n"
                 f"• Everything else (working memory, plans, conclusions, outputs, "
                 f"conversations, graph) — see memory_overview; forget_memory removes it"
                 + orphan_line))
