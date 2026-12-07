// Qualify the actual, unmodified wheel pair through normal Pyodide installation.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
import { readFile, stat } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [appArg, fixtureArg, pureArg, nativeArg] = process.argv.slice(2);
if (!appArg || !fixtureArg || (!pureArg && nativeArg)) {
  throw new Error('Usage: node stock-session.mjs NPM_APP PYODIDE_FIXTURE [JAX_WHEEL [JAXLIB_WHEEL]]');
}
const mode = nativeArg ? 'pair' : pureArg ? 'pure-only' : 'baseline';
const app = resolve(appArg), fixture = resolve(fixtureArg), here = import.meta.dirname;
const auditedPaths = [pureArg, nativeArg].filter(Boolean).map(file => resolve(file));
const audited = auditedPaths.length ? JSON.parse(execFileSync('python3', [
  join(here, 'audit-wheel.py'), ...auditedPaths,
], { encoding: 'utf8' })) : [];
const require = createRequire(join(app, 'package.json'));
const { createServer } = await import(pathToFileURL(require.resolve('vite')).href);
const { chromium } = await import(pathToFileURL(process.env.PLAYWRIGHT_CORE_PATH
  ? resolve(process.env.PLAYWRIGHT_CORE_PATH) : require.resolve('playwright-core')).href);
const version = JSON.parse(await readFile(join(app, 'node_modules/wasm-idle/package.json'))).version;
assert.equal(version, '1.6.0');

const files = new Map();
const hits = [];
const sha256 = value => createHash('sha256').update(value).digest('hex');
const mime = name => name.endsWith('.mjs') ? 'text/javascript'
  : name.endsWith('.wasm') ? 'application/wasm'
  : name.endsWith('.json') ? 'application/json' : 'application/octet-stream';
const remember = (name, value) => files.set(`/runtime/${name}`, value);
const originals = {
  'pyodide.mjs': '6f1d60f7bf529beb300f0f47983c921d3982363640ba20af0e38efdddbc66109',
  'pyodide.asm.mjs': 'f7cdc8ece80678ceb712f8e65ebe6d3a83203a180c399865f49612a051693635',
  'pyodide.asm.wasm': 'cc36e3cab04fdfc9a63ff13eb52eae2b911bf46c025cc7b281f394bd3de1d5e6',
  'pyodide-lock.json': '5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010',
  'python_stdlib.zip': 'fa1957e5777068fc4f7437f96d860ae2fbe9c19732ba06c84e004ec16dd7dd7a',
};
for (const [file, hash] of Object.entries(originals)) {
  const body = await readFile(join(fixture, file));
  assert.equal(sha256(body), hash, file);
  remember(file, { size: body.length, body });
}
const jsonPath = '/runtime/pyodide-lock.json';
const lock = JSON.parse(files.get(jsonPath).body);
assert.equal(lock.info.platform, 'emscripten_5_0_3');
assert.equal(lock.info.python, '3.14.2');
assert.equal(lock.info.abi_version, '2026_0');
const entry = (name, version, file_name, sha256, depends) => ({
  name, version, file_name, sha256, depends, imports: [name.replaceAll('-', '_')],
  install_dir: 'site', package_type: 'package',
});
const opt = 'opt_einsum-3.4.0-py3-none-any.whl';
lock.packages['opt-einsum'] = entry('opt-einsum', '3.4.0', opt,
  '69bb92469f86a1565195ece4ac0323943e83477171b91d24c35afe028a90d7cd', []);
for (const name of ['numpy', 'scipy', 'ml-dtypes', 'opt-einsum']) {
  const row = lock.packages[name];
  const body = await readFile(join(fixture, row.file_name));
  assert.equal(sha256(body), row.sha256, row.file_name);
  remember(row.file_name, { size: body.length, body });
}
for (const [i, row] of audited.entries()) {
  const path = auditedPaths[i];
  assert.equal((await stat(path)).size, row.bytes);
  remember(row.file_name, { path, size: row.bytes });
  const depends = row.name === 'jaxlib' ? ['numpy', 'scipy', 'ml-dtypes']
    : ['ml-dtypes', 'numpy', 'scipy', 'opt-einsum', ...(mode === 'pair' ? ['jaxlib'] : [])];
  lock.packages[row.name] = entry(row.name, row.version, row.file_name, row.sha256, depends);
}
const lockBytes = Buffer.from(JSON.stringify(lock));
files.set(jsonPath, { size: lockBytes.length, body: lockBytes });

const client = await readFile(join(here, 'stock-session-client.mjs'), 'utf8');
const server = await createServer({
  root: app, cacheDir: join(app, 'jax-release-vite-cache'), configFile: false,
  optimizeDeps: { noDiscovery: true, exclude: ['wasm-idle'] },
  server: { host: '127.0.0.1', port: 0, watch: null, hmr: false },
  logLevel: 'error',
  plugins: [{
    name: 'jax-stock-session',
    configureServer(vite) {
      vite.middlewares.use((request, response, next) => {
        const path = new URL(request.url, 'http://127.0.0.1').pathname;
        response.setHeader('Cross-Origin-Opener-Policy', 'same-origin');
        response.setHeader('Cross-Origin-Embedder-Policy', 'require-corp');
        response.setHeader('Cross-Origin-Resource-Policy', 'same-origin');
        if (path === '/') {
          return response.writeHead(200, { 'Content-Type': 'text/html' })
            .end('<!doctype html><script type="module" src="/@id/__x00__stock-jax-session"></script>');
        }
        if (!path.startsWith('/runtime/')) return next();
        const file = files.get(path);
        if (!file) return response.writeHead(404).end();
        hits.push(path);
        response.writeHead(200, { 'Content-Type': mime(path), 'Content-Length': file.size });
        if (file.path) createReadStream(file.path).on('error', () => response.destroy()).pipe(response);
        else response.end(file.body);
      });
    },
    resolveId(id) { if (id === 'stock-jax-session') return '\0stock-jax-session'; },
    load(id) { if (id === '\0stock-jax-session') return client; },
  }],
});

let browser;
try {
  await server.listen();
  const origin = 'http://127.0.0.1:' + server.httpServer.address().port;
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXECUTABLE });
  const page = await browser.newPage();
  await page.route('**/*', route => route.request().url().startsWith(origin + '/')
    ? route.continue() : route.abort());
  page.on('console', line => { if (line.type() === 'error') console.error(line.text()); });
  await page.exposeFunction('logWheelStage', stage => console.log(JSON.stringify(stage)));
  await page.goto(origin);
  assert.equal(await page.evaluate(() => crossOriginIsolated), true);
  await page.waitForFunction(() => typeof window.verifyJaxWheels === 'function');
  const result = await page.evaluate(mode => window.verifyJaxWheels(mode), mode);
  assert(result.ok, JSON.stringify(result));
  for (const row of audited) {
    assert(hits.includes(`/runtime/${row.file_name}`), `${row.name} did not use normal wheel loading`);
  }
  console.log(JSON.stringify({ mode, wasmIdle: version, chromium: browser.version(), audited, result }));
} finally {
  await browser?.close();
  await server.close();
}
