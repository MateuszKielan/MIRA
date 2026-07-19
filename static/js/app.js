/* Mira front-end: boots three Monaco editors and wires the Run button. */
(function () {
  require.config({ paths: { vs: window.MONACO_VS } });

  let editors = {};

  require(["vs/editor/editor.main"], function () {
    window.XPML.register(monaco);

    const common = {
      theme: "mira-dark",
      automaticLayout: true,
      minimap: { enabled: false },
      fontSize: 13,
      scrollBeyondLastLine: false,
      tabSize: 2,
      renderWhitespace: "selection",
    };

    editors.mapping = monaco.editor.create(document.getElementById("editor-mapping"), {
      ...common,
      language: "xpml",
      value: "# Loading example…\n",
    });

    editors.xml = monaco.editor.create(document.getElementById("editor-xml"), {
      ...common,
      language: "xml",
      value: "<!-- Loading example… -->\n",
    });

    editors.output = monaco.editor.create(document.getElementById("editor-output"), {
      ...common,
      language: "turtle",
      readOnly: true,
      value: "",
    });

    // Ctrl/Cmd+Enter runs from any editor.
    Object.values(editors).forEach((ed) => {
      ed.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, run);
    });

    loadExample();
  });

  function setStatus(text, kind) {
    const el = document.getElementById("status");
    el.textContent = text || "";
    el.className = "status" + (kind ? " " + kind : "");
  }

  async function loadExample() {
    try {
      const res = await fetch("/api/example");
      const data = await res.json();
      if (data.mapping) editors.mapping.setValue(data.mapping);
      if (data.xml) editors.xml.setValue(data.xml);
      setStatus("example loaded", "ok");
    } catch (e) {
      setStatus("could not load example", "error");
    }
  }

  function setOutputLanguage(fmt) {
    const langByFormat = { turtle: "turtle", nt: "turtle", "json-ld": "json", xml: "xml" };
    monaco.editor.setModelLanguage(editors.output.getModel(), langByFormat[fmt] || "plaintext");
  }

  async function run() {
    const runBtn = document.getElementById("run");
    runBtn.disabled = true;
    setStatus("running…", "busy");

    const format = document.getElementById("output-format").value;
    const payload = {
      mapping: editors.mapping.getValue(),
      xml: editors.xml.getValue(),
      set_name: document.getElementById("set-name").value,
      format,
    };

    try {
      const res = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();

      if (data.ok) {
        setOutputLanguage(data.format);
        const triples = (data.output.match(/\n/g) || []).length;
        editors.output.setValue(data.output || "# (empty graph — no triples produced)");
        setStatus("done · " + triples + " lines", "ok");
      } else {
        setOutputLanguage("plaintext");
        editors.output.setValue((data.error || "Unknown error") + (data.trace ? "\n\n" + data.trace : ""));
        setStatus("error", "error");
      }
    } catch (e) {
      setOutputLanguage("plaintext");
      editors.output.setValue(String(e));
      setStatus("request failed", "error");
    } finally {
      runBtn.disabled = false;
    }
  }

  document.getElementById("run").addEventListener("click", run);
  document.getElementById("load-example").addEventListener("click", loadExample);
})();
