"""Test riêng cho B1: canary phải giữ nguyên bundle theo session."""

from lab.canary import StickyRouter


def _sessions(n=400):
    return [f"ticket-{i}" for i in range(n)]


def test_ramp_up_does_not_move_open_sessions():
    """Tăng 5% -> 25% -> 50%: session đã mở giữ nguyên cohort ở mọi lượt sau."""
    r = StickyRouter()
    r.set_percent(5)
    first = {s: r.assign(s) for s in _sessions()}
    # Phải có session nằm ở bucket 5..49: nếu router bốc lại theo tỉ lệ mới, các session này sẽ đổi stable -> canary.
    movable = [s for s in first if 5 <= r.bucket(s) < 50]
    assert movable
    for pct in (25, 50):
        r.set_percent(pct)
        for s in _sessions():
            assert r.assign(s) == first[s], f"{s} đổi cohort khi tăng canary lên {pct}%"


def test_new_sessions_follow_current_percent():
    """Session mới sau khi tăng tỉ lệ được chia theo tỉ lệ mới (bucket < percent)."""
    r = StickyRouter()
    r.set_percent(25)
    for s in _sessions():
        assert r.assign(s) == ("canary" if r.bucket(s) < 25 else "stable")


def test_abort_drains_canary_and_routes_new_sessions_to_stable():
    r = StickyRouter()
    r.set_percent(50)
    old = {s: r.assign(s) for s in _sessions(100)}
    drained = r.abort()
    assert drained == sorted(s for s, c in old.items() if c == "canary")
    assert r.canary_percent == 0 and r.aborted
    # Session canary đang mở vẫn ở canary cho tới khi drain xong (không đổi bundle giữa chừng).
    assert all(r.assign(s) == old[s] for s in old)
    # Mọi session mới đi stable, kể cả session có bucket rất thấp.
    new = [s for s in _sessions(1000)[100:] if r.bucket(s) < 50]
    assert new and all(r.assign(s) == "stable" for s in new)
    # Set lại percent sau abort cũng không mở lại canary.
    r.set_percent(50)
    assert all(r.assign(s) == "stable" for s in _sessions(2000)[1000:])


def test_end_session_releases_assignment():
    r = StickyRouter()
    r.set_percent(100)
    assert r.assign("t-x") == "canary"
    r.end_session("t-x")
    r.set_percent(0)
    assert r.assign("t-x") == "stable"
