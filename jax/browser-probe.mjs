import { createReadStream } from "node:fs";
import { stat } from "node:fs/promises";
import { createServer } from "node:http";
import { join, resolve } from "node:path";
import { parseArgs } from "node:util";
import { pathToFileURL } from "node:url";

const { positionals, values } = parseArgs({
  allowPositionals: true,
  options: {
    async: { type: "boolean", default: false },
    fixture: { type: "string", default: join(import.meta.dirname, ".fixture") },
    "personality-bridge": { type: "string" },
    timeout: { type: "string", default: "90000" },
  },
});
const [scenario = "dispatch"] = positionals;
const expectedFailure = {
  iterate: ["exhaustion", "unreachable"],
  "index-error": ["out-of-range", "unreachable"],
  dispatch: ["sum", "unreachable"],
  patched: ["lapack", "function signature mismatch"],
  capsules: ["capsules", null],
  "f2c-forwarded": ["lapack-verified", null],
  compatibility: ["stablehlo-export", null],
  "compatibility-bf16-broadcast": ["bf16-broadcast", "unreachable"],
};
if (!(Object.hasOwn(expectedFailure, scenario)) || positionals.length > 1) {
  throw new Error(`Unknown scenario. Choose ${Object.keys(expectedFailure).join(", ")}.`);
}
const bridge = values["personality-bridge"] ? resolve(values["personality-bridge"]) : null;
if (scenario.startsWith("compatibility") !== Boolean(bridge)) {
  throw new Error("Pass --personality-bridge only in a compatibility scenario.");
}
if (bridge && !(await stat(bridge)).isFile()) throw new Error("Expected a personality side module file.");
const timeout = Number(values.timeout);
if (!Number.isSafeInteger(timeout) || timeout < 1) throw new Error("Invalid timeout.");

const playwright = process.env.PLAYWRIGHT_CORE_PATH
  ? pathToFileURL(resolve(process.env.PLAYWRIGHT_CORE_PATH)).href
  : "playwright-core";
const { chromium } = await import(playwright);
const fixture = resolve(values.fixture);
await stat(join(fixture, "wheel-list.json"));

const runtimeMime = { mjs: "text/javascript", wasm: "application/wasm", json: "application/json" };
const server = createServer(async (request, response) => {
  response.setHeader("Cross-Origin-Embedder-Policy", "require-corp");
  response.setHeader("Cross-Origin-Opener-Policy", "same-origin");
  response.setHeader("Cross-Origin-Resource-Policy", "same-origin");
  const name = new URL(request.url, "http://localhost").pathname.slice(1);
  if (name === "") {
    response.setHeader("Content-Type", "text/html");
    response.end("<!doctype html><title>JAX ABI probe</title>");
    return;
  }
  const extension = /^[\w.-]+\.(mjs|json|zip|wasm|whl)$/.exec(name)?.[1];
  if (!extension) {
    response.writeHead(404).end();
    return;
  }
  const file = name === "personality-bridge.wasm" ? bridge
    : name === "worker.mjs" || name === "f2c-adapter.mjs" ? join(import.meta.dirname, "browser", name)
    : join(fixture, name);
  if (!file) return response.writeHead(404).end();
  const info = await stat(file).catch(() => null);
  if (!info?.isFile()) {
    response.writeHead(404).end();
    return;
  }
  response.setHeader("Content-Type", runtimeMime[extension] ?? "application/octet-stream");
  response.setHeader("Content-Length", info.size);
  createReadStream(file).on("error", () => response.destroy()).pipe(response);
});

await new Promise((ready, fail) => {
  server.once("error", fail);
  server.listen(0, "127.0.0.1", ready);
});
const origin = `http://127.0.0.1:${server.address().port}`;
let browser;
const records = [];
const errors = [];
try {
  browser = await chromium.launch({
    headless: true,
    ...(process.env.CHROMIUM_EXECUTABLE ? { executablePath: process.env.CHROMIUM_EXECUTABLE } : {}),
  });
  const tab = await browser.newPage();
  await tab.route("**/*", (route) => route.request().url().startsWith(origin + "/")
    ? route.continue() : route.abort());
  tab.on("console", (line) => {
    if (line.type() === "error") {
      errors.push(line.text());
      console.error(line.text());
    }
  });
  await tab.exposeFunction("report", (record) => {
    records.push(record);
    console.log(JSON.stringify(record));
  });
  await tab.goto(origin);
  const termination = await tab.evaluate(({ scenario, asyncPython, timeout }) => new Promise((done) => {
    const worker = new Worker("/worker.mjs", { type: "module" });
    const finish = (reason) => {
      clearTimeout(watchdog);
      worker.terminate();
      done(reason);
    };
    const watchdog = setTimeout(() => finish("timeout"), timeout);
    worker.onerror = (error) => finish(`worker error: ${error.message}`);
    worker.onmessage = async ({ data }) => {
      await window.report(data);
      if (data.stage === "done") finish("done");
    };
    worker.postMessage({ scenario, asyncPython });
  }), { scenario, asyncPython: values.async, timeout });
  const [stage, trap] = expectedFailure[scenario];
  const trapped = trap !== null && (
    records.some((record) => record.stage === stage && record.status === "failed"
      && record.error.includes(trap))
    || errors.some((line) => line.includes(trap))
  );
  const pendingAtExpectedStage = trap !== null && values.async && termination === "timeout"
    && records.at(-1)?.stage === stage && records.at(-1).status === "started";
  const completed = records.some((record) => record.stage === stage && record.status === "ok");
  const matched = trap === null ? completed : trapped || pendingAtExpectedStage;
  const observed = trapped ? "trap" : pendingAtExpectedStage ? "pending-promise" : completed ? "complete" : null;
  console.log(JSON.stringify({
    outcome: matched ? "reproduced" : "unexpected", termination, observed, scenario,
    expectedStage: stage, expectedTrap: trap,
  }));
  if (!matched) process.exitCode = 1;
} finally {
  if (browser) await browser.close();
  await new Promise((done) => server.close(done));
}
