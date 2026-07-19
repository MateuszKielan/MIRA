# Mira

A localhost web UI for authoring and running **XPML** — the YAML-based
*XML → RDF mapping language* (as implemented in
[a2aToPico](https://github.com/MateuszKielan/a2aToPico)).

Mira is **self-contained**: the conversion pipeline is bundled under
`pipeline/`, so there is nothing external to point it at — just install the
dependencies and run.

Mira gives you three [Monaco](https://microsoft.github.io/monaco-editor/)
editors side by side:

* **mapping.xpml** — your XPML mapping, with custom syntax highlighting and
  autocomplete for the language's sections, attributes and selectors.
* **input.xml** — an A2A (OAI-PMH) XML document to convert.
* **output** — the resulting RDF (Turtle / N-Triples / RDF-XML / JSON-LD),
  read-only.

Press **▶ Run** (or `Ctrl/Cmd+Enter`) to convert the XML through your mapping
and see the RDF.

## Layout

```
Mira/
├── app.py                 # Flask server + JSON API (/api/run, /api/example)
├── xpml_runner.py         # drives the bundled pipeline
├── requirements.txt
├── pipeline/              # bundled XPML conversion pipeline (vendored)
│   ├── core.py            # XML fetch/parse + tree building
│   ├── convert.py         # tree -> RDF via the mapping
│   ├── parser.py          # XPML -> Mapping objects
│   └── util/              # models + helpers
├── examples/
│   ├── mapping.yaml       # starter XPML mapping
│   ├── sample.xml         # sample A2A records
│   └── modules/           # sidecar modules referenced by the mapping
│       ├── namespaces.yaml
│       ├── genders.yaml
│       ├── roles.yaml
│       └── gender_from_role.yaml
├── templates/
│   └── index.html
└── static/
    ├── css/style.css
    └── js/
        ├── xpml-language.js   # Monaco language def for XPML (+ Turtle)
        └── app.js             # editor bootstrap + Run wiring
```

## Running

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Then open <http://127.0.0.1:5000>. The editors seed themselves with the
example mapping and sample XML, so you can hit **Run** immediately.

## How a run works

1. The browser POSTs the mapping text + XML text to `/api/run`.
2. `xpml_runner` writes the mapping into a temp working dir alongside the
   sidecar modules from `examples/modules/` (`namespaces.yaml`, `genders.yaml`,
   `roles.yaml`, …) so modular references resolve, then calls `load_mapping`.
3. The XML is parsed (`extract_records` → `build_tree`) and converted
   (`convert_to_pico`).
4. The serialized RDF graph comes back and is shown in the output editor.
