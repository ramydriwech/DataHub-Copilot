"""Recover the knowledge-base sources from the outputs of the original Colab notebooks.

During the internship the raw exports (XML / CSV / JSON) of NeoXam DataHub were only
available inside Colab sessions. Their parsed content, however, was printed in the
notebook outputs. This script reads those outputs and rebuilds clean, normalised JSON
files in the DataHub Copilot catalog format (see ``backend/datahub_copilot/catalog.py``).

The produced files contain proprietary data and are written to ``private/data``,
which is git-ignored. Never commit them.

Usage:
    python scripts/recover_private_data.py [--notebooks private/original/notebooks]
                                           [--out private/data]
"""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _cell_output(nb: dict, source_marker: str) -> str:
    """Return the concatenated text output of the first code cell whose source contains marker."""
    for cell in nb["cells"]:
        if cell["cell_type"] != "code" or source_marker not in "".join(cell["source"]):
            continue
        chunks = []
        for out in cell.get("outputs", []):
            if "text" in out:
                chunks.append("".join(out["text"]))
            elif "text/plain" in out.get("data", {}):
                chunks.append("".join(out["data"]["text/plain"]))
        text = "".join(chunks)
        if text.strip():
            return text
    raise LookupError(f"No cell with output found for marker: {source_marker!r}")


def _literal_after_header(text: str) -> Any:
    """Parse a Python literal printed after a one-line '[*] ...' header."""
    body = text.split("\n", 1)[1] if text.lstrip().startswith("[*]") else text
    return ast.literal_eval(body.strip())


def _grouped_lines(text: str) -> dict[str, list]:
    """Parse lines printed as ``print(key, list_literal)``."""
    groups: dict[str, list] = {}
    for line in text.splitlines():
        if " [" not in line:
            continue
        key, literal = line.split(" [", 1)
        groups[key.strip()] = ast.literal_eval("[" + literal)
    return groups


def _clean(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\\r\\n", "\n").replace("\\n", "\n").replace("\r\n", "\n")
    return text.strip()


def _clean_code(value: Any) -> str:
    """Normalise line endings only: escape sequences such as "\\n" are part of the DSL source."""
    return str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def _int(value: Any) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def build_schema(tables: dict, fields: dict) -> list[dict]:
    classes = []
    for class_name, info in fields.items():
        table_info = tables.get(class_name, {})
        table_list = []
        primary = table_info.get("primary_table")
        if primary:
            table_list.append({**primary, "is_primary": True})
        for child in table_info.get("child_tables", []):
            table_list.append({**child, "is_primary": False})
        classes.append(
            {
                "name": class_name,
                "category": _clean(info.get("category")),
                "tables": [
                    {
                        "name": t["table_name"],
                        "primary_key": t.get("primary_key", ""),
                        "min_records": _int(t.get("min_records")),
                        "max_records": _int(t.get("max_records")),
                        "is_primary": t["is_primary"],
                    }
                    for t in table_list
                ],
                "fields": [
                    {
                        "name": f["field_name"],
                        "identifier": f.get("field_identifier", ""),
                        "table": f.get("table", ""),
                        "label": _clean(f.get("long_name")),
                        "short_label": _clean(f.get("short_name")),
                        "comment": _clean(f.get("comment")),
                        "type": f.get("type", ""),
                        "mandatory": str(f.get("mandatory", "")).lower() in {"true", "yes", "1"},
                        "unique": str(f.get("unique", "")).lower() in {"true", "yes", "1"},
                        "reference_table": f.get("reference_table", ""),
                        "reference_list": f.get("reference_list", ""),
                    }
                    for f in info["fields"]
                ],
            }
        )
    return classes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--notebooks", type=Path, default=ROOT / "private/original/notebooks")
    parser.add_argument("--out", type=Path, default=ROOT / "private/data")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    loader = json.loads((args.notebooks / "schema_loader.ipynb").read_text(encoding="utf-8"))

    tables = _literal_after_header(_cell_output(loader, "class_table_data = parse_tables("))
    fields = _literal_after_header(_cell_output(loader, "class_field_data = parse_fields("))
    schema = build_schema(tables, fields)

    services_by_cat = _literal_after_header(
        _cell_output(loader, "service_data = parse_services(SERVICES_JSON)")
    )
    services = [
        {
            "code": s["service_code"],
            "name": s["service_name"],
            "category": category,
            "description": _clean(s["description"]),
            "arguments": _clean(s["args"]) if str(s["args"]).strip().lower() != "none" else "",
        }
        for category, items in services_by_cat.items()
        for s in items
    ]

    functions_by_module = _grouped_lines(_cell_output(loader, 'mapping = parse_functions("br 2.csv")'))
    functions = [
        {
            "name": f["name"].strip(),
            "module": module,
            "parameters": _clean(f["parameters"]) if f["parameters"] != "null" else "",
            "mandatory_params": _int(f["nb_mandatory_parameters"]),
            "description": _clean(f["label"]),
        }
        for module, items in functions_by_module.items()
        if module != "LanguageContext"
        for f in items
        if f.get("name")
    ]

    methods_by_class = _literal_after_header(_cell_output(loader, "method_data = parse_methods(METHODS_CSV)"))
    methods = [
        {
            "name": m["name"].strip(),
            "class_name": class_name,
            "parameters": _clean(m["parameters"]),
            "mandatory_params": _int(m["nb_mandatory_parameters"]),
            "description": _clean(m["label"]),
        }
        for class_name, items in methods_by_class.items()
        for m in items
        if m.get("name")
    ]

    language_groups = _grouped_lines(_cell_output(loader, 'mapping = parse_language("LanguageContext.csv")'))
    language = [
        {
            "section": _clean(e["name"]).lstrip("- ").strip(),
            # The CSV export turned every '"' into '\"' or a lone '\': restore them.
            "content": _clean(e["label"]).replace('\\"', '"').replace("\\", '"').strip('"'),
        }
        for e in language_groups.get("LanguageContext", [])
    ]

    raw_rules = ast.literal_eval(_cell_output(loader, 'mapping = parse_BR("RulesNEW.json")').strip())
    rules = [
        {
            "code": r.get("code", ""),
            "name": _clean(r.get("name")).lstrip("* ").strip(),
            "description": _clean(r.get("description")),
            "type": r.get("type", ""),
            "trigger": _clean(r.get("trigger")),
            "scope": _clean(r.get("scopeClass")),
            "script": _clean_code(r.get("script")),
        }
        for r in raw_rules
        if _clean_code(r.get("script"))
    ]

    outputs = {
        "schema.json": schema,
        "services.json": services,
        "functions.json": functions,
        "methods.json": methods,
        "language.json": language,
        "rules.json": rules,
    }
    for name, payload in outputs.items():
        (args.out / name).write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")

    n_fields = sum(len(c["fields"]) for c in schema)
    print(f"schema    : {len(schema)} classes, {n_fields} fields")
    print(f"services  : {len(services)}")
    print(f"functions : {len(functions)}")
    print(f"methods   : {len(methods)}")
    print(f"language  : {len(language)} sections")
    print(f"rules     : {len(rules)}")
    print(f"-> written to {args.out}")


if __name__ == "__main__":
    main()
