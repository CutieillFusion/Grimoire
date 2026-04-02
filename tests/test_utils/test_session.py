"""Tests for session persistence."""

from grimoire.core.message import AssistantMessage, TextBlock, create_user_message
from grimoire.utils.session import (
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
