"""Tests for "Everything Webbee holds" and the one forget door.

What is defended: every place the vault reports is SHOWN (account, indexed
repos, memory left over from deleted repos, unknown sections under their raw
name), every delete goes through ``forget_memory``'s door and is re-read
afterwards, a door that leaves something behind is reported as such, and a
forget confirmation only ever opens for the exact thing the user saw.
"""
from __future__ import annotations

import pytest

import handlers as h
import panels
from memory_places import conversation_token, place_token
from tests.test_modals_and_back import has, tree

UID = "imp_u_TEST"


@pytest.fixture
def seeded(gateway, seed_index, seed_memory):
    """An account, one indexed repo with extra sections, and one orphan."""
    seed_index(UID, "live01", repo_root="/Users/dev/wpanel")
    seed_memory(UID, "live01", ["a note"])
    gateway.facts[UID] = [{"fact_id": "fact_1", "fact": "always deploy via script"}]
    gateway.places[UID] = {
        "account": {
            "counts": {"graph.context_events": 81, "evidence.proven_facts": 39,
                       "brand_new.section": 7},
            "conversations": [{"id": "conv-a", "session_id": "s1", "kind": "chat",
                               "title": "Old chat", "messages": 12, "indexed": False}],
            "skeleton": [{"app_id": "mail", "sections": ["inbox", "drafts"]}],
        },
        "repo:live01": {"counts": {"working.turn_memory": 1514, "working.lyapunov_state": 4},
                        "conversations": [{"id": "conv-t", "kind": "terminal",
                                           "title": "Terminal run", "messages": 40}]},
        "repo:gone99": {"counts": {"goals.targets": 777, "artifacts.artifacts": 13},
                        "title": "oldrepo", "root": "/Users/dev/oldrepo"},
    }
    return gateway


async def _section(ctx, **kw):
    return await panels.memory_panel(ctx, section="everything", **kw)


# ── showing ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_everything_shows_account_repo_and_orphan(seeded, make_ctx):
    out = tree(await _section(make_ctx(UID)))
    assert "Everything Webbee holds" in out
    assert "Your account" in out and "Context graph events" in out and "Rules" in out
    assert "Working memory (turn notes)" in out and "Session stability state" in out
    assert "lyapunov" not in out.lower()   # plain names only in the UI
    assert "oldrepo" in out and "code index deleted — memory left over" in out
    assert "Goals and plan items" in out and "Saved command outputs" in out
    assert "Old chat" in out and "no index row" in out and "Terminal run" in out
    assert "Forget all account memory" in out and "Forget everything about this repo" in out
    assert "'fwhat': 'skeleton'" in out and "'fkey': 'mail'" in out
    assert "'fwhat': 'all'" in out


@pytest.mark.asyncio
async def test_unknown_count_keys_are_shown_raw(seeded, make_ctx):
    out = tree(await _section(make_ctx(UID)))
    assert "brand_new.section" in out


@pytest.mark.asyncio
async def test_overview_and_left_panel_show_left_over_memory(seeded, make_ctx):
    ctx = make_ctx(UID)
    over = tree(await panels.memory_panel(ctx))
    assert "Everything Webbee holds about you" in over
    assert "Memory left from deleted repos" in over and "oldrepo" in over
    left = tree(await panels.repos_panel(ctx))
    assert "Memory left from deleted repos" in left and "oldrepo" in left
    # opening the orphan shows its memory, not "nothing stored"
    view = tree(await panels.memory_panel(ctx, repo="gone99"))
    assert "Goals and plan items" in view


@pytest.mark.asyncio
async def test_empty_account_still_offers_the_whole_memory(gateway, make_ctx):
    gateway.places[UID] = {"account": {"counts": {"working.turn_memory": 3}}}
    out = tree(await panels.memory_panel(make_ctx(UID)))
    assert "No repo memory yet" in out
    assert "'section': 'everything'" in out


# ── confirmations are bound to their subject ──────────────────────────

@pytest.mark.asyncio
async def test_forget_modal_needs_a_matching_token(seeded, make_ctx):
    ctx = make_ctx(UID)
    listing = await ctx._gw_namespace("memory", None).everything()
    orphan = next(p for p in listing["places"] if p["place"] == "repo:gone99")

    assert not has(await _section(ctx, fwhat="place", fkey="repo:gone99"), "Dialog")
    assert not has(await _section(ctx, fwhat="place", fkey="repo:gone99", token="deadbeef"), "Dialog")
    shown = await _section(ctx, fwhat="place", fkey="repo:gone99", token=place_token(orphan))
    assert has(shown, "Dialog")
    assert "forget_memory" in tree(shown) and "'key': 'repo:gone99'" in tree(shown)

    await h.fn_forget_memory(ctx, h.ForgetMemoryParams(what="place", key="repo:gone99"))
    after = await _section(ctx, fwhat="place", fkey="repo:gone99", token=place_token(orphan))
    assert not has(after, "Dialog"), "confirmation came back after its subject was forgotten"


@pytest.mark.asyncio
async def test_conversation_modal_binds_to_the_conversation(seeded, make_ctx):
    ctx = make_ctx(UID)
    conv = seeded.places[UID]["account"]["conversations"][0]
    shown = await _section(ctx, fwhat="conversation", fkey="conv-a", token=conversation_token(conv))
    assert has(shown, "Dialog") and "Old chat" in tree(shown)
    conv["messages"] = 13   # it changed after the window was opened
    assert not has(await _section(ctx, fwhat="conversation", fkey="conv-a",
                                  token=conversation_token({**conv, "messages": 12})), "Dialog")


# ── forget_memory ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_forget_memory_place_success_is_direct(seeded, make_ctx):
    res = await h.fn_forget_memory(make_ctx(UID), h.ForgetMemoryParams(what="place", key="repo:gone99"))
    assert res.status == "success", res.error
    assert "repo:gone99" not in seeded.places[UID]
    assert res.data.verified is True and res.data.left == {}
    assert "Goals and plan items 777" in res.summary and "confirmed nothing" in res.summary
    methods = [m for _, m, _ in seeded.calls]
    assert methods == ["forget"]


@pytest.mark.asyncio
async def test_forget_memory_conversation_and_rule(seeded, make_ctx):
    ctx = make_ctx(UID)
    res = await h.fn_forget_memory(ctx, h.ForgetMemoryParams(what="conversation", key="conv-t"))
    assert res.status == "success", res.error
    assert seeded.places[UID]["repo:live01"]["conversations"] == []
    res = await h.fn_forget_memory(ctx, h.ForgetMemoryParams(what="law", key="fact_1"))
    assert res.status == "success", res.error
    assert seeded.facts[UID] == []


@pytest.mark.asyncio
async def test_forget_memory_409_names_what_is_left(seeded, make_ctx):
    seeded.stubborn.add("repo:gone99")
    res = await h.fn_forget_memory(make_ctx(UID), h.ForgetMemoryParams(what="place", key="repo:gone99"))
    assert res.status == "error"
    assert "Goals and plan items 777" in res.error and "NOT confirmed" in res.error
    assert res.retryable is True


@pytest.mark.asyncio
async def test_forget_memory_never_guesses(seeded, make_ctx):
    ctx = make_ctx(UID)
    for p in (h.ForgetMemoryParams(what="place"), h.ForgetMemoryParams(what="conversation", key=" "),
              h.ForgetMemoryParams(what="place", key="gone99"), h.ForgetMemoryParams(what="nuke", key="x"),
              h.ForgetMemoryParams(what="evidence", key="f1")):
        assert (await h.fn_forget_memory(ctx, p)).status == "error"
    assert not any(m in ("forget", "everything") for _, m, _ in seeded.calls)
    # A syntactically valid key sends ONE direct forget command without pre-scanning everything().
    missing = await h.fn_forget_memory(ctx, h.ForgetMemoryParams(what="place", key="repo:nope"))
    assert missing.status == "success" and missing.data.forgotten == {}
    assert "nothing was stored" in missing.summary
    assert [m for _, m, _ in seeded.calls] == ["forget"]


@pytest.mark.asyncio
async def test_forget_everything(seeded, make_ctx):
    res = await h.fn_forget_memory(make_ctx(UID), h.ForgetMemoryParams(what="all"))
    assert res.status == "success", res.error
    assert res.data.total_after == 0
    assert (await make_ctx(UID)._gw_namespace("memory", None).everything())["places"] == []


@pytest.mark.asyncio
async def test_memory_overview_lists_every_place(seeded, make_ctx):
    res = await h.fn_memory_overview(make_ctx(UID), h.EmptyParams())
    assert res.status == "success", res.error
    assert res.data.orphan_count == 1 and res.data.place_count == 3
    assert "left over" in res.summary and "repo:gone99" in res.summary


# ── delete_repo verifies against the whole memory ─────────────────────

@pytest.mark.asyncio
async def test_delete_repo_takes_every_section_and_rereads(seeded, make_ctx):
    res = await h.fn_delete_repo(make_ctx(UID), h.DeleteRepoParams(repo="wpanel"))
    assert res.status == "success", res.error
    assert "repo:live01" not in seeded.places[UID] and "live01" not in seeded.files[UID]
    assert res.data["verified"] is True and res.data["left"] == {}
    assert res.data["forgotten"]["working.turn_memory"] == 1514


@pytest.mark.asyncio
async def test_delete_repo_erases_an_orphan_by_key(seeded, make_ctx):
    res = await h.fn_delete_repo(make_ctx(UID), h.DeleteRepoParams(repo="gone99"))
    assert res.status == "success", res.error
    assert "repo:gone99" not in seeded.places[UID]
    assert "oldrepo" in res.summary


@pytest.mark.asyncio
async def test_delete_repo_finds_a_repo_held_only_as_a_place(seeded, make_ctx, monkeypatch):
    """Live 12-18: the panel listed fc9360196fcd, the delete said "No repo matches".
    A repo place the whole memory holds is erasable by its key even when it is
    neither in the index list nor an orphan."""
    import handlers_purge
    seeded.places[UID]["repo:fc9360196fcd"] = {"counts": {"graph.context_events": 9},
                                               "root": "/root/wt-old"}
    real = handlers_purge.load_everything

    async def _flagged_indexed(ctx):   # the vault says its code index exists: not an orphan
        listing = await real(ctx)
        for p in listing["places"]:
            if p.get("place") == "repo:fc9360196fcd":
                p["indexed_repo"] = True
        return listing
    monkeypatch.setattr(handlers_purge, "load_everything", _flagged_indexed)
    res = await h.fn_delete_repo(make_ctx(UID), h.DeleteRepoParams(repo="fc9360196fcd"))
    assert res.status == "success", res.error
    assert "repo:fc9360196fcd" not in seeded.places[UID]


@pytest.mark.asyncio
async def test_delete_repo_says_could_not_read_when_the_whole_memory_fails(
        seeded, make_ctx, monkeypatch):
    """An outage of the whole-memory read is never answered as "No repo matches"."""
    import handlers_purge

    async def _down(ctx):
        return None
    monkeypatch.setattr(handlers_purge, "load_everything", _down)
    res = await h.fn_delete_repo(make_ctx(UID), h.DeleteRepoParams(repo="fc9360196fcd"))
    assert res.status == "error"
    assert "Could not read your whole memory" in res.error and "No repo matches" not in res.error


@pytest.mark.asyncio
async def test_delete_repo_reports_left_overs_from_the_reread(seeded, make_ctx):
    seeded.stubborn.add("repo:live01")
    res = await h.fn_delete_repo(make_ctx(UID), h.DeleteRepoParams(repo="live01"))
    assert res.status == "error"
    assert "NOT confirmed" in res.error and "Working memory (turn notes)" in res.error


# ── active-session protection (409 Conflict) & workspace_root identity ─

@pytest.mark.asyncio
async def test_forget_memory_blocks_running_sessions_by_default_and_allows_force(seeded, make_ctx):
    seeded.running_sessions["repo:live01"] = ["marathon-imp_u_TEST-rlive01-sabc123"]
    ctx = make_ctx(UID)

    denied = await h.fn_forget_memory(ctx, h.ForgetMemoryParams(what="place", key="repo:live01"))
    assert denied.status == "error"
    assert denied.retryable is False
    assert "marathon-imp_u_TEST-rlive01-sabc123" in denied.error
    assert "force=True" in denied.error
    assert "repo:live01" in seeded.places[UID]

    forced = await h.fn_forget_memory(
        ctx, h.ForgetMemoryParams(what="place", key="repo:live01", force=True)
    )
    assert forced.status == "success", forced.error
    assert "repo:live01" not in seeded.places[UID]


@pytest.mark.asyncio
async def test_delete_repo_never_kills_running_session(seeded, make_ctx):
    seeded.running_sessions["repo:live01"] = ["marathon-imp_u_TEST-rlive01-sabc123"]
    res = await h.fn_delete_repo(make_ctx(UID), h.DeleteRepoParams(repo="wpanel"))
    assert res.status == "error"
    assert res.retryable is False
    assert "marathon-imp_u_TEST-rlive01-sabc123" in res.error
    assert "repo:live01" in seeded.places[UID]


@pytest.mark.asyncio
async def test_workspace_root_and_active_sessions_are_not_marked_orphan(gateway, make_ctx):
    import time
    now = time.time()
    gateway.places[UID] = {
        "repo:wsroot01": {
            "counts": {"working.turn_memory": 42},
            "root": "/Users/val-mac/Projects/imperal-cloud-main",
            "conversations": [
                {"id": "marathon-imp_u_TEST-rwsroot01-s98a5fd", "kind": "terminal",
                 "title": "Master", "messages": 10, "updated_at": now - 60},
            ],
        },
        "repo:oldgone02": {
            "counts": {"goals.targets": 12},
            "root": "/Users/val-mac/Projects/deleted-repo",
            "conversations": [
                {"id": "marathon-imp_u_TEST-roldgone02-s111111", "kind": "terminal",
                 "title": "Ancient", "messages": 3, "updated_at": now - 30 * 86400},
            ],
        },
    }
    ctx = make_ctx(UID)

    ov = await h.fn_memory_overview(ctx, h.EmptyParams())
    assert ov.status == "success", ov.error
    assert ov.data.orphan_count == 1
    by_place = {p["place"]: p for p in ov.data.places}
    assert by_place["repo:wsroot01"]["place_kind"] == "workspace_root"
    assert by_place["repo:wsroot01"]["repo_root"] == "/Users/val-mac/Projects/imperal-cloud-main"
    assert by_place["repo:wsroot01"]["orphan"] is False
    assert by_place["repo:wsroot01"]["has_active_sessions"] is True
    assert by_place["repo:oldgone02"]["orphan"] is True

    out = tree(await _section(ctx))
    assert "workspace_root (multi-repo workspace)" in out
    assert "/Users/val-mac/Projects/imperal-cloud-main" in out
    assert "code index deleted — memory left over" in out  # only for oldgone02


@pytest.mark.asyncio
async def test_list_repos_keeps_workspace_root_without_code_index(gateway, make_ctx):
    f = gateway.file(UID, "ws8ff65fbc")
    f["repo_root"] = "/Users/val-mac/Projects/imperal-cloud-main"
    f["place_kind"] = "workspace_root"
    f["entries"] = [{"note": "multi-repo workspace note", "citations": []}]
    f["version"] = 1

    res = await h.fn_list_repos(make_ctx(UID), h.EmptyParams())
    assert res.status == "success", res.error
    assert len(res.data) == 1
    item = res.data[0]
    assert item["repo_key"] == "ws8ff65fbc"
    assert item["repo_root"] == "/Users/val-mac/Projects/imperal-cloud-main"
    assert item["place_kind"] == "workspace_root"
    assert item["has_index"] is False
    assert item["has_notes"] is True
    assert "imperal-cloud-main" in res.summary
    assert "workspace_root" in res.summary
