let python;

self.onmessage = async ({ data: code }) => {
  const lines = [];
  let result;
  try {
    if (!python) {
      const { loadPyodide } = await import("https://cdn.jsdelivr.net/pyodide/v0.29.3/full/pyodide.mjs");
      const runtime = await loadPyodide();
      await runtime.loadPackage("micropip");
      python = runtime;
    }
    python.setStdout({ batched: line => lines.push(line) });
    python.setStderr({ batched: line => lines.push(line) });
    result = await python.runPythonAsync(code);
    const svg = result?._repr_svg_?.();
    if (!svg && result !== undefined) lines.push(String(result));
    postMessage({ text: lines.join("\n"), svg });
  } catch (error) {
    postMessage({ error: [...lines, String(error)].join("\n") });
  } finally {
    result?.destroy?.();
  }
};
