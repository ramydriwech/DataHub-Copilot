"""Hybrid retrieval: exact entity linking + semantic search + schema expansion.

Pipeline for one user message:

1. **Entity linking** - identifiers that exist in the catalog are fetched directly.
2. **Semantic search** - one query embedding is matched against every collection.
3. **Usage expansion** - the functions called by the example rules that will be shown are
   documented too. Business descriptions rarely *name* the helpers a rule needs
   (``getListItemId``, ``userinfo``...), so semantic search alone almost never finds them.
4. **Schema expansion** - for every table touched, mandatory fields are added
   (fixes the prototype, which compared ``Mandatory`` to ``"YES"`` while the data says ``True``).
5. **Packing** - items are ranked (exact > usage > semantic) and packed into a character budget,
   then rendered as Markdown sections for the prompt.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .catalog import Catalog, DataClass, Field, Function, LanguageSection, Method, Rule, Service
from .config import Settings
from .documents import (
    Document,
    class_doc,
    field_doc,
    function_doc,
    method_doc,
    render_function,
    render_language,
    render_method,
    render_rule,
    render_schema,
    render_service,
    rule_doc,
    service_doc,
)
from .entities import CALL, Entities, EntityLinker
from .index import VectorIndex

MAX_MANDATORY_FIELDS_PER_TABLE = 8
MAX_EXPANDED_TABLES = 3
MAX_USAGE_FUNCTIONS = 8  # functions documented because the example rules call them
RULE_BUDGET_SHARE = 0.45  # example rules may use at most this share of the context budget
PACK_ORDER = ("function", "method", "service", "schema", "rule", "language")
# Packing priority inside each kind: exact matches, then usage expansion, then the rest by score.
ORIGIN_RANK = {"exact": 0, "usage": 1, "semantic": 2, "expansion": 2}

SECTION_TITLES = {
    "schema": "Data model (classes, tables, fields)",
    "function": "Functions",
    "method": "Object methods",
    "service": "Services (callservice)",
    "language": "Language reference",
    "rule": "Similar existing business rules",
}
SECTION_ORDER = ("function", "method", "service", "schema", "language", "rule")


@dataclass
class ContextItem:
    id: str
    kind: str
    title: str
    score: float
    origin: str  # "exact" | "usage" | "semantic" | "expansion"
    obj: object = field(repr=False, default=None)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "score": round(self.score, 3),
            "origin": self.origin,
            "preview": _preview(self.obj),
        }


def _preview(obj: object) -> str:
    if isinstance(obj, Function):
        return f"{obj.name}({obj.parameters}) — {obj.description}"
    if isinstance(obj, Method):
        return f"{obj.class_name}.{obj.name}({obj.parameters}) — {obj.description}"
    if isinstance(obj, Service):
        return f"{obj.name}: {obj.description[:400]}"
    if isinstance(obj, Field):
        return f"{obj.class_name} › {obj.table} › {obj.name} ({obj.type}) — {obj.label}"
    if isinstance(obj, DataClass):
        return f"{obj.name}: " + ", ".join(t.name for t in obj.tables[:10])
    if isinstance(obj, LanguageSection):
        return obj.content[:400]
    if isinstance(obj, Rule):
        return f"{obj.type} · {obj.trigger}\n{obj.script[:400]}"
    return ""


@dataclass
class RetrievalResult:
    query: str
    entities: Entities
    items: list[ContextItem]
    context: str

    def sources(self) -> list[dict]:
        return [i.to_dict() for i in self.items]


class Retriever:
    def __init__(self, catalog: Catalog, index: VectorIndex, settings: Settings):
        self.catalog = catalog
        self.index = index
        self.settings = settings
        self.linker = EntityLinker(catalog)

    # ------------------------------------------------------------------ main
    def retrieve(self, query: str) -> RetrievalResult:
        entities = self.linker.link(query)
        items: dict[str, ContextItem] = {}

        def add(doc: Document, score: float, origin: str) -> None:
            kind = "schema" if doc.kind in ("class", "field") else doc.kind
            current = items.get(doc.id)
            if current is None or score > current.score:
                items[doc.id] = ContextItem(doc.id, kind, doc.title, score, origin, doc.obj)

        # 1. exact entities
        for name in entities.functions:
            add(function_doc(self.catalog.function_by_lower[name.lower()]), 1.0, "exact")
        for m in entities.methods:
            add(method_doc(m), 1.0, "exact")
        for code in entities.services:
            add(service_doc(self.catalog.service_by_lower[code.lower()]), 1.0, "exact")
        for class_name in entities.classes:
            add(class_doc(self.catalog.class_by_lower[class_name.lower()]), 1.0, "exact")
        for f in entities.fields:
            add(field_doc(f), 1.0, "exact")
        for code in entities.rules:
            add(rule_doc(0, self.catalog.rule_by_code[code]), 1.0, "exact")

        # 2. semantic search (one embedding, all collections)
        s = self.settings
        q = self.index.embedder.embed_query(query)
        plan = [
            ("functions", s.top_k_functions, None),
            ("methods", s.top_k_methods, None),
            ("services", s.top_k_services, None),
            ("schema", s.top_k_schema, None),
            ("language", s.top_k_language, None),
            ("rules", s.top_k_rules, None),
        ]
        for collection, k, kinds in plan:
            hits = self.index.search(collection, q, k, kinds)
            if not hits:
                continue
            best = hits[0].score
            for hit in hits:
                # Absolute floor + relative cut: keeps the head of each result list only.
                if hit.score < s.min_similarity or hit.score < best - 0.06:
                    continue
                doc = self.index.documents.get(hit.id)
                if doc is not None:
                    add(doc, hit.score, "semantic")

        # 3. usage expansion: document the functions that the shown example rules call
        counts: Counter[str] = Counter()
        for rule in self._example_rules(items.values()):
            counts.update({name.lower() for name in CALL.findall(rule.script)})
        usage = [
            self.catalog.function_by_lower[name]
            for name, _ in counts.most_common()
            if name in self.catalog.function_by_lower
        ]
        for rank, fn in enumerate(usage[:MAX_USAGE_FUNCTIONS]):
            add(function_doc(fn), 0.9 - 0.01 * rank, "usage")

        # 4. schema expansion: mandatory fields of the tables the request is really about,
        #    i.e. tables of exactly-linked fields + the table of the best semantic field hit.
        touched: list[tuple[str, str]] = []
        field_items = [it for it in items.values() if isinstance(it.obj, Field)]
        exact_fields = [it for it in field_items if it.origin == "exact"]
        semantic_fields = sorted(
            (it for it in field_items if it.origin == "semantic"), key=lambda i: -i.score
        )
        for it in exact_fields + semantic_fields[:1]:
            key = (it.obj.class_name, it.obj.table)
            if key not in touched:
                touched.append(key)
        for class_name, table in touched[:MAX_EXPANDED_TABLES]:
            c = self.catalog.class_by_lower.get(class_name.lower())
            if c is None:
                continue
            mandatory = [f for f in c.fields if f.table == table and f.mandatory]
            for f in mandatory[:MAX_MANDATORY_FIELDS_PER_TABLE]:
                doc = field_doc(f)
                if doc.id not in items:
                    add(doc, 0.5, "expansion")

        ranked = sorted(items.values(), key=_rank_key)
        kept, context = self._pack(ranked)
        return RetrievalResult(query=query, entities=entities, items=kept, context=context)

    def _example_rules(self, items) -> list[Rule]:
        """The rules that packing will keep: exact ones, then the best ones within the rule budget."""
        rule_budget = int(self.settings.context_char_budget * RULE_BUDGET_SHARE)
        rules = sorted((i for i in items if isinstance(i.obj, Rule)), key=_rank_key)
        kept, used = [], 0
        for item in rules:
            cost = len(_render_single(item)) + 1
            if item.origin == "exact" or used + cost <= rule_budget:
                kept.append(item.obj)
                used += cost
        return kept

    # --------------------------------------------------------------- packing
    def _pack(self, ranked: list[ContextItem]) -> tuple[list[ContextItem], str]:
        """Exact matches first, then the semantic/expansion items *round-robin across kinds*.

        Sorting everything by score let long, high-scoring example rules fill the whole
        budget and push function documentation out of the context; interleaving the kinds
        guarantees each family is represented, and example rules are capped.
        """
        budget = self.settings.context_char_budget
        rule_budget = int(budget * RULE_BUDGET_SHARE)
        exact = [i for i in ranked if i.origin == "exact"]
        queues = {kind: [i for i in ranked if i.origin != "exact" and i.kind == kind] for kind in PACK_ORDER}
        interleaved: list[ContextItem] = []
        for depth in range(max((len(q) for q in queues.values()), default=0)):
            interleaved.extend(q[depth] for q in queues.values() if depth < len(q))

        kept: list[ContextItem] = []
        used = rules_used = 0
        for item in exact + interleaved:
            cost = len(_render_single(item)) + 1
            if item.origin != "exact":
                if used + cost > budget:
                    continue
                if item.kind == "rule" and rules_used + cost > rule_budget:
                    continue
            elif used + cost > budget * 1.5:  # even exact matches must fit eventually
                continue
            kept.append(item)
            used += cost
            if item.kind == "rule":
                rules_used += cost
        return kept, self.render(kept)

    def render(self, items: list[ContextItem]) -> str:
        sections: list[str] = []
        for kind in SECTION_ORDER:
            group = [i for i in items if i.kind == kind]
            if not group:
                continue
            if kind == "schema":
                classes = {i.obj.name: i.obj for i in group if isinstance(i.obj, DataClass)}
                fields_ = [i.obj for i in group if isinstance(i.obj, Field)]
                body = render_schema(classes, fields_)
            else:
                body = "\n".join(_render_single(i) for i in group)
                if kind == "rule":
                    body = "\n\n".join(_render_single(i) for i in group)
            sections.append(f"### {SECTION_TITLES[kind]}\n{body}")
        return "\n\n".join(sections)


def _rank_key(item: ContextItem) -> tuple[int, float]:
    return ORIGIN_RANK[item.origin], -item.score


def _render_single(item: ContextItem) -> str:
    obj = item.obj
    if isinstance(obj, Function):
        return render_function(obj)
    if isinstance(obj, Method):
        return render_method(obj)
    if isinstance(obj, Service):
        return render_service(obj)
    if isinstance(obj, LanguageSection):
        return render_language(obj)
    if isinstance(obj, Rule):
        return render_rule(obj)
    if isinstance(obj, Field):
        return render_schema({}, [obj])
    if isinstance(obj, DataClass):
        return render_schema({obj.name: obj}, [])
    return ""
