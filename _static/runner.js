(() => {
  const workerURL = new URL("python-worker.js", document.currentScript.src);
  const inputs = [...document.querySelectorAll("article .cell_input pre")];
  if (!inputs.length) return;

  function button(label, action) {
    const element = document.createElement("button");
    element.className = "btn btn-primary me-2";
    element.textContent = label;
    element.onclick = action;
    return element;
  }

  let worker;
  let active;
  const all = button("Run all", () => start([...cells]));
  inputs[0].closest("section").before(all);
  const cells = inputs.map((input, index) => {
    const editor = document.createElement("textarea");
    editor.value = input.textContent.trimEnd();
    editor.rows = editor.value.split("\n").length + 1;
    editor.setAttribute("aria-label", "Python cell " + (index + 1));
    editor.spellcheck = false;
    editor.style.cssText = "width:100%;font:0.9rem/1.6 var(--pst-font-family-monospace);padding:.75rem;background:var(--pst-color-surface);color:inherit";
    const output = document.createElement("pre");
    output.setAttribute("role", "status");
    output.style.whiteSpace = "pre-wrap";
    const run = button("Run cell", () => start([cells[index]]));
    const controls = [editor, run];
    if (index > 0 && index < inputs.length - 1) {
      controls.push(button("Run from here", () => start(cells.slice(index))));
    }
    input.closest(".cell_input").replaceChildren(...controls, output);
    return { editor, run, output, controls };
  });
  const preview = document.querySelector('img[alt="Outline of Japan"]');

  function finish() {
    active.run.textContent = "Run cell";
    active = null;
    all.textContent = "Run all";
    for (const cell of cells) {
      for (const control of cell.controls) control.disabled = false;
    }
  }

  function stop(message) {
    worker?.terminate();
    worker = null;
    active.output.textContent = message;
    finish();
  }

  function start(queue) {
    if (active) return stop("Stopped. Run all to restart Python.");
    all.textContent = "Stop";
    for (const cell of cells) {
      for (const control of cell.controls) control.disabled = true;
    }
    for (const cell of queue) cell.output.replaceChildren();
    if (preview && queue.includes(cells.at(-1))) preview.hidden = true;

    function next() {
      active = queue.shift();
      active.run.textContent = "Stop";
      active.run.disabled = false;
      active.output.textContent = worker ? "Running…" : "Loading Pyodide…";
      try {
        worker ??= new Worker(workerURL, { type: "module" });
        worker.onerror = e => stop(e.message || "Cannot start Python. Serve the docs over HTTP.");
        worker.onmessage = ({ data }) => {
          active.output.textContent = data.error || data.text || (data.svg ? "" : "Done");
          if (data.svg) {
            const image = new Image();
            image.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(data.svg);
            image.alt = "Geometry returned by Python";
            active.output.append(image);
          }
          if (data.error || !queue.length) return finish();
          active.run.disabled = true;
          active.run.textContent = "Run cell";
          next();
        };
        worker.postMessage(active.editor.value);
      } catch (error) {
        stop(String(error));
      }
    }
    next();
  }
})();
