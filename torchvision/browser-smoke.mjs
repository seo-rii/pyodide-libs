import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { basename } from 'node:path';

const { chromium } = createRequire(import.meta.url)('playwright-core');
const [wheelPath, ...extra] = process.argv.slice(2);
const version = '0.28.0+pyodide314.0.7.r1';
const expectedName = `torchvision-${version}-cp314-cp314-pyemscripten_2026_0_wasm32.whl`;
if (!wheelPath || extra.length || basename(wheelPath) !== expectedName) {
  console.error(`Usage: node browser-smoke.mjs /path/to/${expectedName}`);
  process.exit(2);
}

const cdn = 'https://cdn.jsdelivr.net/pyodide/v314.0.7/full/';
const core = {
  'pyodide.mjs': '6f1d60f7bf529beb300f0f47983c921d3982363640ba20af0e38efdddbc66109',
  'pyodide-lock.json': '5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010',
  'pyodide.asm.mjs': 'f7cdc8ece80678ceb712f8e65ebe6d3a83203a180c399865f49612a051693635',
  'pyodide.asm.wasm': 'cc36e3cab04fdfc9a63ff13eb52eae2b911bf46c025cc7b281f394bd3de1d5e6',
  'python_stdlib.zip': 'fa1957e5777068fc4f7437f96d860ae2fbe9c19732ba06c84e004ec16dd7dd7a',
};
const files = new Map();
const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');

async function download(name, url, expectedHash) {
  const response = await fetch(url, { signal: AbortSignal.timeout(90_000) });
  assert.ok(response.ok, `${name}: HTTP ${response.status}`);
  const bytes = Buffer.from(await response.arrayBuffer());
  assert.equal(sha256(bytes), expectedHash, name);
  files.set(name, bytes);
}

await Promise.all(Object.entries(core).map(([name, hash]) => download(name, cdn + name, hash)));
const lock = JSON.parse(files.get('pyodide-lock.json'));
assert.equal(lock.info.python, '3.14.2');
assert.equal(lock.info.platform, 'emscripten_5_0_3');
assert.equal(lock.info.abi_version, '2026_0');

const torchVersion = '2.13.0+pyodide314.0.2.r7';
const torchFilename = `torch-${torchVersion}-cp314-cp314-pyemscripten_2026_0_wasm32.whl`;
const torchHash = '074e99919ddc271a0e955c90dac57a0aab5569db5bcf3ae0941b75e11b8a5e69';
const torchURL = 'https://github.com/mmtftr/pyodide-pytorch/releases/download/' +
  `torch-2.13.0-pyodide-314.0.2-r7/${encodeURIComponent(torchFilename)}`;
const filelockFilename = 'filelock-4.2.1-py3-none-any.whl';
const filelockHash = '7be2662e9e826b9bba28afc0f843a123280d799a2ea44bb5d35ccec67905ae44';
const filelockURL = 'https://files.pythonhosted.org/packages/28/00/' +
  `db89d339bc4ecdc8087fa7b8607ba22ffc27bf96286f340c9620bea428b3/${filelockFilename}`;

const candidate = await readFile(wheelPath);
const candidateHash = sha256(candidate);
files.set(expectedName, candidate);
console.log(`Testing ${expectedName} (${candidate.length} bytes, SHA-256 ${candidateHash})`);

const addon = (name, version, file_name, sha256, depends) => ({
  name, version, file_name, sha256, depends, imports: [name],
  install_dir: 'site', package_type: 'package',
});
Object.assign(lock.packages, {
  filelock: addon('filelock', '4.2.1', filelockFilename, filelockHash, []),
  torch: addon('torch', torchVersion, torchFilename, torchHash,
    ['filelock', 'typing-extensions', 'setuptools', 'sympy', 'networkx', 'jinja2', 'fsspec', 'numpy']),
  torchvision: addon('torchvision', version, expectedName, candidateHash, ['torch', 'pillow', 'numpy']),
});
files.set('pyodide-lock.json', JSON.stringify(lock));

const wanted = new Set();
function visit(packageName) {
  if (wanted.has(packageName)) return;
  wanted.add(packageName);
  assert.ok(lock.packages[packageName], `No lock entry for ${packageName}`);
  for (const dependency of lock.packages[packageName].depends) visit(dependency);
}
visit('torchvision');
const sources = { torch: torchURL, filelock: filelockURL };
await Promise.all([...wanted].filter((name) => name !== 'torchvision').map((name) => {
  const { file_name, sha256 } = lock.packages[name];
  return download(file_name, sources[name] ?? (cdn + file_name), sha256);
}));

const smoke = await readFile(new URL('./wheel-smoke.py', import.meta.url), 'utf8');
files.set('smoke-worker.mjs', `
  import { loadPyodide } from './pyodide.mjs';
  (async () => {
    if (!crossOriginIsolated) throw new Error('Worker is not cross-origin isolated');
    const runtime = await loadPyodide({ indexURL: new URL('./', import.meta.url).href });
    await runtime.loadPackage('torchvision');
    const value = runtime.runPython(${JSON.stringify('ops_only = False\n' + smoke)});
    postMessage({ value });
  })().catch((error) => postMessage({ error: String(error.stack || error) }));
`);

const server = createServer((request, response) => {
  const name = decodeURIComponent(new URL(request.url, 'http://localhost').pathname.slice(1));
  const body = name === '' ? '<!doctype html><meta charset="utf-8"><title>TorchVision smoke</title>' : files.get(name);
  if (body === undefined) return response.writeHead(404).end();
  const type = name === '' ? 'text/html'
    : name.endsWith('.mjs') ? 'text/javascript'
    : name.endsWith('.json') ? 'application/json'
    : name.endsWith('.wasm') ? 'application/wasm' : 'application/octet-stream';
  response.writeHead(200, {
    'Content-Type': type,
    'Cross-Origin-Opener-Policy': 'same-origin',
    'Cross-Origin-Embedder-Policy': 'require-corp',
    'Cross-Origin-Resource-Policy': 'same-origin',
  }).end(body);
});

let browser;
try {
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  const origin = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE });
  const page = await browser.newPage();
  page.on('console', (message) => console.log(message.text()));
  await page.goto(origin);
  const result = await page.evaluate(() => new Promise((resolve, reject) => {
    const worker = new Worker('/smoke-worker.mjs', { type: 'module' });
    const timeout = setTimeout(() => complete(reject, new Error('TorchVision smoke timed out')), 120_000);
    function complete(fn, value) {
      clearTimeout(timeout);
      worker.terminate();
      fn(value);
    }
    worker.onmessage = ({ data }) => complete(resolve, data);
    worker.onerror = (event) => complete(reject, new Error(event.message));
  }));
  if (result.error) throw new Error(result.error);
  assert.equal(result.value, 'torchvision-ok');
  console.log('TorchVision Chromium smoke passed');
} finally {
  await browser?.close();
  await new Promise((resolve) => server.close(resolve));
}
