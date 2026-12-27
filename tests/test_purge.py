"""Tests for erasing ONE repository's memory (delete_repo).

Split out of ``test_handlers.py``: the deploy validator warns above 300 lines,
and this is a genuinely separate concern — every other test edits notes INSIDE
a repo's memory, while these remove the repo's memory entirely.

What is actually being defended here: the promise that nothing is left behind.
A delete that merely asks the vault and reports its own intent would pass a
naive test while leaving the repo file in place. So these tests assert on the
VAULT after the call — including the case where the file survives, which must
surface as an error naming it rather than a cheerful success.
"""
import pytest

import handlers as h


# ── 5. ERASE A REPO — the guarantee must be verified, not assumed ──────

@pytest.mark.asyncio
async def test_delete_repo_removes_index_and_notes(gateway, make_ctx,
                                                   seed_index, seed_memory):
    """Index AND notes must both go — they share the repo's one vault file."""
    seed_index("imp_u_TEST", "abc123")
    seed_memory("imp_u_TEST", "abc123", ["a fact", "another"])
    ctx = make_ctx("imp_u_TEST")

    res = await h.fn_delete_repo(ctx, h.DeleteRepoParams(repo="abc123"))
    assert res.status == "success", res.error

    assert gateway.files["imp_u_TEST"] == {}
    assert res.data["had_index"] is True
    assert res.data["notes_removed"] == 2
    assert res.data["deleted"] is True
    assert res.data["still_listed"] is False
    assert res.data["verified"] is True


@pytest.mark.asyncio
async def test_delete_repo_sends_direct_command_without_heavy_scans(gateway, make_ctx,
                                                                    seed_index, seed_memory):
    """Deleting a known repo sends ONE direct delete_repo command — zero code_graph, note-body, or everything() scans."""
    seed_index("imp_u_TEST", "abc123")
    seed_memory("imp_u_TEST", "abc123", ["a fact"])

    await h.fn_delete_repo(make_ctx("imp_u_TEST"), h.DeleteRepoParams(repo="abc123"))

    methods = [m for _, m, _ in gateway.calls]
    assert "delete_repo" in methods
    assert "everything" not in methods
    assert "repo" not in methods
    assert "index" not in methods
    assert "code_graph" not in methods


@pytest.mark.asyncio
async def test_delete_repo_erases_orphaned_notes_without_an_index(
        gateway, make_ctx, seed_memory):
    """Note-sets from the OLD repo_key formula have no index — still erasable.

    This is the real reason the tool exists: those orphans are invisible to
    the terminal agent and, kept with no expiry, would otherwise stay forever.
    """
    seed_memory("imp_u_TEST", "orphan99", ["stale fact"])
    ctx = make_ctx("imp_u_TEST")

    res = await h.fn_delete_repo(ctx, h.DeleteRepoParams(repo="orphan99"))
    assert res.status == "success", res.error
    assert res.data["had_index"] is False
    assert res.data["had_notes"] is True
    assert res.data["deleted"] is True
    assert res.data["verified"] is True
    assert gateway.files["imp_u_TEST"] == {}


@pytest.mark.asyncio
async def test_delete_repo_touches_only_the_named_repo(gateway, make_ctx,
                                                       seed_index, seed_memory):
    """A delete must never widen: the other repos stay intact."""
    seed_index("imp_u_TEST", "target01")
    seed_memory("imp_u_TEST", "target01", ["doomed"])
    seed_index("imp_u_TEST", "keepme02")
    seed_memory("imp_u_TEST", "keepme02", ["survivor"])
    before = dict(gateway.files["imp_u_TEST"]["keepme02"])
    ctx = make_ctx("imp_u_TEST")

    res = await h.fn_delete_repo(ctx, h.DeleteRepoParams(repo="target01"))
    assert res.status == "success", res.error

    assert list(gateway.files["imp_u_TEST"]) == ["keepme02"]
    assert gateway.files["imp_u_TEST"]["keepme02"] == before


@pytest.mark.asyncio
async def test_delete_repo_never_crosses_users(gateway, make_ctx,
                                               seed_index, seed_memory):
    """Same repo_key under ANOTHER user must survive untouched."""
    seed_index("imp_u_TEST", "shared01")
    seed_memory("imp_u_TEST", "shared01", ["mine"])
    seed_index("imp_u_OTHER", "shared01")
    seed_memory("imp_u_OTHER", "shared01", ["theirs"])

    res = await h.fn_delete_repo(make_ctx("imp_u_TEST"),
                                 h.DeleteRepoParams(repo="shared01"))
    assert res.status == "success", res.error

    assert "shared01" in gateway.files["imp_u_OTHER"]
    assert "shared01" not in gateway.files["imp_u_TEST"]


@pytest.mark.asyncio
async def test_delete_repo_rejects_unknown_repo_and_names_the_known(
        gateway, make_ctx, seed_index):
    """Never delete on a guess: an unmatched selector is an error, not a pick."""
    seed_index("imp_u_TEST", "abc123", repo_root="/Users/dev/realrepo")
    ctx = make_ctx("imp_u_TEST")

    res = await h.fn_delete_repo(ctx, h.DeleteRepoParams(repo="does-not-exist"))
    assert res.status == "error"
    assert "realrepo" in res.error or "abc123" in res.error
    # nothing removed
    assert "abc123" in gateway.files["imp_u_TEST"]
    assert all(m != "delete_repo" for _, m, _ in gateway.calls)


@pytest.mark.asyncio
async def test_delete_repo_reports_a_survivor_instead_of_claiming_success(
        gateway, make_ctx, seed_index, seed_memory, monkeypatch):
    """If the vault reports leftover records (left / ok=False or 409), the answer must report an error."""
    seed_index("imp_u_TEST", "abc123")
    seed_memory("imp_u_TEST", "abc123", ["a fact"])

    from tests.conftest import FakeMemoryClient

    async def _reports_survivor(self, repo_key):
        return {"repo_key": repo_key, "deleted": True, "ok": False, "left": {"repos.notes": 1}}

    monkeypatch.setattr(FakeMemoryClient, "delete_repo", _reports_survivor)

    res = await h.fn_delete_repo(make_ctx("imp_u_TEST"),
                                 h.DeleteRepoParams(repo="abc123"))
    assert res.status == "error"
    assert "NOT confirmed" in res.error
    assert "abc123" in res.error
    assert "abc123" in gateway.files["imp_u_TEST"]


@pytest.mark.asyncio
async def test_delete_repo_outage_is_not_read_as_gone(
        gateway, make_ctx, seed_index, monkeypatch):
    """A gateway/vault outage during direct delete must fail loudly, never claim success."""
    seed_index("imp_u_TEST", "abc123")
    ctx = make_ctx("imp_u_TEST")

    from tests.conftest import FakeMemoryClient

    async def _down_on_delete(self, repo_key):
        raise ConnectionError("gateway down")

    monkeypatch.setattr(FakeMemoryClient, "delete_repo", _down_on_delete)

    res = await h.fn_delete_repo(ctx, h.DeleteRepoParams(repo="abc123"))
    assert res.status == "error"
    assert res.error.startswith("Failed to erase repo memory")


@pytest.mark.asyncio
async def test_list_repos_and_notes_avoid_n_plus_one_fetches(gateway, make_ctx,
                                                             seed_index, seed_memory):
    """Listing repos pulls names & counts ONLY (zero code_graph and zero per-repo note fetches)."""
    gateway.code_repos = {
        "imp_u_TEST": [
            {"repo_key": "r1", "root_path": "/dev/alpha", "files": 10, "defs": 20, "links": 5, "synced_at": 200},
            {"repo_key": "r2", "root_path": "/dev/beta", "files": 30, "defs": 40, "links": 9, "synced_at": 100},
        ]
    }
    gateway.code_graphs = {
        "imp_u_TEST": {
            "r1": {"files": [{"path": "a.py", "lang": "python"}], "defs": []},
            "r2": {"files": [{"path": "b.py", "lang": "python"}], "defs": []},
        }
    }
    seed_memory("imp_u_TEST", "r1", ["alpha note"])
    seed_memory("imp_u_TEST", "r2", ["beta note"])
    ctx = make_ctx("imp_u_TEST")

    res = await h.fn_list_repos(ctx, h.EmptyParams())
    assert res.status == "success", res.error
    methods = [m for _, m, _ in gateway.calls]
    assert "code_graph" not in methods
    assert "repo" not in methods

    # Reading notes for ONE repo loads note bodies ONLY for that repo.
    gateway.calls.clear()
    notes_res = await h.fn_list_notes(ctx, h.RepoParams(repo="alpha"))
    assert notes_res.status == "success", notes_res.error
    note_calls = [(m, k) for _, m, k in gateway.calls if m in ("repo", "code_graph")]
    assert note_calls == [("repo", "r1")]

    # Opening index for ONE repo loads code_graph ONLY for that repo.
    gateway.calls.clear()
    idx_res = await h.fn_get_index(ctx, h.RepoParams(repo="beta"))
    assert idx_res.status == "success", idx_res.error
    graph_calls = [(m, k) for _, m, k in gateway.calls if m == "code_graph"]
    assert graph_calls == [("code_graph", "r2")]
