from villager.core.agent_loop import _parse_one_json


def test_parse_simple_json():
    text = '{"type": "final", "text": "hello"}'
    res = _parse_one_json(text)
    assert res.ok
    assert res.value == {"type": "final", "text": "hello"}


def test_parse_markdown_json():
    text = """
```json
{
  "type": "tool_call",
  "tool": "ls",
  "args": {}
}
```
"""
    res = _parse_one_json(text)
    assert res.ok
    assert res.value == {"type": "tool_call", "tool": "ls", "args": {}}


def test_parse_markdown_no_lang():
    text = """
```
{"foo": "bar"}
```
"""
    res = _parse_one_json(text)
    assert res.ok
    assert res.value == {"foo": "bar"}


def test_parse_surrounded_text():
    text = """
Here is the json:
```json
{"a": 1}
```
Hope that helps.
"""
    res = _parse_one_json(text)
    assert res.ok
    assert res.value == {"a": 1}


def test_parse_tool_envelope_wraps_into_tool_call():
    text = (
        "<|channel|>commentary to=run_shell <|constrain|>json<|message|>"
        '{"cmd":["bash","-lc","date"]}'
    )
    res = _parse_one_json(text)
    assert res.ok
    assert res.value == {
        "type": "tool_call",
        "tool": "run_shell",
        "args": {"cmd": ["bash", "-lc", "date"]},
    }


def test_parse_tool_envelope_strips_functions_prefix():
    text = (
        "<|start|>assistant<|channel|>commentary to=functions.list_dir <|constrain|>json<|message|>"
        '{"path":"."}'
    )
    res = _parse_one_json(text)
    assert res.ok
    assert res.value == {
        "type": "tool_call",
        "tool": "list_dir",
        "args": {"path": "."},
    }


def test_parse_tool_envelope_allows_tool_args_shape_with_trailing_junk():
    text = (
        "<|channel|>commentary to=run_shell <|constrain|>json<|message|>"
        '{"tool":"list_dir","args":{"path":"."}}}'
    )
    res = _parse_one_json(text)
    assert res.ok
    assert res.value == {
        "type": "tool_call",
        "tool": "list_dir",
        "args": {"path": "."},
    }


def test_parse_tool_envelope_preserves_explicit_type():
    text = '<|channel|>commentary to=run_shell <|message|>{"type":"final","text":"ok"}'
    res = _parse_one_json(text)
    assert res.ok
    assert res.value == {"type": "final", "text": "ok"}


def test_parse_message_envelope_without_tool_name():
    text = '<|message|>{"foo": "bar"}'
    res = _parse_one_json(text)
    assert res.ok
    assert res.value == {"foo": "bar"}


def test_parse_fail():
    text = "some random text"
    res = _parse_one_json(text)
    assert not res.ok


def test_parse_malformed_json():
    text = '{"a": 1'
    res = _parse_one_json(text)
    assert not res.ok
