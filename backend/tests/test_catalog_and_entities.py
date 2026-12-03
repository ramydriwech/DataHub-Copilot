from datahub_copilot.entities import EntityLinker

SCRIPT = """
if (obj1.SECURITY_CODE[CODE_TYPE="TICKER"].CODE_VALUE != "") {
  s := obj1.SECURITY_CODE[CODE_TYPE="TICKER"].CODE_VALUE;
  while (startswith(s, "0") and strlen(s) > 6) { s := strsub(s, 1); }
  sec := getObject("DhSecurity", s);
  last := sec.getLastPrice(date());
  status := callservice("dh_valuation", "PORTFOLIO_COND=1");
  saveobjects(obj1);
}
"""


def test_catalog_loads_sample(catalog):
    stats = catalog.stats()
    assert stats["classes"] == 6
    assert stats["functions"] > 20
    assert stats["rules"] == 10
    assert catalog.fingerprint


def test_lookup_tables(catalog):
    assert catalog.function_by_lower["getobjects"].name == "getObjects"
    assert {m.class_name for m in catalog.methods_by_lower["getlastprice"]} == {"DhSecurity"}
    assert "DhSecurity" in catalog.classes_by_table["SECURITY_CODE"]


def test_entities_in_dsl_script(catalog):
    ent = EntityLinker(catalog).link(SCRIPT)
    assert {"startswith", "strlen", "strsub", "getObject", "date", "saveobjects"} <= set(ent.functions)
    assert "if" not in ent.functions and "while" not in ent.functions
    assert [m.id for m in ent.methods] == ["DhSecurity.getLastPrice"]
    assert ent.services == ["dh_valuation"]
    assert "DhSecurity" in ent.classes
    field_names = {f.name for f in ent.fields}
    assert {"CODE_TYPE", "CODE_VALUE"} <= field_names


def test_entities_in_plain_question(catalog):
    ent = EntityLinker(catalog).link("How do I use getObjects to load every DhPortfolio and put it in cache?")
    assert "getObjects" in ent.functions
    assert "DhPortfolio" in ent.classes


def test_common_words_are_not_linked_without_call(catalog):
    # "date" and "array" are function names but also plain English words.
    ent = EntityLinker(catalog).link("what is the date format of an array of trades")
    assert "date" not in ent.functions
    assert "array" not in ent.functions
