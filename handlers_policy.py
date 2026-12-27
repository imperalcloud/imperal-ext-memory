"""Memory & Index · MemoryAccessPolicy preferences & per-agent policy handlers.

Lets a user control whether collaborators (shares) and individual agents can
access their memory, matching ``sharing-project-layer-spec-v2`` §2.1 & §2.4:

  none            no memory shared (default for agents and non-project shares)
  project_only    only notes & repos bound to the shared project
  selected_repos  explicit allow-list of repo_keys (1..100 valid keys)
  full_read       read-only access to all of the owner's repos/notes

Write access to another user's memory layer is NEVER granted.
"""
from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field

from app import ActionResult, _user_id, chat, safe_err
from memory_client import memory_api
from models_project import AgentMemoryPolicyRecord, MemoryPreferencesRecord

VALID_MODES = frozenset({"none", "project_only", "selected_repos", "full_read"})
_REPO_KEY_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}$")


def _validate_policy(mode: str, repo_keys: Optional[list[str]] = None) -> tuple[dict | None, str | None]:
    m = (mode or "").strip()
    if m not in VALID_MODES:
        return None, f"Invalid memory access mode '{m}'. Allowed: none, project_only, selected_repos, full_read."
    keys = [str(k).strip() for k in (repo_keys or []) if str(k).strip()]
    if m == "selected_repos":
        if not keys:
            return None, "mode='selected_repos' requires at least one repo_key."
        if len(keys) > 100:
            return None, "mode='selected_repos' allows at most 100 repo_keys."
        bad = [k for k in keys if not _REPO_KEY_RE.match(k)]
        if bad:
            return None, f"Invalid repo_key(s): {', '.join(bad[:5])}"
        return {"mode": m, "repo_keys": list(dict.fromkeys(keys))}, None
    if keys:
        return None, f"repo_keys is only allowed when mode='selected_repos' (got mode='{m}')."
    return {"mode": m, "repo_keys": []}, None


class EmptyPolicyParams(BaseModel):
    """No parameters needed."""


class SetMemoryPreferencesParams(BaseModel):
    default_share_mode: Optional[str] = Field(
        default=None,
        description="Default memory access mode for new shares: none | project_only | selected_repos | full_read.",
    )
    default_share_repo_keys: list[str] = Field(
        default_factory=list,
        description="Required when default_share_mode='selected_repos'; must be empty otherwise.",
    )
    default_agent_mode: Optional[str] = Field(
        default=None,
        description="Default memory access mode for new agents: none | project_only | selected_repos | full_read.",
    )
    default_agent_repo_keys: list[str] = Field(
        default_factory=list,
        description="Required when default_agent_mode='selected_repos'; must be empty otherwise.",
    )


class AgentPolicyReadParams(BaseModel):
    session_id: str = Field(description="Agent session ID to inspect.")


class SetAgentMemoryPolicyParams(BaseModel):
    session_id: str = Field(description="Agent session ID to configure.")
    mode: str = Field(
        description=(
            "Memory access mode for this agent: none (no memory access) | "
            "project_only | selected_repos | full_read."
        ),
    )
    repo_keys: list[str] = Field(
        default_factory=list,
        description="Repository keys allow-list (required when mode='selected_repos', empty otherwise).",
    )


@chat.function(
    "get_memory_preferences",
    action_type="read",
    data_model=MemoryPreferencesRecord,
    effects=[],
    description="Inspect your default MemoryAccessPolicy preferences for new shares and new agents.",
)
async def fn_get_memory_preferences(ctx, params: EmptyPolicyParams) -> ActionResult:
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    try:
        res = await memory_api(ctx).memory_preferences()
    except Exception as e:
        return ActionResult.error(f"Failed to read memory preferences: {safe_err(e)}")
    d_share = (res.get("default_share_policy") or {}).get("mode", "none")
    d_agent = (res.get("default_agent_policy") or {}).get("mode", "none")
    return ActionResult.success(
        data=res,
        summary=f"Default memory policy — shares: {d_share}, agents: {d_agent}.",
    )


@chat.function(
    "set_memory_preferences",
    action_type="write",
    data_model=MemoryPreferencesRecord,
    effects=["update:memory_preferences"],
    event="memory_preferences_updated",
    description=(
        "Update your default MemoryAccessPolicy for new shares (people) and/or "
        "new agents: choose whether they get none, project_only, selected_repos, or full_read."
    ),
)
async def fn_set_memory_preferences(ctx, params: SetMemoryPreferencesParams) -> ActionResult:
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    if params.default_share_mode is None and params.default_agent_mode is None:
        return ActionResult.error("Specify default_share_mode and/or default_agent_mode.")

    share_pol = None
    agent_pol = None
    if params.default_share_mode is not None:
        share_pol, err = _validate_policy(params.default_share_mode, params.default_share_repo_keys)
        if err:
            return ActionResult.error(err)
    if params.default_agent_mode is not None:
        agent_pol, err = _validate_policy(params.default_agent_mode, params.default_agent_repo_keys)
        if err:
            return ActionResult.error(err)

    try:
        res = await memory_api(ctx).update_memory_preferences(
            default_share_policy=share_pol,
            default_agent_policy=agent_pol,
        )
    except Exception as e:
        return ActionResult.error(f"Failed to update memory preferences: {safe_err(e)}")
    d_share = (res.get("default_share_policy") or {}).get("mode", "none")
    d_agent = (res.get("default_agent_policy") or {}).get("mode", "none")
    return ActionResult.success(
        data=res,
        summary=f"Updated default memory policy — shares: {d_share}, agents: {d_agent}.",
    )


@chat.function(
    "get_agent_memory_policy",
    action_type="read",
    data_model=AgentMemoryPolicyRecord,
    effects=[],
    description="Check which memory access policy is currently assigned to a specific agent session.",
)
async def fn_get_agent_memory_policy(ctx, params: AgentPolicyReadParams) -> ActionResult:
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    sid = (params.session_id or "").strip()
    if not sid:
        return ActionResult.error("session_id is required.")
    try:
        res = await memory_api(ctx).agent_memory_policy(sid)
        pol = res.get("policy") if isinstance(res.get("policy"), dict) else res
        data = {"session_id": sid, "policy": pol, "updated_at": res.get("updated_at")}
    except Exception as e:
        return ActionResult.error(f"Failed to read agent memory policy: {safe_err(e)}")
    mode = (data["policy"] or {}).get("mode", "none")
    return ActionResult.success(
        data=data,
        summary=f"Agent {sid} memory policy: {mode}.",
    )


@chat.function(
    "set_agent_memory_policy",
    action_type="write",
    data_model=AgentMemoryPolicyRecord,
    effects=["update:agent_memory_policy"],
    event="agent_memory_policy_updated",
    description=(
        "Choose whether a specific agent session may access your memory "
        "(none, project_only, selected_repos, or full_read)."
    ),
)
async def fn_set_agent_memory_policy(ctx, params: SetAgentMemoryPolicyParams) -> ActionResult:
    uid = _user_id(ctx)
    if not uid:
        return ActionResult.error("Could not identify the calling user.")
    sid = (params.session_id or "").strip()
    if not sid:
        return ActionResult.error("session_id is required.")
    pol, err = _validate_policy(params.mode, params.repo_keys)
    if err:
        return ActionResult.error(err)
    try:
        res = await memory_api(ctx).update_agent_memory_policy(sid, pol)
        saved = res.get("policy") if isinstance(res.get("policy"), dict) else pol
        data = {"session_id": sid, "policy": saved, "updated_at": res.get("updated_at")}
    except Exception as e:
        return ActionResult.error(f"Failed to update agent memory policy: {safe_err(e)}")
    return ActionResult.success(
        data=data,
        summary=f"Set agent {sid} memory policy to {saved.get('mode', params.mode)}.",
    )
