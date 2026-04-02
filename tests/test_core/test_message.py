"""Tests for core message types."""

from grimoire.core.message import (
    AssistantMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    create_tool_result_message,
    create_user_message,
    extract_text,
    extract_tool_uses,
    messages_to_api_format,
)


def test_create_user_message_text():
    msg = create_user_message("hello")
    assert msg.role == "user"
    assert msg.content == "hello"
    assert msg.uuid is not None


def test_create_tool_result_message():
    msg = create_tool_result_message("tool-123", "result text", is_error=False)
    assert msg.role == "user"
    assert len(msg.content) == 1
    block = msg.content[0]
    assert isinstance(block, ToolResultBlock)
    assert block.tool_use_id == "tool-123"
    assert block.content == "result text"
    assert block.is_error is False


def test_create_tool_result_message_error():
    msg = create_tool_result_message("tool-456", "bad", is_error=True)
    assert msg.content[0].is_error is True


def test_extract_tool_uses():
    msg = AssistantMessage(
        content=[
            TextBlock(text="Let me check"),
            ToolUseBlock(id="t1", name="Read", input={"file_path": "/tmp/x"}),
            ToolUseBlock(id="t2", name="Bash", input={"command": "ls"}),
        ]
    )
    uses = extract_tool_uses(msg)
    assert len(uses) == 2
    assert uses[0].name == "Read"
    assert uses[1].name == "Bash"


def test_extract_tool_uses_no_tools():
    msg = AssistantMessage(content=[TextBlock(text="Just text")])
    assert extract_tool_uses(msg) == []


def test_extract_text():
    msg = AssistantMessage(
        content=[
            TextBlock(text="Hello "),
            ToolUseBlock(id="t1", name="Read", input={}),
            TextBlock(text="world"),
        ]
    )
    assert extract_text(msg) == "Hello world"


def test_messages_to_api_format():
    messages = [
        create_user_message("hi"),
        AssistantMessage(content=[TextBlock(text="hello")]),
    ]
    api = messages_to_api_format(messages)
    assert len(api) == 2
    assert api[0]["role"] == "user"
    assert api[0]["content"] == "hi"
    assert api[1]["role"] == "assistant"
    assert api[1]["content"][0]["type"] == "text"
