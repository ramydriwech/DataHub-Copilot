"""Deterministic entity linking.

Replaces the Phi-3 keyword extractor of the prototype: instead of asking a second LLM to
guess keywords, we look for identifiers that *exist* in the catalog (functions, methods,
services, classes, tables, fields), both in DSL code (``foo(``, ``obj.FIELD``,
``callservice("x")``...) and in plain-language questions. It is instantaneous, needs no
GPU memory and cannot hallucinate entities.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .catalog import Catalog, Field, Method

DSL_KEYWORDS = {
    "if",
    "else",
    "while",
    "until",
    "for",
    "in",
    "do",
    "foreach",
    "return",
    "skip",
    "abort",
    "try",
    "onerror",
    "to",
    "downto",
    "and",
    "or",
    "not",
    "switch",
    "case",
}

# Common English words that are also function/service names: only linked when written as a call.
AMBIGUOUS_WORDS = {
    "abs",
    "array",
    "average",
    "case",
    "checking",
    "class",
    "concat",
    "contains",
    "convert",
    "count",
    "date",
    "delete",
    "email",
    "encode",
    "error",
    "exchange",
    "export",
    "field",
    "fields",
    "find",
    "first",
    "floor",
    "format",
    "function",
    "import",
    "index",
    "insert",
    "internet",
    "last",
    "length",
    "list",
    "match",
    "max",
    "median",
    "merge",
    "method",
    "min",
    "month",
    "now",
    "number",
    "object",
    "objects",
    "order",
    "power",
    "price",
    "print",
    "query",
    "random",
    "rebalance",
    "replace",
    "replan",
    "return",
    "round",
    "rule",
    "rules",
    "script",
    "search",
    "service",
    "sleep",
    "sort",
    "split",
    "string",
    "substr",
    "table",
    "time",
    "today",
    "trace",
    "trade",
    "update",
    "value",
    "values",
    "variance",
    "year",
}

IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
CALL = re.compile(r"(?<![\w.])([A-Za-z_]\w*)\s*\(")
METHOD_CALL = re.compile(r"\.\s*([A-Za-z_]\w*)\s*\(")
SERVICE_CALL = re.compile(r"callservice\s*\(\s*[\"']?([\w.-]+)", re.IGNORECASE)
FIELD_ACCESS = re.compile(r"\b[A-Za-z_]\w*\.([A-Z][A-Z0-9_]+)\b")
UPPER_TOKEN = re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b|\b[A-Z]{5,}\b")

MAX_FIELDS_PER_NAME = 3


@dataclass
class Entities:
    functions: list[str] = field(default_factory=list)
    methods: list[Method] = field(default_factory=list)
    services: list[str] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)
    fields: list[Field] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)  # rules called as user-defined functions

    def is_empty(self) -> bool:
        return not any(
            (self.functions, self.methods, self.services, self.classes, self.tables, self.fields, self.rules)
        )

    def summary(self) -> dict[str, list[str]]:
        return {
            "functions": self.functions,
            "methods": [m.id for m in self.methods],
            "services": self.services,
            "classes": self.classes,
            "tables": self.tables,
            "fields": [f"{f.class_name}.{f.name}" for f in self.fields],
            "rules": self.rules,
        }


def _add(seq: list, item) -> None:
    if item not in seq:
        seq.append(item)


def _looks_like_identifier(token: str) -> bool:
    """camelCase, PascalCase or snake_case tokens are identifiers, not prose."""
    return "_" in token or any(c.isupper() for c in token[1:])


class EntityLinker:
    def __init__(self, catalog: Catalog):
        self.catalog = catalog

    def link(self, text: str) -> Entities:
        cat = self.catalog
        ent = Entities()
        tokens = IDENT.findall(text)

        # --- classes (exact case, or case-insensitive when written like an identifier)
        for tok in tokens:
            c = cat.class_by_lower.get(tok.lower())
            if c and (tok == c.name or _looks_like_identifier(tok)):
                _add(ent.classes, c.name)

        # --- tables (UPPER_CASE tokens that are table names)
        for tok in UPPER_TOKEN.findall(text):
            if tok in cat.classes_by_table:
                _add(ent.tables, tok)
                for class_name in cat.classes_by_table[tok][:2]:
                    _add(ent.classes, class_name)

        # --- services
        for code in SERVICE_CALL.findall(text):
            if code.lower() in cat.service_by_lower:
                _add(ent.services, cat.service_by_lower[code.lower()].code)
        for tok in tokens:
            s = cat.service_by_lower.get(tok.lower())
            if s and len(tok) >= 6 and tok.lower() not in AMBIGUOUS_WORDS:
                _add(ent.services, s.code)

        # --- method calls  obj.method(
        method_names = {m.lower() for m in METHOD_CALL.findall(text)}
        method_names |= {t.lower() for t in tokens if _looks_like_identifier(t) and len(t) >= 6}
        for name in method_names:
            candidates = cat.methods_by_lower.get(name, [])
            preferred = [m for m in candidates if m.class_name in ent.classes]
            for m in (preferred or candidates)[:3]:
                _add(ent.methods, m)

        # --- function calls  foo(   and identifier-like mentions in prose
        called = {c.lower() for c in CALL.findall(text)} - DSL_KEYWORDS - {"callservice"}
        for tok in tokens:
            low = tok.lower()
            fn = cat.function_by_lower.get(low)
            if fn is None:
                continue
            explicit_call = low in called
            prose_mention = len(tok) >= 5 and (low not in AMBIGUOUS_WORDS or _looks_like_identifier(tok))
            if explicit_call or prose_mention:
                _add(ent.functions, fn.name)
        if any(s.lower() == "callservice" for s in tokens) and "callservice" in cat.function_by_lower:
            _add(ent.functions, cat.function_by_lower["callservice"].name)

        # --- rules used as user-defined functions (INTERNAL_PROCESSING): RULE_CODE(...)
        #     or mentioned by their code
        for tok in tokens:
            if "_" in tok and tok.isupper() and tok in cat.rule_by_code:
                _add(ent.rules, tok)

        # --- fields  obj.FIELD   and UPPER_CASE tokens
        field_names = list(dict.fromkeys(FIELD_ACCESS.findall(text) + UPPER_TOKEN.findall(text)))
        for name in field_names:
            candidates = cat.fields_by_name.get(name, [])
            if not candidates:
                continue
            preferred = [f for f in candidates if f.class_name in ent.classes]
            for f in (preferred or candidates)[:MAX_FIELDS_PER_NAME]:
                _add(ent.fields, f)
        return ent
