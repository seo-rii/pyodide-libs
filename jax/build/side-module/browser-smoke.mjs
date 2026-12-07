import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [runtimeDirectory, nativeDirectory] = process.argv.slice(2);
if (!runtimeDirectory || !nativeDirectory) {
  throw new Error('Usage: node browser-smoke.mjs PYODIDE_RUNTIME_DIRECTORY SIDE_MODULE_DIRECTORY');
}
const { chromium } = await import(process.env.PLAYWRIGHT_CORE_PATH
  ? pathToFileURL(resolve(process.env.PLAYWRIGHT_CORE_PATH)).href
  : 'playwright-core');
const files = new Map();
async function load(name, directory, mime = 'application/octet-stream') {
  files.set('/' + name, { body: await readFile(join(directory, name)), mime });
}
await Promise.all([
  load('pyodide.mjs', runtimeDirectory, 'text/javascript'),
  load('pyodide.asm.mjs', runtimeDirectory, 'text/javascript'),
  load('pyodide.asm.wasm', runtimeDirectory, 'application/wasm'),
  load('pyodide-lock.json', runtimeDirectory, 'application/json'),
  load('python_stdlib.zip', runtimeDirectory),
  load('_jax.so', nativeDirectory),
  load('libjax_probe_provider.so', nativeDirectory),
]);
files.set('/', { body: '<!doctype html><title>JAX side module smoke</title>', mime: 'text/html' });
files.set('/worker.mjs', { body: `
  import { loadPyodide } from './pyodide.mjs';
  try {
    if (!crossOriginIsolated) throw Error('worker was not cross-origin isolated');
    const pyodide = await loadPyodide({ indexURL: new URL('./', import.meta.url).href });
    if (pyodide.version !== '314.0.7') throw Error('expected Pyodide 314.0.7');
    for (const name of ['_jax.so', 'libjax_probe_provider.so']) {
      const response = await fetch('./' + name);
      if (!response.ok) throw Error('cannot fetch ' + name);
      pyodide.FS.writeFile('/tmp/' + name, new Uint8Array(await response.arrayBuffer()));
    }
    const result = pyodide.runPython(
      'import ctypes, importlib, sys\\n' +
      'provider = ctypes.CDLL("/tmp/libjax_probe_provider.so", mode=ctypes.RTLD_GLOBAL)\\n' +
      'sys.path.insert(0, "/tmp")\\n' +
      'probe = importlib.import_module("_jax")\\n' +
      'assert probe.square(7) == 49 and probe.checked_index(0) == 0\\n' +
      'try:\\n' +
      '    probe.checked_index(1)\\n' +
      'except IndexError as exc:\\n' +
      '    assert str(exc) == "native probe index"\\n' +
      'else:\\n' +
      '    raise AssertionError("expected native IndexError")\\n' +
      'assert probe.square(8) == 64\\n' +
      '"side-module-provider-facade-native-exception-ok"');
    postMessage({ result });
  } catch (error) {
    postMessage({ error: String(error.stack || error) });
  }
`, mime: 'text/javascript' });

const server = createServer((request, response) => {
  const entry = files.get(new URL(request.url, 'http://127.0.0.1').pathname);
  if (!entry) return response.writeHead(404).end();
  response.writeHead(200, {
    'Content-Type': entry.mime,
    'Cross-Origin-Opener-Policy': 'same-origin',
    'Cross-Origin-Embedder-Policy': 'require-corp',
    'Cross-Origin-Resource-Policy': 'same-origin',
  }).end(entry.body);
});
let browser;
try {
  await new Promise((listen, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', listen);
  });
  const origin = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXECUTABLE });
  const page = await browser.newPage();
  await page.route('**/*', route => route.request().url().startsWith(origin + '/')
    ? route.continue() : route.abort());
  await page.goto(origin);
  const response = await page.evaluate(() => new Promise((resolve) => {
    const worker = new Worker('/worker.mjs', { type: 'module' });
    function finish(result) {
      clearTimeout(timer);
      worker.terminate();
      resolve(result);
    }
    const timer = setTimeout(() => finish({ error: 'worker timed out' }), 30_000);
    worker.onmessage = event => finish(event.data);
    worker.onerror = event => finish({ error: event.message });
  }));
  assert.ifError(response.error);
  assert.equal(response.result, 'side-module-provider-facade-native-exception-ok');
  console.log(response.result);
} finally {
  await browser?.close();
  if (server.listening) await new Promise(resolve => server.close(resolve));
}
