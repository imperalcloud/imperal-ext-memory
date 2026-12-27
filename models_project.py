"""Memory & Index · Project-layer & MemoryAccessPolicy SDL records (v1.4.0).

Kept separate from ``models.py`` (242 lines) so every module stays comfortably
below the Dev Portal deploy validator's 300-line ceiling. Field names mirror
the Auth Gateway & Tenant Vault contracts 1-to-1 (sharing-project-layer-spec-v2).
"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import model_validator

from imperal_sdk import sdl


class ProjectRepoRecord(sdl.Entity):
    """One repository bound to a chat project."""

    project_id: Optional[str] = None
    repo_key: Optional[str] = None
    label: Optional[str] = None
    added_by: Optional[str] = None
    added_at: Optional[Any] = None

    @model_validator(mode="before")
    @classmethod
    def _c(cls, d):
        if isinstance(d, dict):
            rk = str(d.get("repo_key") or "")
            pid = str(d.get("project_id") or "")
            d["id"] = d.get("id") or (f"{pid}:{rk}" if pid and rk else (rk or "project-repo"))
            d.setdefault("title", str(d.get("label") or rk or "repo"))
            d.setdefault("kind", "project_repo")
        return d


class ProjectRepoListResponse(sdl.EntityList[ProjectRepoRecord]):
    pass


class ProjectNoteRecord(sdl.Entity):
    """One shared durable note stored in a project's shared memory layer."""

    note_id: Optional[str] = None
    project_id: Optional[str] = None
    text: Optional[str] = None
    citations: Optional[list] = None
    tags: Optional[list] = None
    author_id: Optional[str] = None
    author_label: Optional[str] = None
    created_at: Optional[Any] = None
    updated_at: Optional[Any] = None

    @model_validator(mode="before")
    @classmethod
    def _c(cls, d):
        if isinstance(d, dict):
            nid = str(d.get("note_id") or d.get("id") or "")
            txt = str(d.get("text") or "").strip()
            d["id"] = nid or "project-note"
            d.setdefault("title", (txt[:80] + "…") if len(txt) > 80 else (txt or "project note"))
            d.setdefault("kind", "project_note")
        return d


class ProjectNoteListResponse(sdl.EntityList[ProjectNoteRecord]):
    pass


class MemoryPreferencesRecord(sdl.Entity):
    """The user's default Zero-Trust MemoryAccessPolicy preferences."""

    default_share_policy: Optional[dict] = None
    default_agent_policy: Optional[dict] = None
    updated_at: Optional[Any] = None

    @model_validator(mode="before")
    @classmethod
    def _c(cls, d):
        if isinstance(d, dict):
            d["id"] = d.get("id") or "memory-preferences"
            sp = (d.get("default_share_policy") or {}).get("mode", "none")
            ap = (d.get("default_agent_policy") or {}).get("mode", "none")
            d.setdefault("title", f"Memory defaults (share: {sp}, agent: {ap})")
            d.setdefault("kind", "memory_preferences")
        return d


class AgentMemoryPolicyRecord(sdl.Entity):
    """Per-agent Zero-Trust MemoryAccessPolicy."""

    session_id: Optional[str] = None
    policy: Optional[dict] = None
    updated_at: Optional[Any] = None

    @model_validator(mode="before")
    @classmethod
    def _c(cls, d):
        if isinstance(d, dict):
            sid = str(d.get("session_id") or "")
            mode = (d.get("policy") or {}).get("mode", "none")
            d["id"] = d.get("id") or (sid or "agent-memory-policy")
            d.setdefault("title", f"Agent {sid} memory policy: {mode}" if sid else f"Agent policy: {mode}")
            d.setdefault("kind", "agent_memory_policy")
        return d
