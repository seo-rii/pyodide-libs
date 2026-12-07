import assert from 'node:assert/strict';
import { createReadStream } from 'node:fs';
import { readFile, stat } from 'node:fs/promises';
import { createServer } from 'node:http';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [fixturePath, smokePath, successMarker = 'TORCHAUDIO_OK', ...packages] = process.argv.slice(2);
if (!fixturePath) throw new Error('Usage: node browser-smoke.mjs FIXTURE [PYTHON_SMOKE [SUCCESS_MARKER [PACKAGE ...]]]');
const fixture = resolve(fixturePath);
const playwrightModule = process.env.PLAYWRIGHT_MODULE;
const { chromium } = await import(playwrightModule ? pathToFileURL(resolve(playwrightModule)) : 'playwright-core');
const smokeCode = await readFile(smokePath ?? new URL('./wheel-smoke.py', import.meta.url), 'utf8');
const workerCode = `
  import {loadPyodide} from '/pyodide.mjs';
  self.onmessage = async ({data}) => {
    try {
      if (!self.crossOriginIsolated) throw Error('Worker must be cross-origin isolated');
      const indexURL = new URL('/', self.location.href).href;
      const pyodide = await loadPyodide({indexURL, lockFileURL: indexURL + 'pyodide-test-lock.json'});
      if (pyodide.version !== '314.0.7') throw Error('Unexpected Pyodide runtime: ' + pyodide.version);
      pyodide.runPython("assert __import__('importlib.util').util.find_spec('torchaudio') is None");
      await pyodide.loadPackagesFromImports(data, {checkIntegrity: true});
      pyodide.runPython(data, {filename: 'wheel-smoke.py'});
      self.postMessage({ok:true});
    } catch (error) {
      self.postMessage({ok:false,error: (error.stack || String(error)).slice(0, 4500)});
    }
  };
`;
const served = new Set();
const server = createServer(async (req, res) => {
  const pathname = new URL(req.url, 'http://localhost').pathname;
  const name = decodeURIComponent(pathname.slice(1));
  res.setHeader('Cross-Origin-Opener-Policy', 'same-origin');
  res.setHeader('Cross-Origin-Embedder-Policy', 'require-corp');
  res.setHeader('Cross-Origin-Resource-Policy', 'same-origin');
  if (!name) return res.writeHead(200, {'Content-Type': 'text/html'}).end('<!doctype html><title>TorchAudio smoke</title>');
  if (name === 'port-worker.mjs') return res.writeHead(200, {'Content-Type': 'text/javascript'}).end(workerCode);
  if (!/^[\w.+-]+\.(?:mjs|wasm|zip|whl|json)$/.test(name)) return res.writeHead(404).end();
  try {
    const filepath = join(fixture, name);
    const { size } = await stat(filepath);
    const type = name.endsWith('.mjs') ? 'text/javascript'
      : name.endsWith('.wasm') ? 'application/wasm'
      : name.endsWith('.json') ? 'application/json' : 'application/octet-stream';
    served.add(name);
    res.writeHead(200, {'Content-Type': type, 'Content-Length': String(size)});
    createReadStream(filepath).pipe(res);
  } catch (error) {
    console.error(error.message);
    res.writeHead(404).end();
  }
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const origin = 'http://127.0.0.1:' + server.address().port;
let browser;
try {
  browser = await chromium.launch({
    headless: true,
    ...(process.env.CHROMIUM_EXECUTABLE ? { executablePath: process.env.CHROMIUM_EXECUTABLE } : {}),
  });
  const page = await browser.newPage();
  await page.route('**/*', route => route.request().url().startsWith(origin + '/') ? route.continue() : route.abort());
  const messages = [];
  page.on('console', message => {
    messages.push(message.text());
    console.log(message.type(), message.text().slice(0, 1800));
  });
  await page.goto(origin);
  const probe = await page.evaluate(source => new Promise((resolve) => {
    const worker = new Worker('/port-worker.mjs', {type: 'module'});
    const done = value => {
      clearTimeout(timer);
      worker.terminate();
      resolve(value);
    };
    const timer = setTimeout(() => done({ok:false, error:'Chromium Worker timeout'}), 120_000);
    worker.onmessage = event => done(event.data);
    worker.onerror = error => done({ok:false, error:error.message});
    worker.postMessage(source);
  }), smokeCode);
  assert.equal(probe.ok, true, probe.error);
  assert.ok(messages.some(message => message.includes(successMarker)), 'Smoke returned no Python verification');
  for (const name of packages.length ? packages : ['torch', 'torchaudio']) {
    assert.ok([...served].some(file => file.startsWith(name + '-') && file.endsWith('.whl')), name);
  }
  console.log(JSON.stringify({status:'pass', chromium:browser.version(), served:[...served].sort()}));
} finally {
  await browser?.close();
  await new Promise(resolve => server.close(resolve));
}
