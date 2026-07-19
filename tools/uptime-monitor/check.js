#!/usr/bin/env node

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const TIMEOUT_MS = 10_000;
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const LOG_FILE = path.join(__dirname, "uptime-log.jsonl");

const sites = [
  {
    name: "gandgarcade.net",
    url: "https://gandgarcade.net",
    authOptional: false,
  },
  {
    name: "aiarcade.vip",
    url: "https://aiarcade.vip",
    authOptional: false,
  },
  {
    name: "Supabase (Assistant)",
    url: "https://zlkhsxacfyxsctqpvbsh.supabase.co/rest/v1/",
    authOptional: true,
  },
  {
    name: "Supabase (Hub)",
    url: "https://asceipzpbqezwjtwvryi.supabase.co/rest/v1/",
    authOptional: true,
  },
];

function timestamp() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function statusLabel(result) {
  if (result.ok) return "OK";
  return "WARN";
}

function isHealthy(status, authOptional) {
  if (authOptional && (status === 401 || status === 403)) return true;
  if (authOptional && status >= 200 && status < 500) return true;
  return status >= 200 && status < 400;
}

async function checkSite(site) {
  const started = Date.now();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);

  try {
    const response = await fetch(site.url, {
      method: "GET",
      redirect: "follow",
      signal: controller.signal,
    });
    const latencyMs = Date.now() - started;
    const ok = isHealthy(response.status, site.authOptional);
    const note =
      site.authOptional && (response.status === 401 || response.status === 403)
        ? "auth-required"
        : response.statusText || "";

    return {
      name: site.name,
      url: site.url,
      ok,
      status: response.status,
      latencyMs,
      note,
    };
  } catch (error) {
    return {
      name: site.name,
      url: site.url,
      ok: false,
      status: null,
      latencyMs: Date.now() - started,
      error: error.name === "AbortError" ? "timeout" : error.message,
    };
  } finally {
    clearTimeout(timer);
  }
}

function printResults(results) {
  console.log(`=== Uptime Check - ${timestamp()} ===`);
  for (const result of results) {
    const status = result.status === null ? "ERR" : String(result.status);
    const suffix = result.error ? result.error : result.note || "";
    console.log(
      `[${statusLabel(result)}] ${result.name.padEnd(22)} ${status.padEnd(4)} ${String(result.latencyMs).padStart(5)}ms ${suffix}`.trimEnd(),
    );
  }

  if (results.every((result) => result.ok)) {
    console.log("All systems operational.");
  } else {
    console.log("WARNING: One or more monitored sites may be down.");
  }
}

function appendLog(results) {
  const checkedAt = new Date().toISOString();
  const lines = results.map((result) =>
    JSON.stringify({
      checkedAt,
      name: result.name,
      url: result.url,
      ok: result.ok,
      status: result.status,
      latencyMs: result.latencyMs,
      note: result.note || null,
      error: result.error || null,
    }),
  );
  fs.appendFileSync(LOG_FILE, `${lines.join("\n")}\n`, "utf8");
}

async function runOnce({ log = false } = {}) {
  const results = await Promise.all(sites.map(checkSite));
  printResults(results);
  if (log) appendLog(results);
  return results.every((result) => result.ok);
}

async function main() {
  const [flag, intervalArg] = process.argv.slice(2);

  if (!flag) {
    const ok = await runOnce();
    process.exitCode = ok ? 0 : 1;
    return;
  }

  if (flag !== "--watch") {
    console.error("Usage: node check.js [--watch seconds]");
    process.exitCode = 2;
    return;
  }

  const intervalSeconds = Number(intervalArg);
  if (!Number.isFinite(intervalSeconds) || intervalSeconds <= 0) {
    console.error("Usage: node check.js --watch seconds");
    process.exitCode = 2;
    return;
  }

  await runOnce({ log: true });
  setInterval(() => {
    runOnce({ log: true }).catch((error) => {
      console.error(`Uptime monitor failed: ${error.message}`);
    });
  }, intervalSeconds * 1000);
}

main().catch((error) => {
  console.error(`Uptime monitor failed: ${error.message}`);
  process.exitCode = 1;
});
