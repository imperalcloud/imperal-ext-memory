"""``/v1/memory`` — the acting user's durable memory, through the gateway.

What Webbee remembers lives in the Tenant Vault, in many sections: per-repo
notes and code index, project-scoped shared repos and notes, rules (facts and
directives), working memory, plans, conclusions, saved command outputs,
conversations, session snapshots, the context graph and extension data.
``everything()`` lists all of it and ``forget()`` is the vault's one door for
deleting any of it.

This app reaches it only through the gateway's Zero-Trust ``/v1/memory``,
``/v1/chat/projects``, and ``/v1/agent/sessions`` namespaces: the gateway
resolves the acting user from ``X-Acting-User`` and enforces
``MemoryAccessPolicy`` server-side. Cross-user access is strictly read-only
(via ``owner_id``); personal writes and deletes ALWAYS target only the acting
user's own layer.
"""
from __future__ import annotations

from imperal_sdk._gateway import GatewayClient, require

_BASE = "/v1/memory"
_PROJECTS_BASE = "/v1/chat/projects"
_AGENT_SESSIONS_BASE = "/v1/agent/sessions"
# A forget walks every row of a place; the largest repo measured (205k rows, 2026-10-23) takes
# ~14 s -- at the SDK's 15 s default. The gateway waits up to 120 s for it, so this side does too.
_FORGET_TIMEOUT_S = 120.0
# Whole-memory reads walk every place of the tenant; the gateway waits up to 30 s for the vault
# (CODE_WAIT_S), so this side waits slightly longer instead of cutting off at the SDK's 15 s default.
_ALL_TIMEOUT_S = 35.0


def _owner_params(owner_id: str | None = None, **extra) -> dict:
    """Build query params for calls that may target a shared owner's layer."""
    params = {k: v for k, v in extra.items() if v is not None and v != ""}
    if owner_id and str(owner_id).strip():
        params["owner_id"] = str(owner_id).strip()
    return params


class MemoryClient(GatewayClient):
    """Read and write the acting user's repo memory, facts, project memory, and policies."""

    async def repos(self, owner_id: str | None = None) -> dict:
        """``{"repos": [{"repo_key", "index", "notes"}]}`` — every repo, its
        full code-index map (or None) and its note count."""
        params = _owner_params(owner_id)
        if params:
            return await self._call("GET", f"{_BASE}/repos", params=params, resource="memory")
        return await self._call("GET", f"{_BASE}/repos", resource="memory")

    async def repo(self, repo_key: str, owner_id: str | None = None) -> dict:
        """``{"repo_key": ..., "entries": [...], "version": n}`` for one repo."""
        return await self._call(
            "GET", f"{_BASE}/repo",
            params=_owner_params(owner_id, repo_key=require(repo_key, "repo_key")),
            resource="memory",
        )

    async def save_repo(self, repo_key: str, entries: list,
                        if_version: int | None = None) -> dict:
        """Replace the notes of one repo (owner-only). A stale ``if_version`` is refused
        with 409 instead of overwriting a newer write."""
        return await self._call(
            "PUT", f"{_BASE}/repo",
            json={"repo_key": require(repo_key, "repo_key"),
                  "entries": entries, "if_version": if_version},
            resource="memory",
        )

    async def delete_repo(self, repo_key: str) -> dict:
        """Forget everything of one repo in every section (owner-only):
        ``{"repo_key", "deleted", "ok", "forgotten", "left", ...}``."""
        return await self._call(
            "DELETE", f"{_BASE}/repo",
            params={"repo_key": require(repo_key, "repo_key")},
            resource="memory", timeout=_FORGET_TIMEOUT_S,
        )

    async def index(self, repo_key: str, owner_id: str | None = None) -> dict:
        """``{"repo_key": ..., "map": {...} | None}`` — one repo's code index."""
        return await self._call(
            "GET", f"{_BASE}/index",
            params=_owner_params(owner_id, repo_key=require(repo_key, "repo_key")),
            resource="memory",
        )

    # ── the code graph in the vault (gateway /v1/memory/code/*) ─────────────

    async def code_repos(self, owner_id: str | None = None) -> dict:
        """``{"repos": [...], "machines": [...]}`` -- the code catalog."""
        params = _owner_params(owner_id)
        if params:
            return await self._call("GET", f"{_BASE}/code/repos", params=params, resource="memory")
        return await self._call("GET", f"{_BASE}/code/repos", resource="memory")

    async def code_search(self, repo_key: str, q: str, k: int = 20, kind: str | None = None,
                          path_glob: str | None = None, owner_id: str | None = None) -> dict:
        """Definitions and files of one repo matching ``q`` (BM25)."""
        params = _owner_params(owner_id, repo_key=require(repo_key, "repo_key"), q=q, k=k)
        if kind:
            params["kind"] = kind
        if path_glob:
            params["path_glob"] = path_glob
        return await self._call("GET", f"{_BASE}/code/search", params=params, resource="memory")

    async def code_impact(self, repo_key: str, symbols: list | None = None, paths: list | None = None,
                          depth: int = 2, owner_id: str | None = None) -> dict:
        """What depends on the given symbols / paths of one repo."""
        params = _owner_params(owner_id)
        body = {"repo_key": require(repo_key, "repo_key"), "symbols": list(symbols or []),
                "paths": list(paths or []), "depth": depth}
        if params:
            return await self._call("POST", f"{_BASE}/code/impact", params=params,
                                    json=body, resource="memory")
        return await self._call("POST", f"{_BASE}/code/impact", json=body, resource="memory")

    async def code_graph(self, repo_key: str, limit: int = 2000, owner_id: str | None = None) -> dict:
        """One repo's files, definitions and links (bounded)."""
        return await self._call(
            "GET", f"{_BASE}/code/graph",
            params=_owner_params(owner_id, repo_key=require(repo_key, "repo_key"), limit=limit),
            resource="memory",
        )

    async def code_contracts(self, owner_id: str | None = None) -> dict:
        """The contract graph across the user's repos: endpoints, schemas, route links."""
        params = _owner_params(owner_id)
        if params:
            return await self._call("GET", f"{_BASE}/code/contracts", params=params, resource="memory")
        return await self._call("GET", f"{_BASE}/code/contracts", resource="memory")

    # ── user facts & directives (owner-only) ────────────────────────────────

    async def facts(self) -> dict:
        """``{"facts": [...]}`` — every fact and directive of the acting user."""
        return await self._call("GET", f"{_BASE}/facts", resource="memory")

    async def save_facts(self, facts: list) -> dict:
        """Upsert facts by ``fact_id`` (owner-only)."""
        return await self._call("POST", f"{_BASE}/facts", json={"facts": facts},
                                resource="memory")

    async def delete_fact(self, fact_id: str) -> dict:
        """Delete one rule row for real (owner-only; 404 when there is no such fact)."""
        return await self._call("DELETE", f"{_BASE}/facts/{require(fact_id, 'fact_id')}",
                                resource="memory")

    # ── project-scoped shared memory & repos (sharing-project-layer-spec-v2) ──

    async def project_repos(self, project_id: str, owner_id: str | None = None) -> dict:
        """List repositories bound to a project (owner or authorized project member)."""
        pid = require(project_id, "project_id")
        params = _owner_params(owner_id)
        if params:
            return await self._call("GET", f"{_PROJECTS_BASE}/{pid}/repos",
                                    params=params, resource="memory")
        return await self._call("GET", f"{_PROJECTS_BASE}/{pid}/repos", resource="memory")

    async def bind_project_repo(self, project_id: str, repo_key: str,
                                label: str = "", owner_id: str | None = None) -> dict:
        """Bind a repository to a project (requires manage permission on project)."""
        pid = require(project_id, "project_id")
        body: dict = {"repo_key": require(repo_key, "repo_key")}
        if label:
            body["label"] = label
        params = _owner_params(owner_id)
        if params:
            return await self._call("POST", f"{_PROJECTS_BASE}/{pid}/repos",
                                    params=params, json=body, resource="memory")
        return await self._call("POST", f"{_PROJECTS_BASE}/{pid}/repos",
                                json=body, resource="memory")

    async def unbind_project_repo(self, project_id: str, repo_key: str,
                                  owner_id: str | None = None) -> dict:
        """Unbind a repository from a project (requires manage permission)."""
        pid = require(project_id, "project_id")
        rk = require(repo_key, "repo_key")
        params = _owner_params(owner_id)
        if params:
            return await self._call("DELETE", f"{_PROJECTS_BASE}/{pid}/repos/{rk}",
                                    params=params, resource="memory")
        return await self._call("DELETE", f"{_PROJECTS_BASE}/{pid}/repos/{rk}",
                                resource="memory")

    async def project_notes(self, project_id: str, owner_id: str | None = None) -> dict:
        """List shared durable notes of a project (owner or authorized member)."""
        pid = require(project_id, "project_id")
        params = _owner_params(owner_id)
        if params:
            return await self._call("GET", f"{_PROJECTS_BASE}/{pid}/notes",
                                    params=params, resource="memory")
        return await self._call("GET", f"{_PROJECTS_BASE}/{pid}/notes", resource="memory")

    async def add_project_note(self, project_id: str, text: str,
                               citations: list[str] | None = None,
                               tags: list[str] | None = None,
                               owner_id: str | None = None) -> dict:
        """Add a shared durable note to a project (never writes to another user's personal layer)."""
        pid = require(project_id, "project_id")
        body: dict = {"text": require(text, "text")}
        if citations:
            body["citations"] = list(citations)
        if tags:
            body["tags"] = list(tags)
        params = _owner_params(owner_id)
        if params:
            return await self._call("POST", f"{_PROJECTS_BASE}/{pid}/notes",
                                    params=params, json=body, resource="memory")
        return await self._call("POST", f"{_PROJECTS_BASE}/{pid}/notes",
                                json=body, resource="memory")

    async def update_project_note(self, project_id: str, note_id: str, text: str,
                                  citations: list[str] | None = None,
                                  tags: list[str] | None = None,
                                  owner_id: str | None = None) -> dict:
        """Update a shared durable note in a project."""
        pid = require(project_id, "project_id")
        nid = require(note_id, "note_id")
        body: dict = {"text": require(text, "text")}
        if citations is not None:
            body["citations"] = list(citations)
        if tags is not None:
            body["tags"] = list(tags)
        params = _owner_params(owner_id)
        if params:
            return await self._call("PATCH", f"{_PROJECTS_BASE}/{pid}/notes/{nid}",
                                    params=params, json=body, resource="memory")
        return await self._call("PATCH", f"{_PROJECTS_BASE}/{pid}/notes/{nid}",
                                json=body, resource="memory")

    async def delete_project_note(self, project_id: str, note_id: str,
                                  owner_id: str | None = None) -> dict:
        """Delete a shared durable note from a project (author or project manager/owner)."""
        pid = require(project_id, "project_id")
        nid = require(note_id, "note_id")
        params = _owner_params(owner_id)
        if params:
            return await self._call("DELETE", f"{_PROJECTS_BASE}/{pid}/notes/{nid}",
                                    params=params, resource="memory")
        return await self._call("DELETE", f"{_PROJECTS_BASE}/{pid}/notes/{nid}",
                                resource="memory")

    # ── Zero-Trust MemoryAccessPolicy preferences & agent policies ──────────

    async def memory_preferences(self) -> dict:
        """Read the acting user's default MemoryAccessPolicy preferences (for shares & agents)."""
        return await self._call("GET", f"{_BASE}/preferences", resource="memory")

    async def update_memory_preferences(
        self,
        default_share_policy: dict | None = None,
        default_agent_policy: dict | None = None,
    ) -> dict:
        """Update the acting user's default MemoryAccessPolicy preferences (owner-only)."""
        body: dict = {}
        if default_share_policy is not None:
            body["default_share_policy"] = default_share_policy
        if default_agent_policy is not None:
            body["default_agent_policy"] = default_agent_policy
        return await self._call("PUT", f"{_BASE}/preferences", json=body, resource="memory")

    async def authorize_memory(
        self,
        *,
        owner_id: str,
        target_kind: str,
        op: str = "read",
        project_id: str | None = None,
        repo_key: str | None = None,
        agent_session_id: str | None = None,
    ) -> dict:
        """Ask the gateway whether the acting user is authorized for a memory target."""
        body: dict = {
            "owner_id": require(owner_id, "owner_id"),
            "target_kind": require(target_kind, "target_kind"),
            "op": op or "read",
        }
        if project_id:
            body["project_id"] = project_id
        if repo_key:
            body["repo_key"] = repo_key
        if agent_session_id:
            body["agent_session_id"] = agent_session_id
        return await self._call("POST", f"{_BASE}/authorize", json=body, resource="memory")

    async def agent_memory_policy(self, session_id: str) -> dict:
        """Read the MemoryAccessPolicy for one agent session owned by the acting user."""
        sid = require(session_id, "session_id")
        return await self._call("GET", f"{_AGENT_SESSIONS_BASE}/{sid}/memory-policy",
                                resource="memory")

    async def update_agent_memory_policy(self, session_id: str, policy: dict) -> dict:
        """Set the MemoryAccessPolicy for one agent session owned by the acting user."""
        sid = require(session_id, "session_id")
        return await self._call("PATCH", f"{_AGENT_SESSIONS_BASE}/{sid}/memory-policy",
                                json={"policy": policy}, resource="memory")

    # ── the whole memory (gateway /v1/memory/all and /v1/memory/forget) ─────

    async def everything(self) -> dict:
        """``{"places": [...], "total": n}`` -- every place of the user's memory
        (``account`` and one ``repo:<key>`` per repo, orphans included) with
        non-zero counts per section, its conversations and extension data."""
        return await self._call("GET", f"{_BASE}/all", resource="memory",
                                timeout=_ALL_TIMEOUT_S)

    async def forget(self, what: str, key: str = "", project_id: str = "",
                     *, force: bool = False) -> dict:
        """Delete through the vault's one forget door and verify server-side.

        ``what``: place | conversation | law | evidence | reality | skeleton |
        graph | all. 200 ``{"ok", "forgotten", "left": {}, ...}``; a 409
        (APIError) when running sessions block the forget or anything was left behind."""
        payload: dict = {"what": require(what, "what"), "key": key or "",
                         "project_id": project_id or ""}
        if force:
            payload["force"] = True
        return await self._call(
            "POST", f"{_BASE}/forget",
            json=payload,
            resource="memory", timeout=_FORGET_TIMEOUT_S,
        )


def memory_api(ctx) -> MemoryClient:
    """The gateway-backed memory client of this call's acting user."""
    return ctx._gw_namespace("memory", MemoryClient)
