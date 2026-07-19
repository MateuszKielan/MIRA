"""Mira — a localhost UI for authoring and running XPML mappings.

XPML (XML -> RDF mapping language) is the YAML-based language for converting
A2A XML records into PiCo RDF. This Flask app serves a Monaco-based editor for
it and runs mappings against A2A XML, returning the resulting RDF. The
conversion pipeline is bundled (see ``pipeline/``), so Mira is self-contained.

Run with:

    python app.py            # serves http://127.0.0.1:5000
"""

from __future__ import annotations

import traceback
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from xpml_runner import run_mapping

BASE_DIR = Path(__file__).resolve().parent
EXAMPLES_DIR = BASE_DIR / "examples"

# rdflib serialization formats we expose in the UI.
SUPPORTED_FORMATS = {"turtle", "nt", "xml", "json-ld"}

app = Flask(__name__)


def _read_example(name: str) -> str:
    path = EXAMPLES_DIR / name
    return path.read_text(encoding="utf-8") if path.exists() else ""


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/example")
def example():
    """Serve the starter mapping + sample XML used to seed the editors."""
    return jsonify(
        {
            "mapping": _read_example("mapping.yaml"),
            "xml": _read_example("sample.xml"),
        }
    )


@app.route("/api/run", methods=["POST"])
def run():
    data = request.get_json(silent=True) or {}
    mapping_text = data.get("mapping", "")
    xml_text = data.get("xml", "")
    set_name = (data.get("set_name") or "dataset").strip() or "dataset"
    out_format = data.get("format", "turtle")

    if out_format not in SUPPORTED_FORMATS:
        out_format = "turtle"

    if not mapping_text.strip():
        return jsonify({"ok": False, "error": "The mapping is empty."}), 400
    if not xml_text.strip():
        return jsonify({"ok": False, "error": "The input XML is empty."}), 400

    try:
        output = run_mapping(mapping_text, xml_text, set_name, out_format)
        return jsonify({"ok": True, "output": output, "format": out_format})
    except Exception as exc:  # noqa: BLE001 - report any conversion failure
        return jsonify(
            {"ok": False, "error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()}
        ), 422


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
