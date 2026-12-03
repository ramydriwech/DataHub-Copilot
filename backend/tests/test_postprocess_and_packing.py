from datahub_copilot.catalog import Function, Rule
from datahub_copilot.entities import CALL, EntityLinker
from datahub_copilot.postprocess import EscapeFixer, fix_stream, looks_escaped, unescape
from datahub_copilot.retriever import MAX_USAGE_FUNCTIONS, RULE_BUDGET_SHARE, ContextItem, _render_single

ESCAPED = '//trace\\nif (a != \\"\\") {\\n  msgtrace(\\"line\\\\n\\");\\n}'
EXPECTED = '//trace\nif (a != "") {\n  msgtrace("line\\n");\n}'


def test_unescape_one_level_keeps_dsl_escapes():
    assert looks_escaped(ESCAPED)
    assert unescape(ESCAPED) == EXPECTED  # the DSL "\n" literal survives


def test_fix_stream_on_escaped_answer_split_anywhere():
    for size in (1, 2, 3, 7, 50):
        chunks = [ESCAPED[i : i + size] for i in range(0, len(ESCAPED), size)]
        assert "".join(fix_stream(chunks)) == EXPECTED, size


def test_fix_stream_leaves_normal_answers_untouched():
    normal = 'Here is the rule:\n```dsl\nmsgtrace("a\\nb");\n```'
    assert "".join(fix_stream([normal[:5], normal[5:]])) == normal
    prose = "No code here, just a long explanation " * 10
    assert "".join(fix_stream([prose])) == prose


def test_short_escaped_answer_is_fixed_on_flush():
    fixer = EscapeFixer()
    assert fixer.feed("a := 1;\\nb := 2;") == "a := 1;\nb := 2;"
    assert fixer.flush() == ""


def test_rule_called_as_function_is_linked(engine):
    ent = EntityLinker(engine.catalog).link("x := DEMO_DIVIDE_100(price);")
    assert ent.rules == ["DEMO_DIVIDE_100"]
    result = engine.retrieve("x := DEMO_DIVIDE_100(price);")
    assert any(i.kind == "rule" and i.origin == "exact" for i in result.items)


def test_packing_keeps_functions_when_rules_are_long(engine):
    long_rule = Rule(code="R", name="long", script="x := 1;\n" * 400)
    rules = [ContextItem(f"rule:{n}", "rule", f"rule {n}", 0.95, "semantic", long_rule) for n in range(4)]
    fn = ContextItem("function:msgtrace", "function", "msgtrace", 0.75, "semantic", Function("msgtrace"))
    kept, context = engine.retriever._pack(rules + [fn])
    assert fn in kept
    assert "msgtrace" in context
    # Example rules are capped to a share of the budget (measured on what is actually rendered).
    rule_chars = sum(len(_render_single(i)) + 1 for i in kept if i.kind == "rule")
    assert 0 < rule_chars <= engine.settings.context_char_budget * RULE_BUDGET_SHARE


def test_functions_called_by_example_rules_are_documented(engine):
    # Business descriptions rarely name the helpers a rule needs: semantic search alone never
    # found them (function_recall@docs = 0 on the real benchmark). The example rules do call them.
    result = engine.retrieve("Write a rule that removes leading zeros from long TICKER codes")
    rules = [i.obj for i in result.items if i.kind == "rule"]
    assert rules
    called = {n.lower() for r in rules for n in CALL.findall(r.script)} & set(
        engine.catalog.function_by_lower
    )
    functions = [i for i in result.items if i.kind == "function"]
    documented = {i.title.lower() for i in functions}
    assert called
    assert len(called & documented) >= min(len(called), MAX_USAGE_FUNCTIONS)
    # usage-expanded docs are packed before the purely semantic ones
    origins = [i.origin for i in functions if i.origin != "exact"]
    assert "usage" in origins
    assert origins == sorted(origins, key=lambda o: o != "usage")
