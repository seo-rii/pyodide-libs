import { loadPyodide } from "./pyodide.mjs";

async function input(name) {
  const result = await fetch(name);
  if (!result.ok) throw new Error(`Could not fetch ${name}: ${result.status}`);
  return result;
}

self.onmessage = async ({ data: { mode, guardSha, lapackSha, sparseSha, asyncPython } }) => {
  let stage = "bootstrap";
  try {
    if (!crossOriginIsolated) throw new Error("Worker is not cross-origin isolated");
    const pyodide = await loadPyodide({ indexURL: new URL("./", import.meta.url).href });
    if (pyodide.version !== "314.0.7") throw new Error(`Unexpected runtime ${pyodide.version}`);
    const wheels = await (await input("wheel-list.json")).json();
    for (const filename of wheels) await pyodide.loadPackage(new URL(filename, import.meta.url).href);

    const standalone = mode === "stock" || mode === "guard";
    const root = standalone ? "/tmp/native-jax" : "/tmp/forge-jax";
    if (standalone) pyodide.FS.mkdir(root);
    else {
      const original = await input("forge-source-files.zip");
      pyodide.unpackArchive(await original.arrayBuffer(), "zip", { extractDir: root });
      const bridge = await input("personality-bridge.wasm");
      pyodide.FS.writeFile("/tmp/personality-bridge.so", new Uint8Array(await bridge.arrayBuffer()));
    }
    if (mode !== "control") {
      stage = "load-native-objects";
      for (const [filename, fileInPackage] of [
        ["cpu_feature_guard.so", "jaxlib/cpu_feature_guard.so"],
        ...(mode === "guard" ? [] : [["_lapack.so", "jaxlib/cpu/_lapack.so"]]),
        ...(sparseSha ? [["_sparse.so", "jaxlib/cpu/_sparse.so"]] : []),
      ]) {
        const binary = new Uint8Array(await (await input(filename)).arrayBuffer());
        pyodide.FS.writeFile(root + "/" + (standalone ? filename : fileInPackage), binary);
      }
    }
    stage = "run-native-cases";
    pyodide.globals.set("mode", mode);
    pyodide.globals.set("guard_sha", guardSha);
    pyodide.globals.set("lapack_sha", lapackSha);
    pyodide.globals.set("sparse_sha", sparseSha ?? "");
    const test = await (await input("native-cases.py")).text();
    if (asyncPython) await pyodide.runPythonAsync(test);
    else pyodide.runPython(test);
    postMessage({ success: true, stage });
  } catch (error) {
    postMessage({ success: false, stage, error: String(error.stack ?? error) });
  }
};
