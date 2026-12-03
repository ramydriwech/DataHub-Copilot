import hljs from "highlight.js/lib/core";
import type { LanguageFn } from "highlight.js";

/** highlight.js grammar for the DataHub business-rule language. */
const dsl: LanguageFn = (h) => ({
  name: "DataHub DSL",
  aliases: ["dsl", "br", "datahub"],
  case_insensitive: false,
  keywords: {
    keyword: "if else while until for to downto in do foreach return skip abort try onerror and or",
    built_in: "obj obj1 obj2 objects objectset master_object newvalue args argcount error",
    literal: "true false null",
  },
  contains: [
    h.C_LINE_COMMENT_MODE,
    h.C_BLOCK_COMMENT_MODE,
    h.QUOTE_STRING_MODE,
    h.APOS_STRING_MODE,
    h.C_NUMBER_MODE,
    { className: "variable", begin: /\barg\d+\b/ },
    { className: "title.function", begin: /\b[A-Za-z_]\w*(?=\s*\()/ },
    { className: "attr", begin: /\.[A-Z][A-Z0-9_]+\b/ },
    { className: "operator", begin: /:=|\?=|!=|<=|>=/ },
  ],
});

let registered = false;

export function highlight(code: string, language?: string): string {
  if (!registered) {
    hljs.registerLanguage("dsl", dsl);
    registered = true;
  }
  const lang = language && hljs.getLanguage(language) ? language : "dsl";
  return hljs.highlight(code, { language: lang, ignoreIllegals: true }).value;
}
