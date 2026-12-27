"""Memory & Index · Read tools — inventory, one repo's index, one repo's notes.

Split out of ``handlers.py``: the deploy validator warns on modules over 300
lines, and the four concerns here (params, reads, explainer, writes) are
genuinely separate. ``handlers.py`` re-exports every name, so `import
handlers` and the tests that use it keep working unchanged.
"""
from __future__ import annotations

from app import (
    MAX_ENTRIES,
    ActionResult,
    _user_id,
    age,
    chat,
    known_repos,
    load_one_repo,
    load_repo_summaries,
    repo_name,
    safe_err,
)
from handlers_params import EmptyParams, RepoParams, _notes_payload, _resolve_notes
from models import NoteListResponse, RepoIndexRecord, RepoListResponse


@chat.function(
    "list_repos",
    action_type="read",
    data_model=RepoListResponse,
    description=("List every repository Webbee holds memory for — code index size, "
                 "languages, how many durable notes, and how fresh each one is. "
                 "Works on every surface (panel, Telegram, terminal)."),
)
async def fn_list_repos(ctx, params: EmptyParams) -> ActionResult:
    """Lightweight inventory of the caller's repo memory: names & counts only."""
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    try:
        summaries, _ = await load_repo_summaries(ctx)
    except Exception as e:
        return ActionResult.error(f"Failed to read repo memory: {safe_err(e)}")

    rows: list[dict] = []
    for s in summaries:
        if s.get("has_index"):
            rows.append({
                "repo_key": s.get("repo_key", ""),
                "repo_root": s.get("repo_root"),
                "place_kind": s.get("place_kind") or "repo",
                "file_count": s.get("file_count"),
                "languages": s.get("languages"),
                "symbol_kinds": s.get("symbol_kinds"),
                "embedded_chunks": s.get("embedded_chunks"),
                "vectors_ready": s.get("vectors_ready"),
                "note_count": s.get("note_count") or 0,
                "git_ref": (s.get("git_ref") or "")[:12],
                "branch": s.get("branch"),
                "indexed": s.get("indexed") or "unknown",
                "has_index": True,
                "has_notes": bool(s.get("has_notes")),
            })
        else:
            rows.append({
                "repo_key": s.get("repo_key", ""),
                "repo_root": s.get("repo_root") or "",
                "place_kind": s.get("place_kind") or ("workspace_root" if s.get("repo_root") else "repo"),
                "note_count": s.get("note_count") or 0,
                "indexed": "no index",
                "has_index": False,
                "has_notes": bool(s.get("has_notes")),
            })

    if not rows:
        return ActionResult.success(
            data=[],
            summary=("Nothing stored yet. Open a repo in the Webbee terminal agent — "
                     "the index it builds and the notes it distills show up here."))

    lines = []
    for r in rows[:12]:
        name = repo_name(r.get("repo_root", ""), r.get("repo_key", "?"))
        if r["has_index"]:
            lines.append(f"• {name} — {r.get('file_count') or 0} files, "
                         f"{r.get('note_count') or 0} notes, indexed {r['indexed']}")
        else:
            kind_tag = f" ({r['place_kind']})" if r.get("place_kind") == "workspace_root" else ""
            label = name if r.get("repo_root") else r["repo_key"][:12]
            lines.append(f"• {label}{kind_tag} — {r['note_count']} notes, no code index")
    more = f"\n(+{len(rows) - 12} more)" if len(rows) > 12 else ""
    return ActionResult.success(
        data=rows,
        summary=f"{len(rows)} repo(s) in memory:\n" + "\n".join(lines) + more)


@chat.function(
    "get_index",
    action_type="read",
    data_model=RepoIndexRecord,
    description=("Show the code index for ONE repository: file and language breakdown, "
                 "how many functions/classes are indexed, key symbols with file:line, "
                 "semantic-search status, and the exact commit the index was built at."),
)
async def fn_get_index(ctx, params: RepoParams) -> ActionResult:
    """The full structural map Webbee holds for one repository (loaded on demand)."""
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    try:
        chosen, _ = await load_one_repo(ctx, params.repo)
    except Exception as e:
        return ActionResult.error(f"Failed to read the code index: {safe_err(e)}")
    if chosen is None:
        try:
            summaries, _ = await load_repo_summaries(ctx)
        except Exception as e:
            return ActionResult.error(f"Failed to read the code index: {safe_err(e)}")
        indexed = [s for s in summaries if s.get("has_index")]
        if not indexed:
            return ActionResult.success(
                data={},
                summary=("No code index yet. Open the repo in the Webbee terminal agent — "
                         "the index it builds becomes readable here."))
        return ActionResult.error(
            f"No indexed repo matches '{params.repo}'. Known: {known_repos(indexed)}")

    d = {k: v for k, v in chosen.items() if not k.startswith("_")}
    d["repo_key"] = chosen.get("_repo_key", "")
    d["indexed"] = age(chosen.get("updated_at"))

    langs = ", ".join(f"{k}={v}" for k, v in (d.get("languages") or {}).items()) or "n/a"
    syms = ", ".join(f"{k}={v}" for k, v in (d.get("symbol_kinds") or {}).items()) or "n/a"
    name = repo_name(d.get("repo_root", ""), d["repo_key"])
    return ActionResult.success(
        data=d,
        summary=(f"{name} @ {(d.get('git_ref') or '')[:12] or 'no commit'} "
                 f"({d.get('branch') or 'no branch'}), indexed {d['indexed']}\n"
                 f"• {d.get('file_count') or 0} files — {langs}\n"
                 f"• symbols: {syms}\n"
                 f"• semantic chunks: {d.get('embedded_chunks') or 0} "
                 f"(search {'ready' if d.get('vectors_ready') else 'not ready'})"))


@chat.function(
    "list_notes",
    action_type="read",
    data_model=NoteListResponse,
    description=("Show the durable notes Webbee has learned about a repository — the "
                 "cloud-side WEBBEE.md: conventions, gotchas, where things live. Each "
                 "note carries a position number for editing and when it was written."),
)
async def fn_list_notes(ctx, params: RepoParams) -> ActionResult:
    """Durable notes for one repo, newest first, with edit positions."""
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    try:
        chosen, err = await _resolve_notes(ctx, params.repo)
    except Exception as e:
        return ActionResult.error(f"Failed to read notes: {safe_err(e)}")
    if err:
        return (ActionResult.error(err) if params.repo
                else ActionResult.success(data=[], summary=err))

    key = chosen.get("_repo_key", "")
    rows = _notes_payload(key, chosen.get("entries") or [])
    if not rows:
        return ActionResult.success(
            data=[], summary=f"Repo {key[:12]} has no notes stored.")

    lines = []
    for r in rows[:20]:
        cite = f"  [{r['citations'][0]}]" if r["citations"] else ""
        lines.append(f"{r['position']}. {r['note']}{cite}  ({r['written']})")
    more = f"\n(+{len(rows) - 20} older)" if len(rows) > 20 else ""
    return ActionResult.success(
        data=rows,
        summary=(f"{len(rows)} note(s) for repo {key[:12]} "
                 f"(cap {MAX_ENTRIES}, no expiry):\n"
                 + "\n".join(lines) + more))
