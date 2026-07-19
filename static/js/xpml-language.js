/*
 * Monaco language support for XPML (the XML -> RDF mapping language).
 *
 * XPML is YAML on disk, so the tokenizer is YAML-shaped, but we give first
 * class highlighting to the language's reserved structure: the four top-level
 * sections, entity/property attributes, selector values, and the {placeholder}
 * / prefix:local term syntax used in URI templates and predicates.
 *
 * Keyword sets are kept in sync with a2aToPico/parser.py + util/models.py.
 */
(function () {
  // Top-level sections (parser.RESERVED_KEYS).
  const SECTIONS = ["namespaces", "entities", "rules", "lookups"];

  // Entity- and property-level attribute keys (models.EntityMapping /
  // PropertyMapping) plus rule clause keys (StructuredRule / SparqlRule).
  const ATTRIBUTES = [
    "selector", "source_tag", "source_attr", "predicate", "object_type",
    "datatype", "components", "lookup", "via", "match_key",
    "uri_template", "subject_template", "rdf_type", "link_to", "target",
    "properties", "description", "match", "where", "emit", "sparql",
    "var", "type", "distinct", "s", "p", "o",
  ];

  // Enumerated values that the parser interprets specially.
  const VALUES = ["data", "child", "attribute", "related", "Literal", "Resource"];

  function register(monaco) {
    if (monaco.languages.getLanguages().some((l) => l.id === "xpml")) return;

    monaco.languages.register({ id: "xpml" });

    monaco.languages.setMonarchTokensProvider("xpml", {
      sections: SECTIONS,
      attributes: ATTRIBUTES,
      values: VALUES,
      tokenizer: {
        root: [
          [/#.*$/, "comment"],

          // list item dash
          [/^\s*-\s/, "delimiter"],

          // key:  — classify the key against our keyword sets
          [/([A-Za-z_][\w-]*)(\s*)(:)/, [
            {
              cases: {
                "@sections": "keyword.section",
                "@attributes": "keyword.attribute",
                "@default": "type.identifier",
              },
            },
            "white",
            "delimiter",
          ]],

          { include: "@value" },
        ],

        value: [
          [/#.*$/, "comment"],
          // {placeholder} inside templates
          [/\{[^}]*\}/, "variable.template"],
          // prefix:local term (e.g. picom:PersonObservation, xsd:string)
          [/[A-Za-z_][\w-]*:[A-Za-z_][\w./#-]*/, "type.term"],
          // full IRIs
          [/https?:\/\/[^\s"']+/, "string.link"],
          // quoted strings
          [/"/, { token: "string.quote", next: "@dqstring" }],
          [/'/, { token: "string.quote", next: "@sqstring" }],
          // enumerated values / booleans / numbers
          [/\b(true|false|null|True|False|None)\b/, "constant"],
          [/\b\d+(\.\d+)?\b/, "number"],
          [/[A-Za-z_][\w-]*/, {
            cases: { "@values": "constant.enum", "@default": "identifier" },
          }],
          [/\|/, "operator"],
        ],

        dqstring: [
          [/\{[^}]*\}/, "variable.template"],
          [/[^"{]+/, "string"],
          [/"/, { token: "string.quote", next: "@pop" }],
        ],
        sqstring: [
          [/\{[^}]*\}/, "variable.template"],
          [/[^'{]+/, "string"],
          [/'/, { token: "string.quote", next: "@pop" }],
        ],
      },
    });

    monaco.languages.setLanguageConfiguration("xpml", {
      comments: { lineComment: "#" },
      brackets: [["{", "}"], ["[", "]"]],
      autoClosingPairs: [
        { open: "{", close: "}" },
        { open: "[", close: "]" },
        { open: '"', close: '"' },
        { open: "'", close: "'" },
      ],
    });

    // Autocomplete for keys and selector values.
    monaco.languages.registerCompletionItemProvider("xpml", {
      provideCompletionItems: function (model, position) {
        const word = model.getWordUntilPosition(position);
        const range = {
          startLineNumber: position.lineNumber,
          endLineNumber: position.lineNumber,
          startColumn: word.startColumn,
          endColumn: word.endColumn,
        };
        const Kind = monaco.languages.CompletionItemKind;
        const mk = (label, kind, insert) => ({
          label,
          kind,
          insertText: insert || label,
          range,
        });
        const suggestions = [
          ...SECTIONS.map((s) => mk(s, Kind.Module, s + ":\n  ")),
          ...ATTRIBUTES.map((a) => mk(a, Kind.Property, a + ": ")),
          ...VALUES.map((v) => mk(v, Kind.EnumMember)),
        ];
        return { suggestions };
      },
    });

    // A custom dark theme that lights up XPML's structure.
    monaco.editor.defineTheme("mira-dark", {
      base: "vs-dark",
      inherit: true,
      rules: [
        { token: "keyword.section", foreground: "C586C0", fontStyle: "bold" },
        { token: "keyword.attribute", foreground: "9CDCFE" },
        { token: "type.identifier", foreground: "4EC9B0" },
        { token: "type.term", foreground: "4FC1FF" },
        { token: "variable.template", foreground: "DCDCAA", fontStyle: "italic" },
        { token: "constant.enum", foreground: "CE9178" },
        { token: "string.link", foreground: "608B4E" },
        { token: "comment", foreground: "6A9955", fontStyle: "italic" },
      ],
      colors: {},
    });

    registerTurtle(monaco);
  }

  // Lightweight Turtle/N-Triples highlighting for the read-only output pane.
  function registerTurtle(monaco) {
    if (monaco.languages.getLanguages().some((l) => l.id === "turtle")) return;
    monaco.languages.register({ id: "turtle" });
    monaco.languages.setMonarchTokensProvider("turtle", {
      tokenizer: {
        root: [
          [/#.*$/, "comment"],
          [/@?(prefix|base)\b/, "keyword"],
          [/<[^>]*>/, "string.link"],
          [/"""/, { token: "string.quote", next: "@tripleString" }],
          [/"/, { token: "string.quote", next: "@string" }],
          [/\^\^/, "operator"],
          [/[A-Za-z_][\w-]*:[A-Za-z_][\w./#-]*/, "type.term"],
          [/[A-Za-z_][\w-]*:/, "type.term"],
          [/\b(a)\b/, "keyword"],
          [/[.;,]/, "delimiter"],
        ],
        string: [
          [/[^"]+/, "string"],
          [/"/, { token: "string.quote", next: "@pop" }],
        ],
        tripleString: [
          [/[^"]+/, "string"],
          [/"""/, { token: "string.quote", next: "@pop" }],
          [/"/, "string"],
        ],
      },
    });
  }

  window.XPML = { register };
})();
