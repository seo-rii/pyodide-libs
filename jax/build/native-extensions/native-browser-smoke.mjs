import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
import { readFile, stat } from 'node:fs/promises';
import { createServer } from 'node:http';
import { join, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import { pathToFileURL } from 'node:url';

const { positionals, values } = parseArgs({
  allowPositionals: true,
  options: {
    fixture: { type: 'string' },
    modules: { type: 'string' },
    bridge: { type: 'string' },
    async: { type: 'boolean', default: false },
    sparse: { type: 'boolean', default: false },
  },
});
const [mode] = positionals;
if (positionals.length !== 1 || !['guard', 'stock', 'hybrid', 'control'].includes(mode)
  || !values.fixture || !values.modules || (['hybrid', 'control'].includes(mode) && !values.bridge)) {
  throw new Error('Usage: native-browser-smoke.mjs guard|stock|hybrid|control --fixture DIR --modules DIR [--bridge PATH] [--async]');
}

const { chromium } = await import(process.env.PLAYWRIGHT_CORE_PATH
  ? pathToFileURL(resolve(process.env.PLAYWRIGHT_CORE_PATH)).href
  : 'playwright-core');
const fixture = resolve(values.fixture);
const modules = resolve(values.modules);
const files = new Map();
for (const filename of [
  'pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'pyodide-lock.json',
  'python_stdlib.zip', 'wheel-list.json',
  ...JSON.parse(await readFile(join(fixture, 'wheel-list.json'), 'utf8')),
  ...(['hybrid', 'control'].includes(mode) ? ['forge-source-files.zip'] : []),
]) {
  if (!/^[\w.-]+$/.test(filename)) throw new Error('Unexpected fixture basename');
  files.set('/' + filename, join(fixture, filename));
}
files.set('/native-cases.py', join(import.meta.dirname, 'native-cases.py'));
files.set('/native-worker.mjs', join(import.meta.dirname, 'native-worker.mjs'));
files.set('/cpu_feature_guard.so', join(modules, 'cpu_feature_guard.so'));
if (mode !== 'guard') files.set('/_lapack.so', join(modules, '_lapack.so'));
if (values.sparse) {
  if (!['stock', 'hybrid'].includes(mode)) throw new Error('--sparse is supported for stock and hybrid only');
  files.set('/_sparse.so', join(modules, '_sparse.so'));
}
if (values.bridge) files.set('/personality-bridge.wasm', resolve(values.bridge));
const sha256 = async name => createHash('sha256').update(await readFile(files.get('/' + name))).digest('hex');
const [guardSha, lapackSha, sparseSha] = await Promise.all([sha256('cpu_feature_guard.so'), mode === 'guard' ? null : sha256('_lapack.so'), values.sparse ? sha256('_sparse.so') : null]);

const server = createServer(async (req, res) => {
  const path = new URL(req.url, 'http://127.0.0.1').pathname;
  const headers = {
    'Cross-Origin-Opener-Policy': 'same-origin',
    'Cross-Origin-Embedder-Policy': 'require-corp',
    'Cross-Origin-Resource-Policy': 'same-origin',
  };
  if (path === '/') {
    return res.writeHead(200, {...headers, 'Content-Type': 'text/html'})
      .end('<!doctype html><title>Native JAX LAPACK</title>');
  }
  const file = files.get(path);
  const info = file && await stat(file).catch(() => undefined);
  if (!info?.isFile()) return res.writeHead(404, headers).end();
  const mime = path.endsWith('.mjs') ? 'text/javascript'
    : path.endsWith('.wasm') ? 'application/wasm'
    : path.endsWith('.json') ? 'application/json'
    : 'application/octet-stream';
  res.writeHead(200, {...headers, 'Content-Type': mime, 'Content-Length': info.size});
  createReadStream(file).on('error', () => res.destroy()).pipe(res);
});

let browser;
const logs = [];
try {
  await new Promise((ok, fail) => {
    server.once('error', fail);
    server.listen(0, '127.0.0.1', ok);
  });
  const origin = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXECUTABLE });
  const page = await browser.newPage();
  await page.route('**/*', route => route.request().url().startsWith(origin + '/') ? route.continue() : route.abort());
  page.on('console', line => {
    const message = line.text();
    logs.push(message);
    console.log(message);
  });
  await page.goto(origin);
  const result = await page.evaluate(args => new Promise((finish) => {
    const worker = new Worker('/native-worker.mjs', { type: 'module' });
    function done(result) { clearTimeout(timer); worker.terminate(); finish(result); }
    const timer = setTimeout(() => done({error: 'worker timed out'}), 60000);
    worker.onmessage = event => done(event.data);
    worker.onerror = event => done({error: event.message});
    worker.postMessage(args);
  }), { mode, guardSha, lapackSha, sparseSha, asyncPython: values.async });
  if (mode === 'control') {
    assert.equal(result.success, false);
    assert.equal(result.stage, 'run-native-cases');
    assert.match(result.error + '\n' + logs.join('\n'), /function signature mismatch/);
    assert(logs.some(line => line.includes('"stage": "solve"')), 'control must fail at numerical execution');
  } else assert.equal(result.success, true, result.error);
  console.log(JSON.stringify({ mode, chromium: browser.version(), guardSha, lapackSha, sparseSha, async: values.async, ...result }));
} finally {
  await browser?.close();
  if (server.listening) await new Promise(resolve => server.close(resolve));
}
