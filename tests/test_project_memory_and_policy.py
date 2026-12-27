"""Tests for project-layer memory & MemoryAccessPolicy tools (v1.4.0)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import handlers
from handlers_policy import (
    AgentPolicyReadParams,
    EmptyPolicyParams,
    SetAgentMemoryPolicyParams,
    SetMemoryPreferencesParams,
    fn_get_agent_memory_policy,
    fn_get_memory_preferences,
    fn_set_agent_memory_policy,
    fn_set_memory_preferences,
)
from handlers_project import (
    AddProjectNoteParams,
    BindProjectRepoParams,
    DeleteProjectNoteParams,
    ProjectReadParams,
    UnbindProjectRepoParams,
    fn_add_project_note,
    fn_bind_project_repo,
    fn_delete_project_note,
    fn_list_project_notes,
    fn_list_project_repos,
    fn_unbind_project_repo,
)


def _ctx(api, uid: str = "imp_u_OWNER01"):
    return SimpleNamespace(
        user=SimpleNamespace(imperal_id=uid),
        _gw_namespace=lambda name, cls: api,
    )


@pytest.mark.asyncio
async def test_list_project_repos_own_and_shared_owner_id():
    api = SimpleNamespace(
        project_repos=AsyncMock(return_value={
            "repos": [
                {"repo_key": "repo_abc", "label": "Gateway", "added_at": 1700000000},
            ]
        })
    )
    res = await fn_list_project_repos(
        _ctx(api), ProjectReadParams(project_id="proj_1", owner_id="imp_u_OTHER99")
    )
    assert res.status == "success"
    assert res.data["total"] == 1
    assert res.data["items"][0]["repo_key"] == "repo_abc"
    api.project_repos.assert_awaited_once_with("proj_1", owner_id="imp_u_OTHER99")


@pytest.mark.asyncio
async def test_bind_and_unbind_project_repo_never_accept_foreign_owner():
    # Schema invariant: write/delete params must NOT expose owner_id
    assert "owner_id" not in BindProjectRepoParams.model_fields
    assert "owner_id" not in UnbindProjectRepoParams.model_fields
    assert "owner_id" not in AddProjectNoteParams.model_fields
    assert "owner_id" not in DeleteProjectNoteParams.model_fields

    api = SimpleNamespace(
        bind_project_repo=AsyncMock(return_value={"repo": {"repo_key": "r1", "label": "API"}}),
        unbind_project_repo=AsyncMock(return_value={"removed": True}),
    )
    r_bind = await fn_bind_project_repo(
        _ctx(api), BindProjectRepoParams(project_id="proj_1", repo_key="r1", label="API")
    )
    r_unbind = await fn_unbind_project_repo(
        _ctx(api), UnbindProjectRepoParams(project_id="proj_1", repo_key="r1")
    )
    assert r_bind.status == "success"
    assert r_bind.data["repo_key"] == "r1"
    assert r_unbind.status == "success"
    assert r_unbind.data["status"] == "unbound"
    api.bind_project_repo.assert_awaited_once_with("proj_1", "r1", label="API")
    api.unbind_project_repo.assert_awaited_once_with("proj_1", "r1")


@pytest.mark.asyncio
async def test_project_notes_list_add_sanitizes_and_delete():
    api = SimpleNamespace(
        project_notes=AsyncMock(return_value={
            "notes": [{"note_id": "n1", "text": "Use FastAPI OpenAPI gate", "author_label": "Val"}]
        }),
        add_project_note=AsyncMock(return_value={"note": {"note_id": "n2", "text": "Clean fact"}}),
        delete_project_note=AsyncMock(return_value={"deleted": True}),
    )
    r_list = await fn_list_project_notes(
        _ctx(api), ProjectReadParams(project_id="proj_1", owner_id="imp_u_OWNER02")
    )
    r_add = await fn_add_project_note(
        _ctx(api),
        AddProjectNoteParams(
            project_id="proj_1",
            text="Clean fact",
            citations=["app/main.py"],
            tags=["contract"],
        ),
    )
    r_del = await fn_delete_project_note(
        _ctx(api), DeleteProjectNoteParams(project_id="proj_1", note_id="n2")
    )

    assert r_list.status == "success" and r_list.data["total"] == 1
    api.project_notes.assert_awaited_once_with("proj_1", owner_id="imp_u_OWNER02")
    assert r_add.status == "success" and r_add.data["note_id"] == "n2"
    api.add_project_note.assert_awaited_once_with(
        "proj_1", "Clean fact", citations=["app/main.py"], tags=["contract"]
    )
    assert r_del.status == "success" and r_del.data["status"] == "deleted"
    api.delete_project_note.assert_awaited_once_with("proj_1", "n2")


@pytest.mark.asyncio
async def test_memory_preferences_read_write_and_validation():
    api = SimpleNamespace(
        memory_preferences=AsyncMock(return_value={
            "default_share_policy": {"mode": "project_only", "repo_keys": []},
            "default_agent_policy": {"mode": "none", "repo_keys": []},
        }),
        update_memory_preferences=AsyncMock(return_value={
            "default_share_policy": {"mode": "selected_repos", "repo_keys": ["repo_1", "repo_2"]},
            "default_agent_policy": {"mode": "none", "repo_keys": []},
        }),
    )
    r_get = await fn_get_memory_preferences(_ctx(api), EmptyPolicyParams())
    assert r_get.status == "success"
    assert r_get.data["default_share_policy"]["mode"] == "project_only"
    assert r_get.data["default_agent_policy"]["mode"] == "none"

    # Validation: selected_repos requires repo_keys
    r_bad1 = await fn_set_memory_preferences(
        _ctx(api), SetMemoryPreferencesParams(default_share_mode="selected_repos")
    )
    assert r_bad1.status == "error"

    # Validation: repo_keys forbidden on non-selected_repos mode
    r_bad2 = await fn_set_memory_preferences(
        _ctx(api),
        SetMemoryPreferencesParams(default_agent_mode="none", default_agent_repo_keys=["r1"]),
    )
    assert r_bad2.status == "error"

    # Valid update
    r_ok = await fn_set_memory_preferences(
        _ctx(api),
        SetMemoryPreferencesParams(
            default_share_mode="selected_repos",
            default_share_repo_keys=["repo_1", "repo_2", "repo_1"],
            default_agent_mode="none",
        ),
    )
    assert r_ok.status == "success"
    api.update_memory_preferences.assert_awaited_once_with(
        default_share_policy={"mode": "selected_repos", "repo_keys": ["repo_1", "repo_2"]},
        default_agent_policy={"mode": "none", "repo_keys": []},
    )


@pytest.mark.asyncio
async def test_agent_memory_policy_read_write_and_validation():
    api = SimpleNamespace(
        agent_memory_policy=AsyncMock(return_value={"policy": {"mode": "none", "repo_keys": []}}),
        update_agent_memory_policy=AsyncMock(
            return_value={"policy": {"mode": "selected_repos", "repo_keys": ["repo_x"]}}
        ),
    )
    r_get = await fn_get_agent_memory_policy(
        _ctx(api), AgentPolicyReadParams(session_id="sess_1")
    )
    assert r_get.status == "success"
    assert r_get.data["policy"]["mode"] == "none"

    r_bad = await fn_set_agent_memory_policy(
        _ctx(api),
        SetAgentMemoryPolicyParams(session_id="sess_1", mode="invalid_mode"),
    )
    assert r_bad.status == "error"

    r_set = await fn_set_agent_memory_policy(
        _ctx(api),
        SetAgentMemoryPolicyParams(
            session_id="sess_1", mode="selected_repos", repo_keys=["repo_x"]
        ),
    )
    assert r_set.status == "success"
    assert r_set.data["policy"]["mode"] == "selected_repos"
    api.update_agent_memory_policy.assert_awaited_once_with(
        "sess_1", {"mode": "selected_repos", "repo_keys": ["repo_x"]}
    )


def test_handlers_exports_all_v140_tools():
    for name in (
        "fn_list_project_repos",
        "fn_bind_project_repo",
        "fn_unbind_project_repo",
        "fn_list_project_notes",
        "fn_add_project_note",
        "fn_delete_project_note",
        "fn_get_memory_preferences",
        "fn_set_memory_preferences",
        "fn_get_agent_memory_policy",
        "fn_set_agent_memory_policy",
    ):
        assert hasattr(handlers, name), f"Missing export {name}"
