"""Memory & Index · Project-scoped memory handlers (repos + notes).

Implements the project memory layer of ``sharing-project-layer-spec-v2``:
- Reads (``list_project_repos``, ``list_project_notes``) accept an optional
  ``owner_id`` so a collaborator in a shared project can read shared project
  memory subject to the Gateway's Zero-Trust ``MemoryAccessPolicy``.
- Writes & deletes (``bind_project_repo``, ``unbind_project_repo``,
  ``add_project_note``, ``delete_project_note``) NEVER accept a foreign
  ``owner_id`` — writing or mutating notes/bindings in another user's layer is
  prohibited by design.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from app import ActionResult, NOTE_CHARS, _user_id, chat, safe_err, sanitize_note
from memory_client import memory_api
from models_project import (
    ProjectNoteListResponse,
    ProjectNoteRecord,
    ProjectRepoListResponse,
    ProjectRepoRecord,
)


class ProjectReadParams(BaseModel):
    project_id: str = Field(description="Project ID (e.g. 'proj_123').")
    owner_id: str = Field(
        default="",
        description=(
            "Optional project owner imperal_id when reading a project shared "
            "with you. Leave empty for your own project."
        ),
    )


class BindProjectRepoParams(BaseModel):
    project_id: str = Field(description="Your project ID.")
    repo_key: str = Field(description="Repository key to bind to this project.")
    label: str = Field(default="", description="Optional short display label.")


class UnbindProjectRepoParams(BaseModel):
    project_id: str = Field(description="Your project ID.")
    repo_key: str = Field(description="Repository key to unbind from this project.")


class AddProjectNoteParams(BaseModel):
    project_id: str = Field(description="Your project ID (writes to foreign projects are forbidden).")
    text: str = Field(description=f"Durable project-level fact to remember (max {NOTE_CHARS} chars).")
    citations: list[str] = Field(
        default_factory=list,
        description="Optional file paths or references this note cites.",
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Optional short tags for this project note.",
    )


class DeleteProjectNoteParams(BaseModel):
    project_id: str = Field(description="Your project ID.")
    note_id: str = Field(description="Project note ID to permanently delete.")


@chat.function(
    "list_project_repos",
    action_type="read",
    data_model=ProjectRepoListResponse,
    effects=[],
    description=(
        "List repositories bound to a project (your own, or a shared project by "
        "passing owner_id when its MemoryAccessPolicy grants access)."
    ),
)
async def fn_list_project_repos(ctx, params: ProjectReadParams) -> ActionResult:
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    pid = (params.project_id or "").strip()
    if not pid:
        return ActionResult.error("project_id is required.")
    try:
        res = await memory_api(ctx).project_repos(pid, owner_id=(params.owner_id or "").strip())
        items = [
            {**r, "project_id": r.get("project_id") or pid}
            for r in (res.get("repos") or [])
            if isinstance(r, dict)
        ]
    except Exception as e:
        return ActionResult.error(f"Failed to list project repos: {safe_err(e)}")
    return ActionResult.success(
        data={"items": items, "total": len(items)},
        summary=f"Project {pid} has {len(items)} bound repository(ies).",
    )


@chat.function(
    "bind_project_repo",
    action_type="write",
    data_model=ProjectRepoRecord,
    effects=["create:project_repo"],
    event="project_repo_bound",
    description="Bind a repository to one of your own projects so project participants share its context.",
)
async def fn_bind_project_repo(ctx, params: BindProjectRepoParams) -> ActionResult:
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    pid = (params.project_id or "").strip()
    rkey = (params.repo_key or "").strip()
    if not pid or not rkey:
        return ActionResult.error("project_id and repo_key are required.")
    try:
        res = await memory_api(ctx).bind_project_repo(pid, rkey, label=(params.label or "").strip())
        rec = res.get("repo") if isinstance(res.get("repo"), dict) else res
        rec = {**(rec if isinstance(rec, dict) else {}), "project_id": pid, "repo_key": rkey}
    except Exception as e:
        return ActionResult.error(f"Failed to bind repository to project: {safe_err(e)}")
    return ActionResult.success(
        data=rec,
        summary=f"Bound repository {rkey} to project {pid}.",
    )


@chat.function(
    "unbind_project_repo",
    action_type="destructive",
    data_model=ProjectRepoRecord,
    effects=["delete:project_repo"],
    event="project_repo_unbound",
    description="Remove a repository binding from one of your own projects (does not erase the repo itself).",
)
async def fn_unbind_project_repo(ctx, params: UnbindProjectRepoParams) -> ActionResult:
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    pid = (params.project_id or "").strip()
    rkey = (params.repo_key or "").strip()
    if not pid or not rkey:
        return ActionResult.error("project_id and repo_key are required.")
    try:
        await memory_api(ctx).unbind_project_repo(pid, rkey)
    except Exception as e:
        return ActionResult.error(f"Failed to unbind repository from project: {safe_err(e)}")
    return ActionResult.success(
        data={"project_id": pid, "repo_key": rkey, "status": "unbound"},
        summary=f"Unbound repository {rkey} from project {pid}.",
    )


@chat.function(
    "list_project_notes",
    action_type="read",
    data_model=ProjectNoteListResponse,
    effects=[],
    description=(
        "List durable notes shared across a project (your own, or a shared "
        "project via owner_id when its MemoryAccessPolicy permits reads)."
    ),
)
async def fn_list_project_notes(ctx, params: ProjectReadParams) -> ActionResult:
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    pid = (params.project_id or "").strip()
    if not pid:
        return ActionResult.error("project_id is required.")
    try:
        res = await memory_api(ctx).project_notes(pid, owner_id=(params.owner_id or "").strip())
        items = [
            {**n, "project_id": n.get("project_id") or pid}
            for n in (res.get("notes") or [])
            if isinstance(n, dict)
        ]
    except Exception as e:
        return ActionResult.error(f"Failed to list project notes: {safe_err(e)}")
    return ActionResult.success(
        data={"items": items, "total": len(items)},
        summary=f"Project {pid} has {len(items)} durable note(s).",
    )


@chat.function(
    "add_project_note",
    action_type="write",
    data_model=ProjectNoteRecord,
    effects=["create:project_note"],
    event="project_note_added",
    description=(
        "Add a durable note to one of YOUR OWN projects (shared with project "
        "collaborators according to MemoryAccessPolicy; never writes into foreign layers)."
    ),
)
async def fn_add_project_note(ctx, params: AddProjectNoteParams) -> ActionResult:
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    pid = (params.project_id or "").strip()
    if not pid:
        return ActionResult.error("project_id is required.")
    text = sanitize_note(params.text)
    if not text:
        return ActionResult.error("The project note is empty after sanitising — nothing stored.")
    citations = [sanitize_note(c) for c in (params.citations or []) if c][:5]
    tags = [str(t).strip()[:40] for t in (params.tags or []) if str(t).strip()][:10]
    try:
        res = await memory_api(ctx).add_project_note(pid, text, citations=citations, tags=tags)
        rec = res.get("note") if isinstance(res.get("note"), dict) else res
        rec = {**(rec if isinstance(rec, dict) else {}), "project_id": pid, "text": text}
    except Exception as e:
        return ActionResult.error(f"Failed to add project note: {safe_err(e)}")
    return ActionResult.success(
        data=rec,
        summary=f"Added project note to {pid}: “{text}”",
    )


@chat.function(
    "delete_project_note",
    action_type="destructive",
    data_model=ProjectNoteRecord,
    effects=["delete:project_note"],
    event="project_note_deleted",
    description="Permanently delete a durable note from one of your own projects.",
)
async def fn_delete_project_note(ctx, params: DeleteProjectNoteParams) -> ActionResult:
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    pid = (params.project_id or "").strip()
    nid = (params.note_id or "").strip()
    if not pid or not nid:
        return ActionResult.error("project_id and note_id are required.")
    try:
        await memory_api(ctx).delete_project_note(pid, nid)
    except Exception as e:
        return ActionResult.error(f"Failed to delete project note: {safe_err(e)}")
    return ActionResult.success(
        data={"project_id": pid, "note_id": nid, "status": "deleted"},
        summary=f"Deleted project note {nid} from project {pid}.",
    )
