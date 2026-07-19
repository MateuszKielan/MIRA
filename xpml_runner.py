"""Bridge between the Mira UI and the (vendored) XPML conversion pipeline.

The UI hands us two blobs of text — an XPML mapping and an A2A (OAI-PMH) XML
document — and expects RDF back. This module owns the messy parts:

  * giving the parser a real on-disk working directory so that modular
    references inside the mapping (``namespaces.yaml``, ``genders.yaml`` …)
    resolve relative to the mapping file, and
  * driving the load -> build-tree -> convert pipeline.

The conversion code lives in the bundled ``pipeline/`` package, so Mira is
self-contained — there is no external checkout to point at. ``pipeline/`` keeps
the upstream a2aToPico module layout (top-level ``core``/``convert``/``parser``
plus a ``util`` package), so we put it on ``sys.path`` and import by name.

This module deliberately keeps zero Flask/HTTP knowledge so it can be exercised
from a plain Python REPL or a test.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PIPELINE_DIR = BASE_DIR / "pipeline"

# Sidecar yaml modules (namespaces, lookups …) copied next to the user's
# mapping so its modular references resolve.
_MODULES_DIR = BASE_DIR / "examples" / "modules"

# Make the vendored pipeline importable by its original module names.
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))


def _build_working_dir(mapping_text: str, sidecar_dir: Path) -> tuple[Path, Path]:
    """Create an isolated dir holding the mapping + its sidecar yaml modules.

    Returns ``(working_dir, mapping_path)``. The caller is responsible for
    cleaning up ``working_dir``.
    """
    work_dir = Path(tempfile.mkdtemp(prefix="mira_xpml_"))

    if sidecar_dir.exists():
        for sidecar in sidecar_dir.glob("*.y*ml"):
            shutil.copy(sidecar, work_dir / sidecar.name)

    mapping_path = work_dir / "mapping.yaml"
    mapping_path.write_text(mapping_text, encoding="utf-8")
    return work_dir, mapping_path


def run_mapping(
    mapping_text: str,
    xml_text: str,
    set_name: str = "dataset",
    out_format: str = "turtle",
    sidecar_dir: Path | None = None,
) -> str:
    """Run a single XPML mapping against one A2A XML document.

    :param mapping_text: the XPML mapping source (what the editor holds).
    :param xml_text: an OAI-PMH / A2A XML document.
    :param set_name: archival set label used while building the tree.
    :param out_format: rdflib serialization format (turtle, nt, xml, json-ld).
    :param sidecar_dir: dir whose ``*.yaml`` files are copied next to the
        mapping so modular references resolve. Defaults to ``examples/modules``.
    :return: the serialized RDF graph as a string.
    """
    from core import Cache, build_tree, convert_to_pico, extract_records
    from parser import load_mapping

    work_dir, mapping_path = _build_working_dir(
        mapping_text, sidecar_dir or _MODULES_DIR
    )

    try:
        mapping = load_mapping(str(mapping_path))

        response = Cache(xml_text)
        records, _ns, _token = extract_records(response)
        tree = build_tree(records, set_name)
        graph = convert_to_pico(tree, set_name, mapping)

        return graph.serialize(format=out_format)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
