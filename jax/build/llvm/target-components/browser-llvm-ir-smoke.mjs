import assert from "node:assert/strict";
import { createReadStream } from "node:fs";
import { stat } from "node:fs/promises";
import { createServer } from "node:http";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const fixture = resolve(process.argv[2] ?? ".");
const playwrightPath = process.env.PLAYWRIGHT_CORE_PATH;
const { chromium } = await import(playwrightPath
  ? pathToFileURL(resolve(playwrightPath)).href
  : "playwright-core");

const worker = `
import {loadPyodide} from './pyodide.mjs';
(async () => {
  if (!self.crossOriginIsolated) throw new Error('worker not isolated');
  const py = await loadPyodide({indexURL: new URL('./', import.meta.url).href});
  if (py.version !== '314.0.7') throw new Error('unexpected Pyodide version');
  const response = await fetch('/_llvm_pyprobe.so');
  if (!response.ok) throw new Error('LLVM side module HTTP ' + response.status);
  py.FS.writeFile('/_llvm_pyprobe.so', new Uint8Array(await response.arrayBuffer()));
  const actual = py.runPython(\`
import sys
sys.path.insert(0, "/")
import _llvm_pyprobe
assert _llvm_pyprobe.inspect_ir("""define i32 @sum(i32 %a, i32 %b) {
entry:
  %sum = add i32 %a, %b
  %scaled = mul i32 %sum, 2
  ret i32 %scaled
}""") == (1, 1)
try:
    _llvm_pyprobe.inspect_ir("not LLVM IR")
except ValueError as exc:
    assert str(exc) == "LLVM rejected IR"
else:
    raise AssertionError("expected translated C++ exception")
assert _llvm_pyprobe.inspect_ir("define void @ok() { ret void }") == (0, 0)
"LLVM Core parsed, verified, and visited real i32 IR"
\`);
  self.postMessage({actual});
})().catch(error => self.postMessage({error:String(error.stack ?? error)}));
`;

const types = {
  mjs: "text/javascript",
  wasm: "application/wasm",
  json: "application/json",
};
const server = createServer(async (request, response) => {
  response.setHeader("Cross-Origin-Embedder-Policy", "require-corp");
  response.setHeader("Cross-Origin-Opener-Policy", "same-origin");
  response.setHeader("Cross-Origin-Resource-Policy", "same-origin");
  const name = new URL(request.url, "http://localhost").pathname.slice(1);
  if (!name) return response.writeHead(200, {"Content-Type":"text/html"}).end("<!doctype html><title>LLVM smoke</title>");
  if (name === "worker.mjs") return response.writeHead(200, {"Content-Type":"text/javascript"}).end(worker);
  const suffix = /^[\w.-]+\.(wasm|mjs|json|zip|so)$/.exec(name)?.[1];
  if (!suffix) return response.writeHead(404).end();
  const file = join(fixture, name);
  const properties = await stat(file).catch(() => null);
  if (!properties?.isFile()) return response.writeHead(404).end();
  response.writeHead(200, {
    "Content-Type": types[suffix] ?? "application/octet-stream",
    "Content-Length": properties.size,
  });
  createReadStream(file).on("error", () => response.destroy()).pipe(response);
});

await new Promise((accept, reject) => {
  server.once("error", reject);
  server.listen(0, "127.0.0.1", accept);
});
let browser;
try {
  const origin = "http://127.0.0.1:" + server.address().port;
  const executablePath = process.env.CHROMIUM_EXECUTABLE;
  browser = await chromium.launch({headless:true, ...(executablePath ? { executablePath } : {})});
  const tab = await browser.newPage();
  await tab.route("**/*", route => route.request().url().startsWith(origin + "/")
    ? route.continue() : route.abort());
  await tab.goto(origin);
  const result = await tab.evaluate(() => new Promise(resolve => {
    const worker = new Worker("/worker.mjs", {type:"module"});
    const done = result => {
      clearTimeout(timer);
      worker.terminate();
      resolve(result);
    };
    const timer = setTimeout(() => done({error:"worker timed out"}), 90000);
    worker.onmessage = event => done(event.data);
    worker.onerror = event => done({error:event.message});
  }));
  assert.equal(result.error, undefined, result.error);
  assert.equal(result.actual, "LLVM Core parsed, verified, and visited real i32 IR");
  console.log(JSON.stringify({ chromium: browser.version(), result: result.actual }));
} finally {
  await browser?.close();
  await new Promise(done => server.close(done));
}
