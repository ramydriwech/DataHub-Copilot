# Data

`sample/` is a **fictional** knowledge base (classes `DhTrade`, `DhSecurity`, … and a few invented
rules). It has exactly the same format as the real NeoXam DataHub catalog, so the application,
the tests and the CI run without any confidential material.

Regenerate it with:

```bash
python scripts/make_sample_data.py
```

The real knowledge base (233 classes, 12k fields, 472 functions, 416 methods, 161 services,
1,660 business rules) is proprietary. It is stored in `private/data/` (git-ignored) and is used
automatically by the backend when present.

## Format

| File | Record |
|---|---|
| `schema.json` | `{name, category, tables: [{name, primary_key, min_records, max_records, is_primary}], fields: [{name, table, type, label, short_label, comment, mandatory, unique, reference_table, reference_list}]}` |
| `functions.json` | `{name, module, parameters, mandatory_params, description}` |
| `methods.json` | `{name, class_name, parameters, mandatory_params, description}` |
| `services.json` | `{code, name, category, description, arguments}` |
| `language.json` | `{section, content}` |
| `rules.json` | `{code, name, description, type, trigger, scope, script}` |
