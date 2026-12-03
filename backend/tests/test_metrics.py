import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "evaluation"))

from metrics import Scorer, aggregate, balanced, extract_code, function_calls  # noqa: E402

REFERENCE = 's := strsub(obj1.SECURITY_ID, 1);\nmsgtrace("value: " + s);\nsaveobjects(obj1);'


@pytest.fixture(scope="module")
def scorer(catalog):
    return Scorer(catalog)


def test_extract_code_prefers_fenced_blocks():
    answer = "Here you go:\n```dsl\nmsgtrace('x');\n```\nDone."
    assert extract_code(answer).strip() == "msgtrace('x');"
    assert extract_code("msgtrace('x');") == "msgtrace('x');"


def test_function_calls_ignore_keywords_strings_and_comments():
    code = 'if (a) { foo(1); } // bar(2)\nmsg := "baz(3)"; while (x) qux();'
    assert function_calls(code) == ["foo", "qux"]


def test_balanced():
    assert balanced('if (a) { b := c[0]; s := "(" ; }')
    assert not balanced("if (a { b; }")


def test_perfect_answer(scorer):
    s = scorer.score(f"```dsl\n{REFERENCE}\n```", REFERENCE)
    assert s.n_hallucinated_calls == 0
    assert s.function_recall == 1.0 and s.function_precision == 1.0
    assert s.token_similarity == 1.0
    assert s.balanced and s.has_code


def test_hallucinated_function_is_detected(scorer):
    s = scorer.score('```dsl\nlogMessage("x");\nsaveobjects(obj1);\n```', REFERENCE)
    assert s.hallucinated == ["logMessage"]
    assert s.n_calls == 2 and s.n_hallucinated_calls == 1
    assert s.function_recall == pytest.approx(1 / 3)
    assert s.function_precision == 1.0


def test_aggregate(scorer):
    scores = [
        scorer.score(f"```\n{REFERENCE}\n```", REFERENCE),
        scorer.score('```\nlogMessage("x");\n```', REFERENCE),
    ]
    agg = aggregate(scores)
    assert agg["n"] == 2
    assert agg["answers_with_hallucination"] == 0.5
    assert agg["hallucinated_call_rate"] == pytest.approx(1 / 4)


def test_escaped_answer_is_scored_after_unescaping(scorer):
    # Fine-tuned model output: literal \n and \" on one line, starting with a comment.
    escaped = r"//comment first\nsaveobjects(obj1);\nmsgtrace(\"ok\");"
    s = scorer.score(escaped, REFERENCE)
    assert s.n_calls == 2 and s.n_hallucinated_calls == 0


def test_rule_codes_are_valid_calls(scorer):
    s = scorer.score("```\nx := DEMO_DIVIDE_100(5);\n```", REFERENCE)
    assert s.hallucinated == []
