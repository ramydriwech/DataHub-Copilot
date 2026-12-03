"""The knowledge base: DataHub schema, functions, methods, services, language docs and rules.

The catalog is loaded from a directory of JSON files (``private/data`` for the real,
confidential knowledge base, ``data/sample`` for the public fictional one). Besides the
raw records it keeps lookup tables used for *exact* entity linking, which is much more
reliable than semantic search when the user mentions an identifier verbatim.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Table:
    name: str
    primary_key: str = ""
    min_records: int | None = None
    max_records: int | None = None
    is_primary: bool = False


@dataclass(frozen=True)
class Field:
    class_name: str
    name: str
    table: str
    type: str = ""
    label: str = ""
    short_label: str = ""
    comment: str = ""
    identifier: str = ""
    mandatory: bool = False
    unique: bool = False
    reference_table: str = ""
    reference_list: str = ""

    @property
    def id(self) -> str:
        return f"{self.class_name}.{self.table}.{self.name}"


@dataclass(frozen=True)
class DataClass:
    name: str
    category: str
    tables: tuple[Table, ...]
    fields: tuple[Field, ...]

    @property
    def primary_table(self) -> Table | None:
        return next((t for t in self.tables if t.is_primary), None)


@dataclass(frozen=True)
class Function:
    name: str
    module: str = ""
    parameters: str = ""
    mandatory_params: int | None = None
    description: str = ""


@dataclass(frozen=True)
class Method:
    name: str
    class_name: str
    parameters: str = ""
    mandatory_params: int | None = None
    description: str = ""

    @property
    def id(self) -> str:
        return f"{self.class_name}.{self.name}"


@dataclass(frozen=True)
class Service:
    code: str
    name: str = ""
    category: str = ""
    description: str = ""
    arguments: str = ""


@dataclass(frozen=True)
class LanguageSection:
    section: str
    content: str


@dataclass(frozen=True)
class Rule:
    code: str
    name: str
    description: str = ""
    type: str = ""
    trigger: str = ""
    scope: str = ""
    script: str = ""


@dataclass
class Catalog:
    classes: list[DataClass]
    functions: list[Function]
    methods: list[Method]
    services: list[Service]
    language: list[LanguageSection]
    rules: list[Rule]
    fingerprint: str = ""

    # Lookup tables (built in __post_init__)
    class_by_lower: dict[str, DataClass] = field(init=False, repr=False)
    function_by_lower: dict[str, Function] = field(init=False, repr=False)
    methods_by_lower: dict[str, list[Method]] = field(init=False, repr=False)
    service_by_lower: dict[str, Service] = field(init=False, repr=False)
    fields_by_name: dict[str, list[Field]] = field(init=False, repr=False)
    field_by_id: dict[str, Field] = field(init=False, repr=False)
    classes_by_table: dict[str, list[str]] = field(init=False, repr=False)
    rule_by_code: dict[str, Rule] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.class_by_lower = {c.name.lower(): c for c in self.classes}
        self.function_by_lower = {f.name.lower(): f for f in self.functions}
        self.methods_by_lower = defaultdict(list)
        for m in self.methods:
            self.methods_by_lower[m.name.lower()].append(m)
        self.service_by_lower = {s.code.lower(): s for s in self.services}
        self.fields_by_name = defaultdict(list)
        self.field_by_id = {}
        self.classes_by_table = defaultdict(list)
        for c in self.classes:
            for t in c.tables:
                self.classes_by_table[t.name].append(c.name)
            for f in c.fields:
                self.fields_by_name[f.name].append(f)
                self.field_by_id[f.id] = f
        self.rule_by_code = {r.code: r for r in self.rules if r.code}

    # ------------------------------------------------------------------ io
    @classmethod
    def load(cls, data_dir: str | Path) -> Catalog:
        data_dir = Path(data_dir)
        if not (data_dir / "functions.json").exists():
            raise FileNotFoundError(f"No DataHub Copilot catalog found in {data_dir}")

        def read(name: str) -> list[dict]:
            path = data_dir / name
            return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

        classes = []
        for c in read("schema.json"):
            tables = tuple(Table(**t) for t in c.get("tables", []))
            fields = tuple(
                Field(
                    class_name=c["name"],
                    name=f["name"],
                    table=f.get("table", ""),
                    type=f.get("type", ""),
                    label=f.get("label", ""),
                    short_label=f.get("short_label", ""),
                    comment=f.get("comment", ""),
                    identifier=f.get("identifier", ""),
                    mandatory=bool(f.get("mandatory", False)),
                    unique=bool(f.get("unique", False)),
                    reference_table=f.get("reference_table", ""),
                    reference_list=f.get("reference_list", ""),
                )
                for f in c.get("fields", [])
            )
            classes.append(DataClass(c["name"], c.get("category", ""), tables, fields))

        digest = hashlib.sha256()
        for name in sorted(p.name for p in data_dir.glob("*.json")):
            digest.update(name.encode())
            digest.update((data_dir / name).read_bytes())

        return cls(
            classes=classes,
            functions=[Function(**f) for f in read("functions.json")],
            methods=[Method(**m) for m in read("methods.json")],
            services=[Service(**s) for s in read("services.json")],
            language=[LanguageSection(**s) for s in read("language.json")],
            rules=[Rule(**r) for r in read("rules.json")],
            fingerprint=digest.hexdigest()[:16],
        )

    # --------------------------------------------------------------- stats
    def stats(self) -> dict[str, int]:
        return {
            "classes": len(self.classes),
            "fields": len(self.field_by_id),
            "functions": len(self.functions),
            "methods": len(self.methods),
            "services": len(self.services),
            "language_sections": len(self.language),
            "rules": len(self.rules),
        }
