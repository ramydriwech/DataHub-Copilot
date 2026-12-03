"""Automatic metrics for generated business-rule scripts.

All metrics are reference-based or catalog-based and need no human judgement:

* **hallucinated calls** - function calls that exist neither in the catalog nor as rule codes (the main failure
  mode observed during the internship, e.g. ``logMessage`` instead of ``msgtrace``);
* **function recall / precision** - overlap between the catalog functions used by the
  reference script and by the generated one;
* **unknown fields** - ``obj.FIELD`` accesses whose field name exists nowhere in the schema;
* **token similarity** - difflib ratio between token sequences (a cheap CodeBLEU proxy);
* **balanced syntax** - brackets / braces / quotes are balanced.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import asdict, dataclass

from datahub_copilot.catalog import Catalog
from datahub_copilot.entities import DSL_KEYWORDS
from datahub_copilot.postprocess import looks_escaped, unescape

FENCE = re.compile(r"```[\w-]*\n(.*?)```", re.DOTALL)
STRING = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)
CALL = re.compile(r"(?<![\w.])([A-Za-z_]\w*)\s*\(")
METHOD_CALL = re.compile(r"\.\s*([A-Za-z_]\w*)\s*\(")
FIELD = re.compile(r"\b[A-Za-z_]\w*\.([A-Z][A-Z0-9_]+)\b")
TOKEN = re.compile(r"[A-Za-z_]\w*|\d+(?:\.\d+)?|:=|\?=|!=|<=|>=|\S")


def extract_code(answer: str) -> str:
    if looks_escaped(answer):  # raw logs of the fine-tuned model (see datahub_copilot.postprocess)
        answer = unescape(answer)
    blocks = FENCE.findall(answer)
    return "\n".join(blocks) if blocks else answer


def _strip(code: str) -> str:
    return STRING.sub('""', COMMENT.sub("", code))


def function_calls(code: str) -> list[str]:
    return [c for c in CALL.findall(_strip(code)) if c.lower() not in DSL_KEYWORDS]


def balanced(code: str) -> bool:
    stripped = _strip(code)
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[str] = []
    for ch in stripped:
        if ch in "([{":
            stack.append(ch)
        elif ch in pairs and (not stack or stack.pop() != pairs[ch]):
            return False
    return not stack and stripped.count('"') % 2 == 0


@dataclass
class Scores:
    n_calls: int
    n_hallucinated_calls: int
    hallucinated: list[str]
    function_recall: float | None
    function_precision: float | None
    n_fields: int
    n_unknown_fields: int
    token_similarity: float
    balanced: bool
    has_code: bool

    def to_dict(self) -> dict:
        return asdict(self)


class Scorer:
    def __init__(self, catalog: Catalog):
        self.functions = set(catalog.function_by_lower)
        self.methods = set(catalog.methods_by_lower)
        self.fields = set(catalog.fields_by_name)
        # Rules can be called like functions (INTERNAL_PROCESSING user-defined functions).
        self.rule_codes = {code.lower() for code in catalog.rule_by_code}
        self.known_calls = self.functions | self.methods | self.rule_codes | DSL_KEYWORDS | {"callservice"}

    def catalog_functions(self, code: str) -> set[str]:
        return {c.lower() for c in function_calls(code) if c.lower() in self.functions}

    def score(self, answer: str, reference: str) -> Scores:
        code = extract_code(answer)
        calls = function_calls(code)
        hallucinated = sorted({c for c in calls if c.lower() not in self.known_calls})
        n_halluc = sum(1 for c in calls if c.lower() not in self.known_calls)

        ref_fn, gen_fn = self.catalog_functions(reference), self.catalog_functions(code)
        recall = len(ref_fn & gen_fn) / len(ref_fn) if ref_fn else None
        precision = len(ref_fn & gen_fn) / len(gen_fn) if gen_fn else None

        fields = FIELD.findall(_strip(code))
        unknown_fields = [f for f in fields if f not in self.fields]

        ref_tokens, gen_tokens = TOKEN.findall(reference), TOKEN.findall(code)
        similarity = difflib.SequenceMatcher(None, ref_tokens, gen_tokens, autojunk=False).ratio()

        return Scores(
            n_calls=len(calls),
            n_hallucinated_calls=n_halluc,
            hallucinated=hallucinated,
            function_recall=recall,
            function_precision=precision,
            n_fields=len(fields),
            n_unknown_fields=len(unknown_fields),
            token_similarity=round(similarity, 4),
            balanced=balanced(code),
            has_code=bool(FENCE.search(answer)) or ";" in code,
        )


def aggregate(scores: list[Scores]) -> dict[str, float]:
    def mean(values):
        values = [v for v in values if v is not None]
        return round(sum(values) / len(values), 4) if values else float("nan")

    total_calls = sum(s.n_calls for s in scores)
    total_fields = sum(s.n_fields for s in scores)
    return {
        "n": len(scores),
        "hallucinated_call_rate": round(sum(s.n_hallucinated_calls for s in scores) / total_calls, 4)
        if total_calls
        else 0.0,
        "answers_with_hallucination": mean([1.0 if s.n_hallucinated_calls else 0.0 for s in scores]),
        "function_recall": mean([s.function_recall for s in scores]),
        "function_precision": mean([s.function_precision for s in scores]),
        "unknown_field_rate": round(sum(s.n_unknown_fields for s in scores) / total_fields, 4)
        if total_fields
        else 0.0,
        "token_similarity": mean([s.token_similarity for s in scores]),
        "balanced_syntax": mean([1.0 if s.balanced else 0.0 for s in scores]),
        "has_code": mean([1.0 if s.has_code else 0.0 for s in scores]),
    }
