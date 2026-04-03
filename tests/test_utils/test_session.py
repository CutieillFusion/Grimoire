"""Tests for session persistence."""

import time

from grimoire.core.message import AssistantMessage, TextBlock, create_user_message
from grimoire.utils.session import (
    format_relative_time,
    list_sessions,
    load_session,
    new_session_id,
    save_message,
    save_messages,
)


def test_new_session_id():
    sid = new_session_id()
    assert isinstance(sid, str)
    assert len(sid) == 36  # UUID format


def test_save_and_load_roundtrip(tmp_path):
    sid = "test-session"
    msg1 = create_user_message("hello")
    msg2 = AssistantMessage(content=[TextBlock(text="hi back")])

    save_message(tmp_path, sid, msg1)
    save_message(tmp_path, sid, msg2)

    loaded = load_session(tmp_path, sid)
    assert len(loaded) == 2
    assert loaded[0].content == "hello"
    assert loaded[1].content[0].text == "hi back"


def test_save_messages_overwrites(tmp_path):
    sid = "test"
    save_message(tmp_path, sid, create_user_message("first"))
    save_messages(tmp_path, sid, [create_user_message("only")])
    loaded = load_session(tmp_path, sid)
    assert len(loaded) == 1
    assert loaded[0].content == "only"


def test_load_nonexistent_session(tmp_path):
    loaded = load_session(tmp_path, "doesnotexist")
    assert loaded == []


def test_list_sessions(tmp_path):
    save_message(tmp_path, "sess-1", create_user_message("first session"))
    save_message(tmp_path, "sess-2", create_user_message("second session"))
    sessions = list_sessions(tmp_path)
    assert len(sessions) == 2
    ids = {s.session_id for s in sessions}
    assert "sess-1" in ids
    assert "sess-2" in ids


def test_list_sessions_empty_dir(tmp_path):
    sessions = list_sessions(tmp_path)
    assert sessions == []


def test_list_sessions_limit(tmp_path):
    for i in range(5):
        save_message(tmp_path, f"sess-{i}", create_user_message(f"message {i}"))
    sessions = list_sessions(tmp_path, limit=3)
    assert len(sessions) == 3


def test_list_sessions_nonexistent_dir(tmp_path):
    sessions = list_sessions(tmp_path / "does_not_exist")
    assert sessions == []


# ── format_relative_time ──────────────────────────────────────────────────────


def test_format_relative_time_just_now():
    result = format_relative_time(time.time() - 5)
    assert result == "just now"


def test_format_relative_time_minutes():
    result = format_relative_time(time.time() - 90)  # 1.5 minutes ago
    assert result == "1m ago"


def test_format_relative_time_hours():
    result = format_relative_time(time.time() - 7200)  # 2 hours ago
    assert result == "2h ago"


def test_format_relative_time_yesterday():
    result = format_relative_time(time.time() - 86400 * 1.5)
    assert result == "yesterday"


def test_format_relative_time_days():
    result = format_relative_time(time.time() - 86400 * 4)
    assert result == "4d ago"


def test_format_relative_time_weeks():
    result = format_relative_time(time.time() - 86400 * 14)
    assert result == "2w ago"


def test_format_relative_time_months():
    result = format_relative_time(time.time() - 86400 * 60)
    assert result == "2mo ago"


def test_format_relative_time_years():
    result = format_relative_time(time.time() - 86400 * 400)
    assert result == "1y ago"
