"""Generate the public, fictional sample knowledge base in ``data/sample``.

Every class, field, function, service and rule below was invented for the demo: the
data has the same *shape* as the real DataHub catalog (kept private) so the whole
application can run and be tested without any confidential material.

Usage:  python scripts/make_sample_data.py
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "sample"


def table(name, key="", primary=False):
    return {
        "name": name,
        "primary_key": key,
        "min_records": 1 if primary else 0,
        "max_records": 1 if primary else 999,
        "is_primary": primary,
    }


def fld(
    name,
    table_,
    type_,
    label,
    mandatory=False,
    unique=False,
    ref_table="",
    ref_list="",
    comment="",
):
    return {
        "name": name,
        "identifier": "",
        "table": table_,
        "label": label,
        "short_label": label,
        "comment": comment,
        "type": type_,
        "mandatory": mandatory,
        "unique": unique,
        "reference_table": ref_table,
        "reference_list": ref_list,
    }


SCHEMA = [
    {
        "name": "DhPortfolio",
        "category": "Portfolio",
        "tables": [
            table("PORTFOLIO", "PORTFOLIO_ID", True),
            table("PORTFOLIO_MANAGER", "MANAGER_ID"),
        ],
        "fields": [
            fld(
                "PORTFOLIO_ID",
                "PORTFOLIO",
                "String",
                "Portfolio identifier",
                True,
                True,
            ),
            fld("PORTFOLIO_NAME", "PORTFOLIO", "String", "Portfolio name", True),
            fld(
                "BASE_CURRENCY",
                "PORTFOLIO",
                "Integer / Reference",
                "Base currency",
                True,
                ref_list="CURRENCY",
            ),
            fld("INCEPTION_DATE", "PORTFOLIO", "Date", "Inception date"),
            fld(
                "STATUS",
                "PORTFOLIO",
                "Integer / Reference",
                "Portfolio status",
                ref_list="PORTFOLIO_STATUS",
            ),
            fld("NAV", "PORTFOLIO", "Numeric", "Last net asset value"),
            fld(
                "MANAGER_ID",
                "PORTFOLIO_MANAGER",
                "Integer / Reference",
                "Manager",
                True,
                ref_table="USER",
            ),
            fld("MANAGER_ROLE", "PORTFOLIO_MANAGER", "String", "Manager role"),
        ],
    },
    {
        "name": "DhSecurity",
        "category": "Instrument",
        "tables": [
            table("SECURITY", "SECURITY_ID", True),
            table("SECURITY_CODE", "CODE_TYPE"),
            table("SECURITY_RATING", "AGENCY"),
        ],
        "fields": [
            fld("SECURITY_ID", "SECURITY", "String", "Security identifier", True, True),
            fld("SECURITY_NAME", "SECURITY", "String", "Security name", True),
            fld(
                "ASSET_TYPE",
                "SECURITY",
                "Integer / Reference",
                "Asset type",
                True,
                ref_list="ASSET_TYPE",
            ),
            fld(
                "ISSUE_CURRENCY",
                "SECURITY",
                "Integer / Reference",
                "Issue currency",
                ref_list="CURRENCY",
            ),
            fld("MATURITY_DATE", "SECURITY", "Date", "Maturity date"),
            fld("COUPON_RATE", "SECURITY", "Numeric", "Coupon rate (%)"),
            fld(
                "ISSUER_ID",
                "SECURITY",
                "Integer / Reference",
                "Issuer",
                ref_table="COUNTERPARTY",
            ),
            fld(
                "CODE_TYPE",
                "SECURITY_CODE",
                "String",
                "Code type (ISIN, TICKER, ...)",
                True,
            ),
            fld("CODE_VALUE", "SECURITY_CODE", "String", "Code value", True),
            fld("AGENCY", "SECURITY_RATING", "String", "Rating agency", True),
            fld("RATING", "SECURITY_RATING", "String", "Rating"),
            fld("RATING_DATE", "SECURITY_RATING", "Date", "Rating date"),
        ],
    },
    {
        "name": "DhTrade",
        "category": "Transaction",
        "tables": [table("TRADE", "TRADE_ID", True), table("TRADE_FEE", "FEE_TYPE")],
        "fields": [
            fld("TRADE_ID", "TRADE", "String", "Trade identifier", True, True),
            fld(
                "PORTFOLIO_ID",
                "TRADE",
                "Integer / Reference",
                "Portfolio",
                True,
                ref_table="PORTFOLIO",
            ),
            fld(
                "SECURITY_ID",
                "TRADE",
                "Integer / Reference",
                "Security",
                True,
                ref_table="SECURITY",
            ),
            fld("TRADE_DATE", "TRADE", "Date", "Trade date", True),
            fld("SETTLEMENT_DATE", "TRADE", "Date", "Settlement date"),
            fld(
                "SIDE",
                "TRADE",
                "Integer / Reference",
                "Buy or sell",
                True,
                ref_list="TRADE_SIDE",
            ),
            fld("QUANTITY", "TRADE", "Numeric", "Quantity", True),
            fld("PRICE", "TRADE", "Numeric", "Unit price"),
            fld(
                "TRADE_STATUS",
                "TRADE",
                "Integer / Reference",
                "Trade status",
                ref_list="TRADE_STATUS",
            ),
            fld(
                "COUNTERPARTY_ID",
                "TRADE",
                "Integer / Reference",
                "Counterparty",
                ref_table="COUNTERPARTY",
            ),
            fld("FEE_TYPE", "TRADE_FEE", "String", "Fee type", True),
            fld("FEE_AMOUNT", "TRADE_FEE", "Numeric", "Fee amount"),
        ],
    },
    {
        "name": "DhCounterparty",
        "category": "Third party",
        "tables": [
            table("COUNTERPARTY", "COUNTERPARTY_ID", True),
            table("COUNTERPARTY_CODE", "CODE_TYPE"),
        ],
        "fields": [
            fld(
                "COUNTERPARTY_ID",
                "COUNTERPARTY",
                "String",
                "Counterparty identifier",
                True,
                True,
            ),
            fld("LEGAL_NAME", "COUNTERPARTY", "String", "Legal name", True),
            fld(
                "COUNTRY",
                "COUNTERPARTY",
                "Integer / Reference",
                "Country",
                ref_list="COUNTRY",
            ),
            fld("LEI", "COUNTERPARTY", "String", "Legal entity identifier", unique=True),
            fld("CODE_TYPE", "COUNTERPARTY_CODE", "String", "Code type", True),
            fld("CODE_VALUE", "COUNTERPARTY_CODE", "String", "Code value", True),
        ],
    },
    {
        "name": "DhPrice",
        "category": "Market data",
        "tables": [table("PRICE", "PRICE_ID", True)],
        "fields": [
            fld("PRICE_ID", "PRICE", "String", "Price identifier", True, True),
            fld(
                "SECURITY_ID",
                "PRICE",
                "Integer / Reference",
                "Security",
                True,
                ref_table="SECURITY",
            ),
            fld("PRICE_DATE", "PRICE", "Date", "Price date", True),
            fld(
                "PRICE_TYPE",
                "PRICE",
                "Integer / Reference",
                "Price type (CLOSE, BID, ASK)",
                True,
                ref_list="PRICE_TYPE",
            ),
            fld("PRICE_VALUE", "PRICE", "Numeric", "Price value", True),
            fld("SOURCE", "PRICE", "String", "Data provider"),
        ],
    },
    {
        "name": "DhAlert",
        "category": "Workflow",
        "tables": [table("ALERT", "ALERT_ID", True)],
        "fields": [
            fld("ALERT_ID", "ALERT", "String", "Alert identifier", True, True),
            fld("ALERT_TYPE", "ALERT", "String", "Alert type", True),
            fld("ALERT_STATUS", "ALERT", "String", "Alert status (OPEN, CLOSED)", True),
            fld("MESSAGE", "ALERT", "String", "Alert message"),
            fld("CREATED_DATE", "ALERT", "Date", "Creation date"),
            fld(
                "CREATED_BY",
                "ALERT",
                "Integer / Reference",
                "Created by",
                ref_table="USER",
            ),
        ],
    },
]


def fn(name, module, params, n, desc):
    return {
        "name": name,
        "module": module,
        "parameters": params,
        "mandatory_params": n,
        "description": desc,
    }


FUNCTIONS = [
    fn("strlen", "String", "string s", 1, "Returns the number of characters of s."),
    fn(
        "strsub",
        "String",
        "string s, int start, [int length]",
        2,
        "Returns the part of s starting at index start (0-based), optionally limited to length characters.",
    ),
    fn("strupper", "String", "string s", 1, "Returns s converted to upper case."),
    fn("strlower", "String", "string s", 1, "Returns s converted to lower case."),
    fn("strtrim", "String", "string s", 1, "Removes leading and trailing blanks."),
    fn(
        "strsearch",
        "String",
        "string s, string pattern",
        2,
        "Returns the index of the first occurrence of pattern in s, or -1.",
    ),
    fn(
        "strreplace",
        "String",
        "string s, string old, string new",
        3,
        "Replaces every occurrence of old by new in s.",
    ),
    fn(
        "startswith",
        "String",
        "string s, string prefix",
        2,
        "Returns 1 when s starts with prefix, 0 otherwise.",
    ),
    fn("date", "Date", "", 0, "Returns the current date as yyyyMMdd."),
    fn("now", "Date", "", 0, "Returns the current time as HHmmss."),
    fn(
        "dateadd",
        "Date",
        "string date, int days",
        2,
        "Adds a number of calendar days to a yyyyMMdd date.",
    ),
    fn(
        "datediff",
        "Date",
        "string date1, string date2",
        2,
        "Returns the number of days between two dates.",
    ),
    fn(
        "isbusinessday",
        "Date",
        "string date, [string calendar]",
        1,
        "Returns 1 when the date is a business day of the calendar.",
    ),
    fn("array", "Array", "[values...]", -1, "Creates an array with the given values."),
    fn("arraysize", "Array", "array a", 1, "Returns the number of elements of a."),
    fn("arrayadd", "Array", "array a, value v", 2, "Appends v at the end of a."),
    fn("arraycopy", "Array", "array a", 1, "Returns a deep copy of a."),
    fn(
        "round",
        "Math",
        "double x, [int decimals]",
        1,
        "Rounds x to the given number of decimals.",
    ),
    fn("abs", "Math", "double x", 1, "Absolute value of x."),
    fn(
        "getObjects",
        "Objects",
        "string className, [string condition]",
        1,
        "Loads every object of className matching the optional SQL-like condition.",
    ),
    fn(
        "getObject",
        "Objects",
        "string className, string id",
        2,
        "Loads one object from its identifier; returns an empty value when not found.",
    ),
    fn(
        "newObject",
        "Objects",
        "string className",
        1,
        "Creates a new, unsaved object of className.",
    ),
    fn(
        "saveobjects",
        "Objects",
        "object o1, [object o2, ...]",
        1,
        "Saves one or several objects; data-quality checks are applied.",
    ),
    fn(
        "deleteobjects",
        "Objects",
        "object o1, [object o2, ...]",
        1,
        "Deletes one or several objects.",
    ),
    fn(
        "actualuserid",
        "System",
        "",
        0,
        "Returns the identifier of the user running the rule.",
    ),
    fn(
        "msgtrace",
        "Logging",
        "string message",
        1,
        "Writes message in the execution log of the rule.",
    ),
    fn(
        "msgerror",
        "Logging",
        "string message",
        1,
        "Writes an error in the execution log and flags the execution as failed.",
    ),
    fn(
        "userinfo",
        "Dialogs",
        "string message",
        1,
        "Displays an information popup to the current user.",
    ),
    fn(
        "useroptions",
        "Dialogs",
        "string question, string option1, [string option2, ...]",
        2,
        "Asks the user to choose an option; returns the 0-based index of the choice.",
    ),
    fn(
        "callservice",
        "System",
        "string serviceCode, [arguments...]",
        1,
        "Runs a server service synchronously and returns its status.",
    ),
    fn(
        "putInCache",
        "System",
        "object key, object value",
        2,
        "Stores a value in the server cache.",
    ),
    fn(
        "getFromCache",
        "System",
        "object key",
        1,
        "Reads a value from the server cache.",
    ),
    fn(
        "sendmail",
        "Mail",
        "string to, string subject, string body",
        3,
        "Sends an e-mail through the configured SMTP server.",
    ),
]


def mt(class_name, name, params, n, desc):
    return {
        "name": name,
        "class_name": class_name,
        "parameters": params,
        "mandatory_params": n,
        "description": desc,
    }


METHODS = [
    mt("DhObject", "id", "", 0, "Returns the internal identifier of the object."),
    mt(
        "DhObject",
        "addComment",
        "string comment",
        1,
        "Adds a comment in the audit trail of the object.",
    ),
    mt("DhObject", "duplicate", "", 0, "Returns an unsaved copy of the object."),
    mt(
        "DhObject",
        "validate",
        "",
        0,
        "Runs the data-quality checks without saving; returns the list of errors.",
    ),
    mt(
        "DhSecurity",
        "computeAccruedInterest",
        "string date",
        1,
        "Computes the accrued interest of a bond at a date.",
    ),
    mt(
        "DhSecurity",
        "getCode",
        "string codeType",
        1,
        "Returns the code of the given type (ISIN, TICKER...).",
    ),
    mt(
        "DhSecurity",
        "getLastPrice",
        "string date, [string priceType]",
        1,
        "Returns the last known price before or at the date.",
    ),
    mt(
        "DhPortfolio",
        "computeNav",
        "string date",
        1,
        "Computes the net asset value of the portfolio at a date.",
    ),
    mt(
        "DhPortfolio",
        "getPositions",
        "string date",
        1,
        "Returns the positions (security, quantity) at a date.",
    ),
    mt(
        "DhTrade",
        "cancel",
        "string reason",
        1,
        "Cancels the trade and records the reason.",
    ),
    mt("DhAlert", "close", "[string comment]", 0, "Closes the alert."),
]

SERVICES = [
    {
        "code": "dh_valuation",
        "name": "ValuationService",
        "category": "FINANCE",
        "description": "Values the positions of one or several portfolios at a date and stores the results.",
        "arguments": "PORTFOLIO_COND (mandatory): portfolio condition\nVALUATION_DATE: yyyyMMdd, default today\nCURRENCY: reporting currency",
    },
    {
        "code": "dh_price_import",
        "name": "PriceImportService",
        "category": "STAGING",
        "description": "Imports end-of-day prices from a CSV file dropped in the import folder.",
        "arguments": "FILE (mandatory): file name\nSOURCE: provider name",
    },
    {
        "code": "dh_export_csv",
        "name": "CsvExportService",
        "category": "STAGING",
        "description": "Exports the objects of a class matching a condition to a CSV file.",
        "arguments": "CLASS (mandatory)\nCONDITION\nFIELDS: comma-separated list\nFILE (mandatory)",
    },
    {
        "code": "dh_mail_report",
        "name": "MailReportService",
        "category": "SYSTEM",
        "description": "Sends the execution report of a job to a list of recipients.",
        "arguments": "JOB_ID (mandatory)\nRECIPIENTS (mandatory)",
    },
]

LANGUAGE = [
    {
        "section": "Variables and values",
        "content": "Variables need no declaration and can hold strings, numbers or object references; dates are strings (yyyyMMdd). "
        "Assign with := or with ?= which only assigns when the variable is empty. "
        "Variable names are case sensitive, function names are not.",
    },
    {
        "section": "Base types",
        "content": 'Strings are written "..." or \'...\'. Numbers are written 12 or 12.5. The values 0 and "" are false in conditions.',
    },
    {
        "section": "Objects",
        "content": "Access a field with var.FIELD and assign it the same way. Tables with several rows keep a cursor per object; "
        'obj.TABLE[FIELD="value" and OTHER=1].FIELD selects a row by condition.',
    },
    {
        "section": "Arrays",
        "content": "Create arrays with array(); indexes start at 0; read and write elements with a[i]; "
        "arraysize(a) gives the length; arraycopy(a) makes a deep copy.",
    },
    {
        "section": "Function calls",
        "content": "Functions are called as name(arg1, arg2). Object methods are called as obj.method(arg1).",
    },
    {
        "section": "Reserved keywords",
        "content": "if, else, while, for, to, downto, do, foreach, in, return, skip, abort, try, onerror.",
    },
    {
        "section": "Expressions",
        "content": "Operators: + - * / = != < <= > >= with usual priorities; + also concatenates strings; and / or combine booleans.",
    },
    {
        "section": "Conditional execution",
        "content": "if (condition) statement; else statement; - statements can be grouped in { }. Every instruction ends with ;.",
    },
    {
        "section": "Loops",
        "content": "for (i := 0; i < n; i := i + 1) ...; for i := 1 to 10 do ...; foreach o in list do ...; "
        "while (cond) ...; do ... while (cond);",
    },
    {
        "section": "End of execution",
        "content": 'return; or return value; ends the script. skip "message"; ignores the current object. '
        'abort "message"; stops the execution with an error.',
    },
    {
        "section": "Error handling",
        "content": 'try { ... } onerror { ... } - inside onerror the variable error is available; error.isType("dqc") '
        "tests the error type (dqc, integrity, abort, script, internal, server).",
    },
    {
        "section": "Execution context",
        "content": "Available variables depend on the trigger: obj1 for single-object triggers, objects for multi-object actions, "
        "newvalue on field changes, arg1..argN and argcount for internal-process rules.",
    },
]


def rule(code, name, description, type_, trigger, scope, script):
    return {
        "code": code,
        "name": name,
        "description": description,
        "type": type_,
        "trigger": trigger,
        "scope": scope,
        "script": script,
    }


RULES = [
    rule(
        "DEMO_ALERT_DEFAULTS",
        "Alert defaults",
        "Initialises the creation fields of a new alert.",
        "Autonomous",
        "Object to be saved",
        "DhAlert",
        'obj1.CREATED_DATE ?= date();\nobj1.CREATED_BY ?= actualuserid();\nobj1.ALERT_STATUS ?= "OPEN";',
    ),
    rule(
        "DEMO_TRIM_SECURITY_CODE",
        "Normalise security codes",
        "Removes leading zeros from TICKER codes longer than 6 characters.",
        "Autonomous",
        "Object to be saved",
        "DhSecurity",
        's := obj1.SECURITY_CODE[CODE_TYPE="TICKER"].CODE_VALUE;\n'
        'if (s != "") {\n'
        '  while (startswith(s, "0") and strlen(s) > 6) {\n'
        "    s := strsub(s, 1);\n"
        "  }\n"
        '  obj1.SECURITY_CODE[CODE_TYPE="TICKER"].CODE_VALUE := s;\n'
        "}",
    ),
    rule(
        "DEMO_SETTLEMENT_DATE",
        "Default settlement date",
        "Sets the settlement date to trade date + 2 business days when empty.",
        "Autonomous",
        "Field changed: TRADE_DATE",
        "DhTrade",
        'if (obj1.SETTLEMENT_DATE = "") {\n'
        "  d := obj1.TRADE_DATE;\n"
        "  n := 0;\n"
        "  while (n < 2) {\n"
        "    d := dateadd(d, 1);\n"
        "    if (isbusinessday(d)) n := n + 1;\n"
        "  }\n"
        "  obj1.SETTLEMENT_DATE := d;\n"
        "}",
    ),
    rule(
        "DEMO_CANCEL_TRADES",
        "Cancel selected trades",
        "User action cancelling the selected trades after confirmation.",
        "Multi Object",
        "Screen button (user action)",
        "DhTrade",
        "n := arraysize(objects);\n"
        "if (n = 0) return;\n"
        'if (useroptions("Cancel " + n + " trades?", "Yes", "No") = 1) return;\n'
        "foreach t in objects do {\n"
        '  t.cancel("Cancelled by " + actualuserid());\n'
        "}\n"
        'userinfo(n + " trades cancelled");',
    ),
    rule(
        "DEMO_CHECK_PRICE",
        "Price sanity check",
        "Rejects negative prices and traces large daily moves.",
        "Autonomous",
        "Object to be saved",
        "DhPrice",
        'if (obj1.PRICE_VALUE < 0) abort "Negative price for " + obj1.SECURITY_ID;\n'
        'sec := getObject("DhSecurity", obj1.SECURITY_ID);\n'
        "last := sec.getLastPrice(dateadd(obj1.PRICE_DATE, -1));\n"
        "if (last > 0 and abs(obj1.PRICE_VALUE / last - 1) > 0.2) {\n"
        '  msgtrace("Price move > 20% on " + sec.SECURITY_NAME);\n'
        "}",
    ),
    rule(
        "DEMO_NIGHTLY_VALUATION",
        "Nightly valuation",
        "Runs the valuation service on every active portfolio.",
        "Autonomous",
        "Internal process",
        "",
        'status := callservice("dh_valuation", "PORTFOLIO_COND=STATUS=\'ACTIVE\'", "VALUATION_DATE=" + date());\n'
        'if (status != 0) msgerror("Valuation failed with status " + status);\n'
        'else msgtrace("Valuation done");',
    ),
    rule(
        "DEMO_CACHE_PORTFOLIOS",
        "Cache active portfolios",
        "Loads the active portfolios and puts their identifiers in the server cache.",
        "Autonomous",
        "Internal process",
        "",
        "ids := array();\n"
        'foreach p in getObjects("DhPortfolio", "STATUS = \'ACTIVE\'") do {\n'
        "  arrayadd(ids, p.PORTFOLIO_ID);\n"
        "}\n"
        'putInCache("ACTIVE_PORTFOLIOS", ids);\n'
        'msgtrace(arraysize(ids) + " portfolios cached");',
    ),
    rule(
        "DEMO_ROUND_FEES",
        "Round trade fees",
        "Rounds every fee amount of the trade to 2 decimals.",
        "Autonomous",
        "Object to be saved",
        "DhTrade",
        "foreach obj1.TRADE_FEE do {\n  obj1.FEE_AMOUNT := round(obj1.FEE_AMOUNT, 2);\n}",
    ),
    rule(
        "DEMO_DIVIDE_100",
        "Divide by 100",
        "Internal function returning its first argument divided by 100.",
        "Multi Object",
        "Internal process (call name DEMO_DIVIDE_100)",
        "",
        "return arg1 / 100;",
    ),
    rule(
        "DEMO_SAFE_SAVE",
        "Save with error handling",
        "Saves an object and turns data-quality errors into an alert.",
        "Autonomous",
        "Internal process",
        "",
        "try {\n"
        "  saveobjects(arg1);\n"
        "}\n"
        "onerror {\n"
        '  if (error.isType("dqc")) {\n'
        '    a := newObject("DhAlert");\n'
        '    a.ALERT_TYPE := "DQC";\n'
        '    a.MESSAGE := "Save rejected for " + arg1.id();\n'
        "    saveobjects(a);\n"
        "  }\n"
        "  else abort error;\n"
        "}",
    ),
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    files = {
        "schema.json": SCHEMA,
        "functions.json": FUNCTIONS,
        "methods.json": METHODS,
        "services.json": SERVICES,
        "language.json": LANGUAGE,
        "rules.json": RULES,
    }
    for name, payload in files.items():
        (OUT / name).write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Sample knowledge base written to {OUT}")


if __name__ == "__main__":
    main()
