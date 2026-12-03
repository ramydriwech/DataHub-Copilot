import pytest

from datahub_copilot.prompting import PRODUCT_IDENTITY, TRAINING_SYSTEM_PROMPT, ChatMessage, build_messages


def test_index_signature_and_counts(index):
    assert index.is_built()
    counts = index.counts()
    assert counts["functions"] > 20
    assert counts["rules"] == 10


def test_exact_entities_come_first(engine):
    result = engine.retrieve("explain: s := strsub(obj1.SECURITY_ID, 1); saveobjects(obj1);")
    exact = [i for i in result.items if i.origin == "exact"]
    assert {"strsub", "saveobjects"} <= {i.title for i in exact}
    first_semantic = next((n for n, i in enumerate(result.items) if i.origin != "exact"), len(result.items))
    assert all(i.origin == "exact" for i in result.items[:first_semantic])


def test_mandatory_fields_are_expanded(engine):
    # The prototype compared Mandatory to "YES" while the data says True: mandatory fields were never added.
    result = engine.retrieve("set obj1.SETTLEMENT_DATE of the trade")
    titles = {i.title for i in result.items}
    assert "DhTrade.SETTLEMENT_DATE" in titles
    expanded = {i.title for i in result.items if i.origin == "expansion"}
    assert {"DhTrade.TRADE_ID", "DhTrade.QUANTITY"} <= expanded | titles


def test_context_is_rendered_by_section(engine):
    result = engine.retrieve("write a rule that calls dh_valuation then traces the result with msgtrace(")
    assert "### Functions" in result.context
    assert "msgtrace" in result.context
    assert "### Services" in result.context
    assert len(result.context) <= engine.settings.context_char_budget * 1.5


def test_build_messages_uses_training_system_prompt():
    history = [
        ChatMessage("user", "hello"),
        ChatMessage("assistant", "hi"),
        ChatMessage("user", "write a rule"),
    ]
    messages = build_messages(history, context="### Functions\n- `msgtrace(string m)`")
    assert messages[0]["role"] == "system"
    assert messages[0]["content"].startswith(TRAINING_SYSTEM_PROMPT)
    assert "msgtrace" in messages[0]["content"]
    assert [m["role"] for m in messages[1:]] == ["user", "assistant", "user"]

    no_ctx = build_messages(history, context=None)
    assert no_ctx[0]["content"] == TRAINING_SYSTEM_PROMPT + PRODUCT_IDENTITY
    assert "You are **GenBr**" in TRAINING_SYSTEM_PROMPT  # must stay identical to the training prompt


def test_build_messages_requires_user_last():
    with pytest.raises(ValueError):
        build_messages([ChatMessage("assistant", "hi")], None)


def test_history_is_truncated():
    history = []
    for i in range(20):
        history += [ChatMessage("user", f"q{i}"), ChatMessage("assistant", f"a{i}")]
    history.append(ChatMessage("user", "last"))
    messages = build_messages(history, None, history_turns=3)
    assert messages[1]["role"] == "user"
    assert messages[-1]["content"] == "last"
    assert len(messages) == 1 + 5
