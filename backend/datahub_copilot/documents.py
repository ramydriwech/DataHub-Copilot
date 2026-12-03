"""Turn catalog entries into retrievable documents and render them as LLM context.

Each document has two textual views:

* ``embed_text`` - a descriptive sentence used to compute its embedding;
* ``render()``   - a compact Markdown snippet injected in the prompt.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .catalog import (
    Catalog,
    DataClass,
    Field,
    Function,
    LanguageSection,
    Method,
    Rule,
    Service,
)

Kind = Literal["class", "field", "function", "method", "service", "language", "rule"]

#: Vector-store collection of each document kind.
COLLECTION_OF: dict[str, str] = {
    "class": "schema",
    "field": "schema",
    "function": "functions",
    "method": "methods",
    "service": "services",
    "language": "language",
    "rule": "rules",
}
COLLECTIONS = ("schema", "functions", "methods", "services", "language", "rules")


def _cut(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


@dataclass(frozen=True)
class Document:
    id: str
    kind: Kind
    title: str
    embed_text: str
    obj: object

    @property
    def collection(self) -> str:
        return COLLECTION_OF[self.kind]


# --------------------------------------------------------------------------- builders
def class_doc(c: DataClass) -> Document:
    tables = ", ".join(
        f"{t.name}{' (primary, key ' + t.primary_key + ')' if t.is_primary and t.primary_key else ''}"
        for t in c.tables
    )
    text = f"Class {c.name}" + (f" (category {c.category})" if c.category else "") + f". Tables: {tables}."
    return Document(f"class:{c.name}", "class", c.name, text, c)


def field_doc(f: Field) -> Document:
    parts = [f"Field {f.name} of class {f.class_name}, table {f.table}."]
    if f.label:
        parts.append(f"{f.label}.")
    if f.short_label and f.short_label.lower() != f.label.lower():
        parts.append(f"Short name: {f.short_label}.")
    if f.type:
        parts.append(f"Type: {f.type}.")
    if f.comment:
        parts.append(f.comment)
    if f.reference_table:
        parts.append(f"References table {f.reference_table}.")
    if f.reference_list:
        parts.append(f"Values from list {f.reference_list}.")
    if f.mandatory:
        parts.append("Mandatory.")
    return Document(f"field:{f.id}", "field", f"{f.class_name}.{f.name}", " ".join(parts), f)


def function_doc(fn: Function) -> Document:
    text = f"Function {fn.name}({fn.parameters})" + (f" in module {fn.module}" if fn.module else "")
    text += f": {fn.description}"
    return Document(f"function:{fn.name}", "function", fn.name, text, fn)


def method_doc(m: Method) -> Document:
    text = f"Method {m.class_name}.{m.name}({m.parameters}): {m.description}"
    return Document(f"method:{m.id}", "method", m.id, text, m)


def service_doc(s: Service) -> Document:
    text = f"Service {s.code} ({s.name}), category {s.category}: {_cut(s.description, 1500)}"
    return Document(f"service:{s.code}", "service", s.code, text, s)


def language_doc(i: int, s: LanguageSection) -> Document:
    return Document(f"language:{i}", "language", s.section, f"{s.section}: {s.content}", s)


def rule_doc(i: int, r: Rule) -> Document:
    header = f"Business rule '{r.name}' ({r.type}; trigger: {r.trigger}; scope: {r.scope})."
    text = f"{header} {r.description}\nScript:\n{_cut(r.script, 800)}"
    return Document(f"rule:{r.code or i}", "rule", r.name or r.code, text, r)


def build_documents(catalog: Catalog) -> dict[str, Document]:
    docs: list[Document] = []
    for c in catalog.classes:
        docs.append(class_doc(c))
        docs.extend(field_doc(f) for f in c.fields)
    docs.extend(function_doc(f) for f in catalog.functions)
    docs.extend(method_doc(m) for m in catalog.methods)
    docs.extend(service_doc(s) for s in catalog.services)
    docs.extend(language_doc(i, s) for i, s in enumerate(catalog.language))
    docs.extend(rule_doc(i, r) for i, r in enumerate(catalog.rules))
    # Ids must be unique: keep the first occurrence.
    unique: dict[str, Document] = {}
    for d in docs:
        unique.setdefault(d.id, d)
    return unique


# --------------------------------------------------------------------------- rendering
def render_function(fn: Function) -> str:
    extra = []
    if fn.module:
        extra.append(fn.module)
    if fn.mandatory_params is not None and fn.mandatory_params >= 0:
        extra.append(f"{fn.mandatory_params} mandatory arg(s)")
    suffix = f" _[{', '.join(extra)}]_" if extra else ""
    return f"- `{fn.name}({fn.parameters})` — {_cut(fn.description, 300)}{suffix}"


def render_method(m: Method) -> str:
    return f"- `{m.class_name}.{m.name}({m.parameters})` — {_cut(m.description, 300)}"


def render_service(s: Service) -> str:
    out = f"- **{s.code}** ({s.name}, {s.category}): {_cut(s.description, 700)}"
    if s.arguments:
        out += f"\n  Arguments: {_cut(s.arguments, 300)}"
    return out


def render_language(s: LanguageSection) -> str:
    return f"**{s.section}** — {_cut(s.content, 900)}"


def render_rule(r: Rule) -> str:
    meta = "; ".join(x for x in (r.type, r.trigger, r.scope) if x)
    desc = f"\n{_cut(r.description, 300)}" if r.description else ""
    return f"Rule **{r.name}** ({meta}){desc}\n```\n{_cut(r.script, 1200)}\n```"


def render_field(f: Field) -> str:
    flags = [x for x, on in (("mandatory", f.mandatory), ("unique", f.unique)) if on]
    if f.reference_table:
        flags.append(f"→ {f.reference_table}")
    if f.reference_list:
        flags.append(f"list {f.reference_list}")
    flag_text = f" [{', '.join(flags)}]" if flags else ""
    return f"    - `{f.name}` ({f.type or '?'}) — {f.label or f.short_label}{flag_text}"


def render_schema(classes: dict[str, DataClass], fields: list[Field]) -> str:
    """Group fields by class and table; classes without selected fields show their tables."""
    by_class: dict[str, dict[str, list[Field]]] = {}
    for name in classes:
        by_class.setdefault(name, {})
    for f in fields:
        by_class.setdefault(f.class_name, {}).setdefault(f.table, []).append(f)

    lines = []
    for class_name, tables in by_class.items():
        c = classes.get(class_name)
        header = f"- Class `{class_name}`"
        if c is not None:
            primary = c.primary_table
            if primary is not None:
                header += f" — primary table `{primary.name}`"
                if primary.primary_key:
                    header += f" (key `{primary.primary_key}`)"
            others = [t.name for t in c.tables if not t.is_primary]
            if others and not tables:
                header += f"; child tables: {', '.join(others[:12])}{'…' if len(others) > 12 else ''}"
        lines.append(header)
        for table, table_fields in tables.items():
            lines.append(f"  - Table `{table}`")
            lines.extend(render_field(f) for f in table_fields)
    return "\n".join(lines)


def render_document(doc: Document) -> str:
    obj = doc.obj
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
        return render_field(obj)
    if isinstance(obj, DataClass):
        return render_schema({obj.name: obj}, [])
    raise TypeError(f"Unsupported document object: {type(obj)!r}")
