// Run the native forwarders through the published wasm-idle PythonSession API.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { basename, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [appArg, fixtureArg, forwardersArg, personalityArg, nativeLapack] = process.argv.slice(2);
if (!appArg || !fixtureArg || !forwardersArg || !personalityArg) {
  throw new Error('Usage: node session-probe.mjs NPM_APP PYODIDE_FIXTURE FORWARDERS.SO PERSONALITY.SO [NATIVE_LAPACK.SO]');
}
const app = resolve(appArg);
const fixture = resolve(fixtureArg);
const here = import.meta.dirname;
const require = createRequire(join(app, 'package.json'));
const { createServer } = await import(pathToFileURL(require.resolve('vite')).href);
const { chromium } = await import(pathToFileURL(process.env.PLAYWRIGHT_CORE_PATH
  ? resolve(process.env.PLAYWRIGHT_CORE_PATH) : require.resolve('playwright-core')).href);
const packageVersion = JSON.parse(await readFile(join(app, 'node_modules/wasm-idle/package.json'))).version;
assert.equal(packageVersion, '1.6.0');

const files = new Map();
const sha256 = data => createHash('sha256').update(data).digest('hex');
const mime = name => name.endsWith('.mjs') ? 'text/javascript'
  : name.endsWith('.wasm') ? 'application/wasm'
  : name.endsWith('.json') ? 'application/json' : 'application/octet-stream';
const add = async (url, input, expected) => {
  const body = await readFile(input);
  if (expected) assert.equal(sha256(body), expected, url);
  files.set(url, body);
};
const originals = {
  'pyodide.mjs': '6f1d60f7bf529beb300f0f47983c921d3982363640ba20af0e38efdddbc66109',
  'pyodide.asm.mjs': 'f7cdc8ece80678ceb712f8e65ebe6d3a83203a180c399865f49612a051693635',
  'pyodide.asm.wasm': 'cc36e3cab04fdfc9a63ff13eb52eae2b911bf46c025cc7b281f394bd3de1d5e6',
  'pyodide-lock.json': '5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010',
  'python_stdlib.zip': 'fa1957e5777068fc4f7437f96d860ae2fbe9c19732ba06c84e004ec16dd7dd7a',
};
await Promise.all(Object.entries(originals).map(([name, hash]) => add('/runtime/' + name, join(fixture, name), hash)));
const lock = JSON.parse(files.get('/runtime/pyodide-lock.json'));
assert.equal(lock.info.python, '3.14.2');
assert.equal(lock.info.platform, 'emscripten_5_0_3');
assert.equal(lock.info.abi_version, '2026_0');
const opt = 'opt_einsum-3.4.0-py3-none-any.whl';
const fixtureManifest = JSON.parse(await readFile(join(fixture, 'wheel-list.json')));
const optHash = '69bb92469f86a1565195ece4ac0323943e83477171b91d24c35afe028a90d7cd';
assert(fixtureManifest.includes(opt));
lock.packages['opt-einsum'] = {
  name: 'opt-einsum', version: '3.4.0', file_name: opt, sha256: optHash,
  imports: ['opt_einsum'], depends: [], install_dir: 'site', package_type: 'package',
};
for (const name of ['numpy', 'scipy', 'ml-dtypes', 'opt-einsum']) {
  const wheel = lock.packages[name];
  await add('/runtime/' + wheel.file_name, join(fixture, wheel.file_name), wheel.sha256);
}
files.set('/runtime/pyodide-lock.json', Buffer.from(JSON.stringify(lock)));
await Promise.all([
  add('/experiment/forge-source.zip', join(fixture, 'forge-source-files.zip')),
  add('/experiment/jax-f2c.so', resolve(forwardersArg)),
  add('/experiment/personality-bridge.so', resolve(personalityArg)),
  add('/experiment/routines.json', join(here, 'routines.json')),
  add('/experiment/register-forwarders.py', join(here, 'register-forwarders.py')),
]);
if (nativeLapack) await add('/experiment/_lapack.so', resolve(nativeLapack));
const testClient = await readFile(join(here, 'session-client.mjs'), 'utf8');
const hits = [];
const server = await createServer({
  root: app, cacheDir: join(app, 'vite-cache'), configFile: false,
  optimizeDeps: { noDiscovery: true, exclude: ['wasm-idle'] },
  server: { host: '127.0.0.1', port: 0, watch: null, hmr: false, headers: {
    'Cross-Origin-Opener-Policy': 'same-origin',
    'Cross-Origin-Embedder-Policy': 'require-corp',
    'Cross-Origin-Resource-Policy': 'same-origin',
  } },
  logLevel: 'error',
  plugins: [{
    name: 'jax-native-session-probe',
    configureServer(vite) {
      vite.middlewares.use((req, res, next) => {
        const path = new URL(req.url, 'http://localhost').pathname;
        res.setHeader('Cross-Origin-Opener-Policy', 'same-origin');
        res.setHeader('Cross-Origin-Embedder-Policy', 'require-corp');
        res.setHeader('Cross-Origin-Resource-Policy', 'same-origin');
        if (path === '/') {
          res.setHeader('Content-Type', 'text/html');
          res.end('<!doctype html><script type="module" src="/@id/__x00__jax-session-probe"></script>');
          return;
        }
        if (!path.startsWith('/runtime/') && !path.startsWith('/experiment/')) return next();
        const body = files.get(path);
        if (!body) return res.writeHead(404).end();
        hits.push(path);
        res.writeHead(200, { 'Content-Type': mime(path), 'Content-Length': body.length });
        res.end(body);
      });
    },
    resolveId(id) { if (id === 'jax-session-probe') return '\0jax-session-probe'; },
    load(id) { if (id === '\0jax-session-probe') return testClient; },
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
  page.on('console', line => {
    if (line.type() === 'error') console.error(line.text());
  });
  await page.goto(origin);
  assert.equal(await page.evaluate(() => crossOriginIsolated), true);
  await page.waitForFunction(() => typeof window.runJaxSessionProbe === 'function');
  const mode = nativeLapack ? 'rebuilt-lapack' : 'native-forwarders';
  const result = await page.evaluate(lane => window.runJaxSessionProbe(lane), mode);
  console.log(JSON.stringify({ packageVersion, chromium: browser.version(), result,
    mode, exactAssets: [...new Set(hits)],
    nativeSha256: sha256(files.get(nativeLapack ? '/experiment/_lapack.so' : '/experiment/jax-f2c.so')),
    forgeTransportSha256: sha256(files.get('/experiment/forge-source.zip')) }));
  assert.equal(result.ok, true, JSON.stringify(result));
  assert(hits.some(path => basename(path).startsWith('scipy-')));
} finally {
  await browser?.close();
  await server.close();
}
