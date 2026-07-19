import puppeteer from "puppeteer";
import fs from "fs";
import net from "net";
import path from "path";
import { spawn } from "child_process";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export const WS_FILE = path.join(__dirname, ".browser-ws-endpoint");
export const ACTIVE_FILE = path.join(__dirname, ".browser-active-target");
export const FRAME_FILE = path.join(__dirname, ".browser-frame-context.json");
export const NETWORK_STATE_FILE = path.join(__dirname, ".browser-network-state.json");
export const NETWORK_LOG_FILE = path.join(__dirname, ".browser-network-log.json");
export const LAST_DIALOG_FILE = path.join(__dirname, ".browser-last-dialog.json");
export const SCREENSHOT_DIR = path.join(__dirname, "screenshots");
export const PROFILE_DIR = path.join(__dirname, "chrome-profile");

const USER_AGENT =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36";
const NETWORK_BODY_LIMIT = 4096;
const NETWORK_LOG_LIMIT = 200;

function ensureDir(dir) {
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
}

function resolveInputPath(filePath) {
  return path.isAbsolute(filePath) ? filePath : path.resolve(process.cwd(), filePath);
}

function resolveOutputPath(filename, defaultExt) {
  const name = filename || `${defaultExt.replace(".", "")}-${Date.now()}${defaultExt}`;
  const withExt = path.extname(name) ? name : `${name}${defaultExt}`;
  return path.isAbsolute(withExt) ? withExt : path.join(SCREENSHOT_DIR, withExt);
}

function normalizeText(value) {
  return String(value ?? "")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

function readJson(file, fallback) {
  try {
    if (!fs.existsSync(file)) {
      return fallback;
    }
    return JSON.parse(fs.readFileSync(file, "utf8").replace(/^\uFEFF/, ""));
  } catch {
    return fallback;
  }
}

function writeJson(file, value) {
  fs.writeFileSync(file, JSON.stringify(value, null, 2));
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function parseIntOr(value, fallback) {
  const parsed = Number.parseInt(value, 10);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function splitCommandLine(commandLine) {
  const args = [];
  let current = "";
  let quote = null;
  let escaped = false;

  for (const char of String(commandLine)) {
    if (escaped) {
      current += char;
      escaped = false;
      continue;
    }
    if (char === "\\") {
      escaped = true;
      continue;
    }
    if (quote) {
      if (char === quote) {
        quote = null;
      } else {
        current += char;
      }
      continue;
    }
    if (char === '"' || char === "'") {
      quote = char;
      continue;
    }
    if (/\s/.test(char)) {
      if (current) {
        args.push(current);
        current = "";
      }
      continue;
    }
    current += char;
  }

  if (current) {
    args.push(current);
  }
  return args;
}

async function isPortFree(port) {
  return await new Promise((resolve) => {
    const server = net.createServer();
    server.once("error", () => resolve(false));
    server.once("listening", () => {
      server.close(() => resolve(true));
    });
    server.listen(port, "127.0.0.1");
  });
}

async function findFreePort(start = 9222, end = 9322) {
  for (let port = start; port <= end; port += 1) {
    if (await isPortFree(port)) {
      return port;
    }
  }
  throw new Error(`No free browser debugging port found between ${start} and ${end}`);
}

async function fetchJson(url) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`HTTP ${response.status} from ${url}`);
  }
  return await response.json();
}

async function setElementValue(page, selector, value) {
  return await page.$eval(
    selector,
    (el, nextValue) => {
      const dispatch = () => {
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
      };

      if (el.isContentEditable) {
        el.textContent = String(nextValue);
        dispatch();
        return "contenteditable";
      }

      if (el instanceof HTMLTextAreaElement) {
        const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")?.set;
        setter ? setter.call(el, String(nextValue)) : (el.value = String(nextValue));
        dispatch();
        return "textarea";
      }

      if (el instanceof HTMLInputElement) {
        const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
        setter ? setter.call(el, String(nextValue)) : (el.value = String(nextValue));
        dispatch();
        return el.type || "input";
      }

      el.textContent = String(nextValue);
      dispatch();
      return el.tagName.toLowerCase();
    },
    String(value)
  );
}

async function setChecked(page, selector, checked) {
  return await page.$eval(
    selector,
    (el, nextChecked) => {
      if (!(el instanceof HTMLInputElement) || !["checkbox", "radio"].includes(el.type)) {
        throw new Error("Boolean form values require a checkbox or radio input");
      }
      if (el.checked !== nextChecked) {
        el.click();
      }
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
      return el.checked;
    },
    Boolean(checked)
  );
}

export class BrowserManager {
  constructor() {
    this.browser = null;
    this.page = null;
    this.preparedPages = new WeakSet();
    this.networkRequestStarts = new WeakMap();
    ensureDir(SCREENSHOT_DIR);
    ensureDir(PROFILE_DIR);
  }

  async ensureBrowser() {
    if (this.browser?.connected) {
      this.page = await this.ensurePage(this.page);
      return this.page;
    }

    if (fs.existsSync(WS_FILE)) {
      const wsEndpoint = fs.readFileSync(WS_FILE, "utf8").trim();
      try {
        this.browser = await puppeteer.connect({
          browserWSEndpoint: wsEndpoint,
          defaultViewport: null,
        });
      } catch {
        fs.rmSync(WS_FILE, { force: true });
        this.browser = null;
      }
    }

    if (!this.browser?.connected) {
      const wsEndpoint = await this.launchDetachedChrome();
      this.browser = await puppeteer.connect({
        browserWSEndpoint: wsEndpoint,
        defaultViewport: null,
      });
    }

    this.page = await this.ensurePage(this.page);
    return this.page;
  }

  async launchDetachedChrome() {
    const port = await findFreePort();
    const executablePath = await puppeteer.executablePath();
    const args = [
      `--remote-debugging-port=${port}`,
      `--user-data-dir=${PROFILE_DIR}`,
      "--no-first-run",
      "--no-default-browser-check",
      "--no-sandbox",
      "--disable-setuid-sandbox",
      "--disable-dev-shm-usage",
      "--start-maximized",
      "--disable-blink-features=AutomationControlled",
      "--disable-infobars",
      "about:blank",
    ];

    const child = spawn(executablePath, args, {
      detached: true,
      stdio: "ignore",
      windowsHide: false,
    });
    child.unref();

    const versionUrl = `http://127.0.0.1:${port}/json/version`;
    const deadline = Date.now() + 30000;
    let lastError = null;
    while (Date.now() < deadline) {
      try {
        const version = await fetchJson(versionUrl);
        if (version.webSocketDebuggerUrl) {
          fs.writeFileSync(WS_FILE, version.webSocketDebuggerUrl);
          return version.webSocketDebuggerUrl;
        }
      } catch (error) {
        lastError = error;
      }
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
    throw new Error(`Chrome did not expose a debugging endpoint: ${lastError?.message || "timeout"}`);
  }

  async ensurePage(candidate) {
    const pages = await this.browser.pages();
    const restored = candidate && !candidate.isClosed() ? candidate : await this.restoreActivePage(pages);
    const page = restored || pages[0] || (await this.browser.newPage());
    await this.preparePage(page);
    await page.bringToFront().catch(() => {});
    await this.saveActivePage(page);
    return page;
  }

  async getTargetId(page) {
    const session = await page.createCDPSession();
    try {
      const { targetInfo } = await session.send("Target.getTargetInfo");
      return targetInfo.targetId;
    } finally {
      await session.detach().catch(() => {});
    }
  }

  async restoreActivePage(pages) {
    if (!fs.existsSync(ACTIVE_FILE)) {
      return null;
    }
    const targetId = fs.readFileSync(ACTIVE_FILE, "utf8").trim();
    for (const page of pages) {
      if (page.isClosed()) {
        continue;
      }
      try {
        if ((await this.getTargetId(page)) === targetId) {
          return page;
        }
      } catch {
        // Ignore pages that cannot be inspected.
      }
    }
    return null;
  }

  async saveActivePage(page) {
    try {
      fs.writeFileSync(ACTIVE_FILE, await this.getTargetId(page));
    } catch {
      // Active-tab persistence is best-effort.
    }
  }

  async preparePage(page) {
    if (this.preparedPages.has(page)) {
      return;
    }

    await page.setUserAgent(USER_AGENT).catch(() => {});
    await page.evaluateOnNewDocument(() => {
      Object.defineProperty(navigator, "webdriver", { get: () => undefined });
    });
    await this.installDialogHandler(page);
    this.installNetworkHandlers(page);

    try {
      const session = await page.createCDPSession();
      const { windowId } = await session.send("Browser.getWindowForTarget");
      await session.send("Browser.setWindowBounds", {
        windowId,
        bounds: { windowState: "maximized" },
      });
      await session.detach();
    } catch {
      // Window management is best-effort; browser automation still works without it.
    }

    this.preparedPages.add(page);
  }

  readDialogAction() {
    const previous = readJson(LAST_DIALOG_FILE, {});
    return {
      previous,
      action: previous.nextAction || { type: "accept" },
    };
  }

  writeDialogRecord(dialogInfo, action, handled, error) {
    const record = {
      type: dialogInfo.type,
      message: dialogInfo.message,
      defaultValue: dialogInfo.defaultValue || "",
      handledAt: new Date().toISOString(),
      action,
      handled,
    };
    if (error) {
      record.error = error.message;
    }
    writeJson(LAST_DIALOG_FILE, record);
  }

  async installDialogHandler(page) {
    try {
      const client = await page.createCDPSession();
      await client.send("Page.enable");
      client.on("Page.javascriptDialogOpening", async (event) => {
        const { action } = this.readDialogAction();
        const accept = action.type !== "dismiss";
        const promptText = action.type === "text" ? action.text || "" : undefined;
        try {
          await client.send("Page.handleJavaScriptDialog", { accept, promptText });
          this.writeDialogRecord(
            { type: event.type, message: event.message, defaultValue: event.defaultPrompt },
            action,
            true
          );
        } catch (error) {
          this.writeDialogRecord(
            { type: event.type, message: event.message, defaultValue: event.defaultPrompt },
            action,
            false,
            error
          );
        }
      });
      return;
    } catch {
      // Fall through to Puppeteer's high-level dialog event.
    }

    page.on("dialog", async (dialog) => {
      const { action } = this.readDialogAction();

      try {
        if (action.type === "dismiss") {
          await dialog.dismiss();
        } else if (action.type === "text") {
          await dialog.accept(action.text || "");
        } else {
          await dialog.accept();
        }
        this.writeDialogRecord(
          { type: dialog.type(), message: dialog.message(), defaultValue: dialog.defaultValue() },
          action,
          true
        );
      } catch (error) {
        this.writeDialogRecord(
          { type: dialog.type(), message: dialog.message(), defaultValue: dialog.defaultValue() },
          action,
          false,
          error
        );
      }
    });
  }

  installNetworkHandlers(page) {
    page.on("request", (request) => {
      this.networkRequestStarts.set(request, Date.now());
    });

    page.on("response", async (response) => {
      const state = readJson(NETWORK_STATE_FILE, { enabled: false });
      if (!state.enabled) {
        return;
      }
      if (!/^https?:/i.test(response.url())) {
        return;
      }

      const request = response.request();
      const startedAt = this.networkRequestStarts.get(request);
      const contentType = response.headers()["content-type"] || "";
      const entry = {
        timestamp: new Date().toISOString(),
        status: response.status(),
        method: request.method(),
        url: response.url(),
        resourceType: request.resourceType(),
        durationMs: startedAt ? Date.now() - startedAt : null,
      };

      if (/json|text|javascript|xml|html/i.test(contentType)) {
        try {
          const body = await response.text();
          entry.body = body.length > NETWORK_BODY_LIMIT ? `${body.slice(0, NETWORK_BODY_LIMIT)}...[truncated]` : body;
          entry.bodyBytes = Buffer.byteLength(body, "utf8");
        } catch (error) {
          entry.bodyError = error.message;
        }
      }

      const log = readJson(NETWORK_LOG_FILE, []);
      log.push(entry);
      writeJson(NETWORK_LOG_FILE, log.slice(-NETWORK_LOG_LIMIT));
    });
  }

  async getPages() {
    await this.ensureBrowser();
    return await this.browser.pages();
  }

  childFrames(page) {
    return page.frames().filter((frame) => frame !== page.mainFrame());
  }

  async resolveFrame(page, spec) {
    if (!spec?.type) {
      return null;
    }

    if (spec.type === "index") {
      return this.childFrames(page)[Number(spec.value)] || null;
    }

    if (spec.type === "selector") {
      const handle = await page.waitForSelector(spec.value, { timeout: 10000 });
      return handle ? await handle.contentFrame() : null;
    }

    if (spec.type === "name") {
      return page.frames().find((frame) => frame.name() === spec.value) || null;
    }

    return null;
  }

  async actionContext() {
    const page = await this.ensureBrowser();
    const spec = readJson(FRAME_FILE, null);
    if (!spec) {
      return { page, context: page, frame: null };
    }

    const frame = await this.resolveFrame(page, spec);
    if (!frame) {
      throw new Error(`Active frame not found: ${spec.type}=${spec.value}`);
    }
    return { page, context: frame, frame };
  }

  async setFrame(target) {
    const page = await this.ensureBrowser();
    const value = String(target);
    let spec;
    let frame;

    if (/^\d+$/.test(value)) {
      spec = { type: "index", value: Number(value) };
      frame = await this.resolveFrame(page, spec);
    } else {
      const selectorLooksLikely = /^(iframe|#|\.|\[|[a-z][\w-]*[#.\[])/i.test(value);
      if (selectorLooksLikely) {
        try {
          spec = { type: "selector", value };
          frame = await this.resolveFrame(page, spec);
        } catch {
          frame = null;
        }
      }

      if (!frame) {
        spec = { type: "name", value };
        frame = await this.resolveFrame(page, spec);
      }
    }

    if (!frame) {
      throw new Error(`Frame not found: ${target}`);
    }

    writeJson(FRAME_FILE, spec);
    return {
      type: spec.type,
      value: spec.value,
      name: frame.name(),
      url: frame.url(),
    };
  }

  clearFrame() {
    fs.rmSync(FRAME_FILE, { force: true });
    return "Frame context cleared. Commands now target the top page.";
  }

  normalizeUrl(url) {
    if (!url) {
      return url;
    }
    if (!/^[a-z][a-z0-9+.-]*:/i.test(url)) {
      return `https://${url}`;
    }
    return url;
  }

  async navigate(url, waitUntil = "networkidle2") {
    const page = await this.ensureBrowser();
    const targetUrl = this.normalizeUrl(url);
    await page.goto(targetUrl, { waitUntil, timeout: 30000 });
    return {
      url: page.url(),
      title: await page.title(),
    };
  }

  async screenshot(selector, fullPage = false) {
    const options = { encoding: "base64", type: "png" };
    if (selector) {
      const { context } = await this.actionContext();
      const element = await context.waitForSelector(selector, { timeout: 10000 });
      if (!element) {
        throw new Error(`Element not found: ${selector}`);
      }
      return await element.screenshot(options);
    }
    const page = await this.ensureBrowser();
    return await page.screenshot({ ...options, fullPage });
  }

  async saveScreenshot(filename, fullPage = false) {
    const page = await this.ensureBrowser();
    const filepath = resolveOutputPath(filename, ".png");
    ensureDir(path.dirname(filepath));
    await page.screenshot({ path: filepath, fullPage, type: "png" });
    return filepath;
  }

  async saveElementScreenshot(selector, filename) {
    const { context } = await this.actionContext();
    const element = await context.waitForSelector(selector, { timeout: 10000 });
    if (!element) {
      throw new Error(`Element not found: ${selector}`);
    }
    const filepath = resolveOutputPath(filename, ".png");
    ensureDir(path.dirname(filepath));
    await element.screenshot({ path: filepath, type: "png" });
    return filepath;
  }

  async evalFile(scriptFile) {
    const resolved = resolveInputPath(scriptFile);
    if (!fs.existsSync(resolved)) {
      throw new Error(`Script file not found: ${resolved}`);
    }
    return await this.evaluate(fs.readFileSync(resolved, "utf8").replace(/^\uFEFF/, ""));
  }

  async pressKey(key, count = 1) {
    const page = await this.ensureBrowser();
    const presses = Math.max(1, Math.min(100, parseIntOr(count, 1)));
    for (let i = 0; i < presses; i += 1) {
      await page.keyboard.press(key);
    }
    return `Pressed ${key} ${presses} time${presses === 1 ? "" : "s"}`;
  }

  async describe(selector) {
    const { context } = await this.actionContext();
    await context.waitForSelector(selector, { timeout: 10000 });
    return await context.$eval(selector, (el) => {
      const rect = el.getBoundingClientRect();
      const style = window.getComputedStyle(el);
      const isPassword = el instanceof HTMLInputElement && el.type === "password";
      const value = "value" in el ? (isPassword ? "[masked]" : el.value) : "";
      return {
        tag: el.tagName,
        id: el.id || "",
        name: el.getAttribute("name") || "",
        classes: el.className || "",
        text: (el.innerText || el.textContent || "").trim(),
        value,
        type: el.getAttribute("type") || "",
        visible: rect.width > 0 && rect.height > 0 && style.visibility !== "hidden" && style.display !== "none",
        enabled: !el.disabled && el.getAttribute("aria-disabled") !== "true",
        ariaLabel: el.getAttribute("aria-label") || "",
        boundingBox: {
          x: Math.round(rect.x),
          y: Math.round(rect.y),
          width: Math.round(rect.width),
          height: Math.round(rect.height),
        },
        options:
          el instanceof HTMLSelectElement
            ? Array.from(el.options).map((option) => ({
                value: option.value,
                label: option.textContent.trim(),
                selected: option.selected,
              }))
            : undefined,
      };
    });
  }

  async formState(selector) {
    const { context } = await this.actionContext();
    if (selector) {
      await context.waitForSelector(selector, { timeout: 10000 });
    }
    return await context.evaluate((scopeSelector) => {
      const cssEscape = (value) => (window.CSS?.escape ? window.CSS.escape(value) : String(value).replace(/"/g, '\\"'));
      const attrEscape = (value) => String(value).replace(/\\/g, "\\\\").replace(/"/g, '\\"');
      const partFor = (el) => {
        let part = el.tagName.toLowerCase();
        if (el instanceof HTMLInputElement && el.type) {
          part += `[type="${attrEscape(el.type)}"]`;
        }
        const siblings = Array.from(el.parentElement?.children || []).filter((sib) => sib.tagName === el.tagName);
        if (siblings.length > 1) {
          part += `:nth-of-type(${siblings.indexOf(el) + 1})`;
        }
        return part;
      };
      const pathFor = (el) => {
        const parts = [];
        let node = el;
        while (node && node.nodeType === 1 && node !== document.body) {
          if (node instanceof HTMLFormElement && node.id) {
            parts.unshift(`form#${cssEscape(node.id)}`);
            return parts.join(" > ");
          }
          parts.unshift(partFor(node));
          node = node.parentElement;
        }
        return parts.join(" > ");
      };
      const selectorFor = (el) => {
        if (el.id) {
          return `#${cssEscape(el.id)}`;
        }
        const name = el.getAttribute("name");
        if (name) {
          return `[name="${attrEscape(name)}"]`;
        }
        return pathFor(el);
      };
      const root = scopeSelector ? document.querySelector(scopeSelector) : document;
      if (!root) {
        return {};
      }
      const elements = Array.from(root.querySelectorAll("input, select, textarea"));
      if (root.matches?.("input, select, textarea")) {
        elements.unshift(root);
      }
      const state = {};
      for (const el of elements) {
        const tag = el.tagName;
        const type = el.getAttribute("type") || "";
        const isPassword = el instanceof HTMLInputElement && el.type === "password";
        const item = { tag, type };
        if (el instanceof HTMLInputElement && ["checkbox", "radio"].includes(el.type)) {
          item.checked = el.checked;
        } else if (el instanceof HTMLSelectElement) {
          item.value = el.value;
          item.label = el.selectedOptions[0]?.textContent.trim() || "";
        } else {
          item.value = isPassword ? "[masked]" : el.value;
        }
        state[selectorFor(el)] = item;
      }
      return state;
    }, selector || null);
  }

  async formMap(selector) {
    const { context } = await this.actionContext();
    if (selector) {
      await context.waitForSelector(selector, { timeout: 10000 });
    }
    return await context.evaluate((scopeSelector) => {
      const cssEscape = (value) => (window.CSS?.escape ? window.CSS.escape(value) : String(value).replace(/"/g, '\\"'));
      const attrEscape = (value) => String(value).replace(/\\/g, "\\\\").replace(/"/g, '\\"');
      const partFor = (el) => {
        let part = el.tagName.toLowerCase();
        if (el instanceof HTMLInputElement && el.type) {
          part += `[type="${attrEscape(el.type)}"]`;
        }
        const siblings = Array.from(el.parentElement?.children || []).filter((sib) => sib.tagName === el.tagName);
        if (siblings.length > 1) {
          part += `:nth-of-type(${siblings.indexOf(el) + 1})`;
        }
        return part;
      };
      const pathFor = (el) => {
        const parts = [];
        let node = el;
        while (node && node.nodeType === 1 && node !== document.body) {
          if (node instanceof HTMLFormElement && node.id) {
            parts.unshift(`form#${cssEscape(node.id)}`);
            return parts.join(" > ");
          }
          parts.unshift(partFor(node));
          node = node.parentElement;
        }
        return parts.join(" > ");
      };
      const selectorFor = (el) => {
        if (el.id) {
          return `#${cssEscape(el.id)}`;
        }
        const name = el.getAttribute("name");
        if (name) {
          return `[name="${attrEscape(name)}"]`;
        }
        return pathFor(el);
      };
      const labelFor = (el) => {
        if (el.id) {
          const label = document.querySelector(`label[for="${attrEscape(el.id)}"]`);
          if (label?.innerText.trim()) {
            return label.innerText.trim();
          }
        }
        const closest = el.closest("label");
        if (closest?.innerText.trim()) {
          return closest.innerText.trim();
        }
        return el.getAttribute("aria-label") || el.getAttribute("placeholder") || "";
      };

      const root = scopeSelector ? document.querySelector(scopeSelector) : document;
      if (!root) {
        return [];
      }
      let forms = Array.from(root.querySelectorAll("form"));
      if (root instanceof HTMLFormElement) {
        forms = [root];
      }
      if (forms.length === 0) {
        forms = [root];
      }

      return forms.map((form) => {
        const controls = Array.from(form.querySelectorAll("input, select, textarea, button")).map((el) => ({
          tag: el.tagName,
          type: el.getAttribute("type") || "",
          selector: selectorFor(el),
          id: el.id || "",
          name: el.getAttribute("name") || "",
          label: labelFor(el),
          required: Boolean(el.required),
          disabled: Boolean(el.disabled),
          accept: el.getAttribute("accept") || "",
          rows: el.getAttribute("rows") || "",
          text: (el.innerText || el.textContent || "").trim(),
          options: el instanceof HTMLSelectElement ? el.options.length : undefined,
        }));
        return {
          selector: form === document ? "document" : selectorFor(form),
          action: form.getAttribute?.("action") || "",
          method: form.getAttribute?.("method") || "",
          controls,
        };
      });
    }, selector || null);
  }

  async waitForText(text, timeout = 30000, selector) {
    const { context } = await this.actionContext();
    await context.waitForFunction(
      (needle, scopeSelector) => {
        const root = scopeSelector ? document.querySelector(scopeSelector) : document.body;
        return Boolean(root?.innerText?.includes(needle));
      },
      { timeout },
      String(text),
      selector || null
    );
    return `Text appeared: ${text}`;
  }

  setDialogAction(actionValue = "accept") {
    const actionText = String(actionValue);
    const nextAction =
      actionText === "accept"
        ? { type: "accept" }
        : actionText === "dismiss"
          ? { type: "dismiss" }
          : { type: "text", text: actionText };
    const previous = readJson(LAST_DIALOG_FILE, {});
    writeJson(LAST_DIALOG_FILE, {
      ...previous,
      nextAction,
      updatedAt: new Date().toISOString(),
    });
    return {
      nextAction,
      lastDialog: previous.message ? previous : null,
    };
  }

  network(action = "show") {
    const normalized = String(action).toLowerCase();
    const log = readJson(NETWORK_LOG_FILE, []);
    if (normalized === "start") {
      writeJson(NETWORK_STATE_FILE, { enabled: true, startedAt: new Date().toISOString() });
      writeJson(NETWORK_LOG_FILE, []);
      return { enabled: true, entries: 0 };
    }
    if (normalized === "stop") {
      writeJson(NETWORK_STATE_FILE, { enabled: false, stoppedAt: new Date().toISOString() });
      return { enabled: false, entries: log.length };
    }
    if (normalized === "clear") {
      writeJson(NETWORK_LOG_FILE, []);
      return { cleared: true };
    }
    if (normalized === "show") {
      return log;
    }
    throw new Error("Usage: network <start|stop|show|clear>");
  }

  stepToInvocation(step) {
    if (Array.isArray(step)) {
      return { command: step[0], args: step.slice(1) };
    }
    if (typeof step === "string") {
      const parts = splitCommandLine(step);
      return { command: parts[0], args: parts.slice(1) };
    }
    if (step.command) {
      const parts = splitCommandLine(step.command);
      return { command: parts[0], args: [...parts.slice(1), ...(step.args || [])] };
    }

    const action = step.action;
    switch (action) {
      case "navigate":
        return { command: action, args: [step.url] };
      case "wait":
        return { command: action, args: [step.selector, step.timeout].filter((value) => value !== undefined) };
      case "wait-text":
        return { command: action, args: [step.text, step.timeout, step.selector].filter((value) => value !== undefined) };
      case "fill-form":
        return { command: action, args: [step.file || step.jsonFile] };
      case "screenshot":
      case "screenshot-full":
      case "pdf":
        return { command: action, args: [step.filename].filter(Boolean) };
      case "screenshot-el":
        return { command: action, args: [step.selector, step.filename].filter(Boolean) };
      case "describe":
      case "highlight":
      case "frame":
        return { command: action, args: [step.selector || step.target] };
      case "form-state":
      case "form-map":
      case "text":
        return { command: action, args: [step.selector].filter(Boolean) };
      case "click":
        return {
          command: action,
          args: [step.selector, ...(step.waitNav || step.waitForNavigation ? ["--wait-nav", step.timeout].filter(Boolean) : [])],
        };
      case "type":
        return { command: action, args: [step.selector, step.text] };
      case "select":
        return { command: action, args: [step.selector, step.value] };
      case "upload":
        return { command: action, args: [step.selector, step.filepath || step.path] };
      case "key":
        return { command: action, args: [step.key, step.count].filter((value) => value !== undefined) };
      case "eval":
        return { command: action, args: [step.script] };
      case "eval-file":
        return { command: action, args: [step.file || step.scriptFile] };
      case "dismiss-alert":
        return { command: action, args: [step.mode || step.actionValue || step.text || "accept"] };
      case "network":
        return { command: action, args: [step.mode || step.value || "show"] };
      case "tab":
      case "close-tab":
        return { command: action, args: [step.index].filter((value) => value !== undefined) };
      case "new-tab":
        return { command: action, args: [step.url].filter(Boolean) };
      case "frame-top":
      case "tabs":
      case "status":
      case "url":
      case "back":
      case "forward":
      case "reload":
        return { command: action, args: [] };
      default:
        throw new Error(`Unsupported run action: ${action}`);
    }
  }

  async runCommand(command, args = []) {
    switch (command) {
      case "launch":
        await this.ensureBrowser();
        return { websocket: this.browser.wsEndpoint() };
      case "navigate":
        return await this.navigate(args[0]);
      case "screenshot":
        return await this.saveScreenshot(args[0], false);
      case "screenshot-full":
        return await this.saveScreenshot(args[0], true);
      case "screenshot-el":
        return await this.saveElementScreenshot(args[0], args[1]);
      case "click": {
        const waitNavIndex = args.indexOf("--wait-nav");
        return await this.click(args[0], {
          waitForNav: waitNavIndex !== -1,
          timeout: waitNavIndex === -1 ? undefined : parseIntOr(args[waitNavIndex + 1], 30000),
        });
      }
      case "type":
        return await this.type(args[0], args.slice(1).join(" "), true, false);
      case "select":
        return await this.select(args[0], args.slice(1).join(" "));
      case "upload":
        return await this.upload(args[0], args.slice(1).join(" "));
      case "wait":
        return await this.waitForElement(args[0], parseIntOr(args[1], 30000));
      case "wait-nav":
        return await this.waitForNavigation(parseIntOr(args[0], 30000));
      case "wait-text":
        return await this.waitForText(args[0], parseIntOr(args[1], 30000), args[2]);
      case "tabs":
        return await this.listTabs();
      case "tab":
        return await this.switchTab(args[0]);
      case "new-tab":
        return await this.newTab(args[0]);
      case "close-tab":
        return await this.closeTab(args[0]);
      case "fill-form":
        return await this.fillForm(args[0]);
      case "pdf":
        return await this.savePdf(args[0]);
      case "cookies":
        return await this.cookieDomainCounts(args[0]);
      case "highlight":
        return await this.highlight(args[0]);
      case "scroll":
        return await this.scroll(args[0] || "down", parseIntOr(args[1], 500));
      case "text":
        return await this.getText(args[0] || "body");
      case "eval":
        return await this.evaluate(args.join(" "));
      case "eval-file":
        return await this.evalFile(args[0]);
      case "key":
        return await this.pressKey(args[0], args[1]);
      case "describe":
        return await this.describe(args[0]);
      case "form-state":
        return await this.formState(args[0]);
      case "form-map":
        return await this.formMap(args[0]);
      case "dismiss-alert":
        return this.setDialogAction(args[0] || "accept");
      case "frame":
        return await this.setFrame(args[0]);
      case "frame-top":
        return this.clearFrame();
      case "network":
        return this.network(args[0] || "show");
      case "status":
        return await this.status();
      case "url":
        return await this.currentUrl();
      case "back":
        return await this.back();
      case "forward":
        return await this.forward();
      case "reload":
        return await this.reload();
      case "close":
        await this.close();
        return "Browser closed.";
      case "run":
        return await this.runScript(args[0], { continueOnError: args.includes("--continue-on-error") });
      case "retry":
        return await this.retryCommand(args[0], parseIntOr(args[1], 3), parseIntOr(args[2], 2000));
      default:
        throw new Error(`Unknown command: ${command}`);
    }
  }

  async runScript(scriptFile, options = {}) {
    const resolved = resolveInputPath(scriptFile);
    if (!fs.existsSync(resolved)) {
      throw new Error(`Script file not found: ${resolved}`);
    }
    const script = JSON.parse(fs.readFileSync(resolved, "utf8").replace(/^\uFEFF/, ""));
    const steps = script.steps || [];
    const results = [];

    for (let index = 0; index < steps.length; index += 1) {
      const step = steps[index];
      const startedAt = Date.now();
      let invocation;
      try {
        invocation = this.stepToInvocation(step);
        const result = await this.runCommand(invocation.command, invocation.args);
        results.push({
          index,
          action: invocation.command,
          ok: true,
          durationMs: Date.now() - startedAt,
          result,
        });
      } catch (error) {
        results.push({
          index,
          action: invocation?.command || step.action || step.command || "unknown",
          ok: false,
          durationMs: Date.now() - startedAt,
          error: error.message,
        });
        if (!options.continueOnError) {
          break;
        }
      }
    }

    return {
      ok: results.every((result) => result.ok),
      continuedOnError: Boolean(options.continueOnError),
      results,
    };
  }

  async retryCommand(commandLine, maxAttempts = 3, delayMs = 2000) {
    const parts = splitCommandLine(commandLine);
    if (!parts.length) {
      throw new Error('Usage: retry "<command>" [max-attempts] [delay-ms]');
    }

    const attempts = Math.max(1, Math.min(10, maxAttempts));
    let lastError = null;
    for (let attempt = 1; attempt <= attempts; attempt += 1) {
      try {
        return {
          ok: true,
          attempt,
          result: await this.runCommand(parts[0], parts.slice(1)),
        };
      } catch (error) {
        lastError = error;
        if (attempt < attempts) {
          await delay(delayMs);
        }
      }
    }
    throw lastError;
  }

  async click(selector, options = {}) {
    const { page, context } = await this.actionContext();
    const timeout = options.timeout || 30000;
    await context.waitForSelector(selector, { timeout: options.selectorTimeout || 10000 });

    if (options.waitForNav) {
      const navigation = page.waitForNavigation({
        waitUntil: options.waitUntil || "networkidle2",
        timeout,
      });
      await context.click(selector);
      await navigation;
      return `Clicked ${selector}. Navigation complete: ${page.url()}`;
    }

    await context.click(selector);
    return `Clicked: ${selector}`;
  }

  async type(selector, text, clearFirst = true, pressEnter = false) {
    const { page, context } = await this.actionContext();
    await context.waitForSelector(selector, { timeout: 10000 });
    if (clearFirst) {
      await context.click(selector, { clickCount: 3 });
      await page.keyboard.press("Backspace");
    }
    await context.type(selector, text, { delay: 30 });
    if (pressEnter) {
      await page.keyboard.press("Enter");
    }
    return `Typed "${text}" into ${selector}`;
  }

  async select(selector, value) {
    const { context } = await this.actionContext();
    await context.waitForSelector(selector, { timeout: 10000 });
    const wanted = String(value);

    const selectedByValue = await context.select(selector, wanted);
    if (selectedByValue.length > 0) {
      return `Selected value "${selectedByValue[0]}" in ${selector}`;
    }

    const selected = await context.$eval(
      selector,
      (el, target) => {
        if (!(el instanceof HTMLSelectElement)) {
          throw new Error("select command requires a <select> element");
        }
        const normalize = (value) =>
          String(value ?? "")
            .replace(/\s+/g, " ")
            .trim()
            .toLowerCase();
        const match = Array.from(el.options).find((option) => {
          return normalize(option.textContent) === normalize(target) || normalize(option.label) === normalize(target);
        });
        if (!match) {
          return null;
        }
        el.value = match.value;
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
        return { value: match.value, label: match.textContent.trim() };
      },
      wanted
    );

    if (!selected) {
      throw new Error(`No option matching "${wanted}" found in ${selector}`);
    }
    return `Selected "${selected.label}" (${selected.value}) in ${selector}`;
  }

  async upload(selector, filePath) {
    const resolved = resolveInputPath(filePath);
    if (!fs.existsSync(resolved)) {
      throw new Error(`Upload file not found: ${resolved}`);
    }
    const { context } = await this.actionContext();
    const input = await context.waitForSelector(selector, { timeout: 10000 });
    await input.uploadFile(resolved);
    return `Uploaded ${resolved} into ${selector}`;
  }

  async waitForElement(selector, timeout = 30000) {
    const { context } = await this.actionContext();
    await context.waitForSelector(selector, { timeout });
    return `Element appeared: ${selector}`;
  }

  async waitForNavigation(timeout = 30000, waitUntil = "networkidle2") {
    const page = await this.ensureBrowser();
    await page.waitForNavigation({ timeout, waitUntil });
    return `Navigation complete: ${page.url()}`;
  }

  async listTabs() {
    const pages = await this.getPages();
    return await Promise.all(
      pages.map(async (page, index) => ({
        index,
        active: page === this.page,
        title: await page.title().catch(() => ""),
        url: page.url(),
      }))
    );
  }

  async switchTab(index) {
    const pages = await this.getPages();
    const tab = pages[Number(index)];
    if (!tab) {
      throw new Error(`No tab at index ${index}`);
    }
    this.page = tab;
    await this.preparePage(tab);
    await tab.bringToFront();
    await this.saveActivePage(tab);
    return {
      index: Number(index),
      title: await tab.title(),
      url: tab.url(),
    };
  }

  async newTab(url) {
    await this.ensureBrowser();
    const page = await this.browser.newPage();
    await this.preparePage(page);
    this.page = page;
    await page.bringToFront();
    await this.saveActivePage(page);
    if (url) {
      await page.goto(this.normalizeUrl(url), { waitUntil: "networkidle2", timeout: 30000 });
    }
    return {
      title: await page.title(),
      url: page.url(),
    };
  }

  async closeTab(index) {
    const pages = await this.getPages();
    const page = index === undefined ? this.page : pages[Number(index)];
    if (!page) {
      throw new Error(`No tab at index ${index}`);
    }

    const closingCurrent = page === this.page;
    await page.close();

    const remaining = await this.browser.pages();
    if (remaining.length === 0) {
      this.page = await this.browser.newPage();
      await this.preparePage(this.page);
      await this.saveActivePage(this.page);
    } else if (closingCurrent) {
      this.page = remaining[Math.max(0, Math.min(Number(index) || 0, remaining.length - 1))];
      await this.preparePage(this.page);
      await this.page.bringToFront().catch(() => {});
      await this.saveActivePage(this.page);
    }

    return `Closed tab${index === undefined ? "" : ` ${index}`}`;
  }

  async fillForm(jsonFile) {
    const resolved = resolveInputPath(jsonFile);
    if (!fs.existsSync(resolved)) {
      throw new Error(`Form data file not found: ${resolved}`);
    }
    const data = JSON.parse(fs.readFileSync(resolved, "utf8").replace(/^\uFEFF/, ""));
    const results = [];

    for (const [selector, spec] of Object.entries(data)) {
      if (selector.startsWith("_") || selector.startsWith("$")) {
        results.push({ selector, action: "skipped" });
        continue;
      }
      results.push(await this.fillField(selector, spec));
    }

    return results;
  }

  async fillField(selector, spec) {
    const { context } = await this.actionContext();
    await context.waitForSelector(selector, { timeout: 10000 });

    if (spec && typeof spec === "object" && !Array.isArray(spec)) {
      if (spec.type === "select") {
        await this.select(selector, spec.value);
        return { selector, action: "select" };
      }
      if (spec.type === "upload") {
        await this.upload(selector, spec.path);
        return { selector, action: "upload" };
      }
      if (spec.type === "check") {
        const checked = await setChecked(context, selector, spec.checked ?? spec.value ?? true);
        return { selector, action: "check", checked };
      }
      throw new Error(`Unsupported form spec for ${selector}: ${JSON.stringify(spec)}`);
    }

    if (typeof spec === "boolean") {
      const checked = await setChecked(context, selector, spec);
      return { selector, action: "check", checked };
    }

    const kind = await context.$eval(selector, (el) => ({
      tag: el.tagName.toLowerCase(),
      type: el instanceof HTMLInputElement ? el.type.toLowerCase() : "",
    }));

    if (kind.tag === "select") {
      await this.select(selector, spec);
      return { selector, action: "select" };
    }

    if (kind.type === "file") {
      throw new Error(`Use {"type":"upload","path":"..."} for file input ${selector}`);
    }

    const action = await setElementValue(context, selector, spec);
    return { selector, action };
  }

  async savePdf(filename) {
    const page = await this.ensureBrowser();
    const filepath = resolveOutputPath(filename, ".pdf");
    ensureDir(path.dirname(filepath));
    await page.pdf({ path: filepath, printBackground: true, format: "Letter" });
    return filepath;
  }

  async cookies(domainFilter) {
    const page = await this.ensureBrowser();
    const client = await page.createCDPSession();
    const { cookies } = await client.send("Network.getAllCookies");
    await client.detach();

    const normalizedFilter = normalizeText(domainFilter);
    return cookies
      .filter((cookie) => !normalizedFilter || normalizeText(cookie.domain).includes(normalizedFilter))
      .map((cookie) => ({
        name: cookie.name,
        domain: cookie.domain,
        path: cookie.path,
        expires: cookie.expires,
        session: cookie.session,
        httpOnly: cookie.httpOnly,
        secure: cookie.secure,
        sameSite: cookie.sameSite,
      }));
  }

  async cookieDomainCounts(domainFilter) {
    const cookies = await this.cookies(domainFilter);
    const domains = {};
    for (const cookie of cookies) {
      const domain = cookie.domain.replace(/^\./, "");
      domains[domain] = (domains[domain] || 0) + 1;
    }
    return {
      total: cookies.length,
      domains: Object.entries(domains)
        .sort((a, b) => b[1] - a[1])
        .map(([domain, count]) => ({ domain, count })),
      cookies,
    };
  }

  async highlight(selector) {
    const { context } = await this.actionContext();
    await context.waitForSelector(selector, { timeout: 10000 });
    await context.$eval(selector, (el) => {
      el.scrollIntoView({ block: "center", inline: "center", behavior: "instant" });
      el.style.outline = "3px solid red";
      el.style.outlineOffset = "2px";
      el.dataset.browserMcpHighlighted = "true";
    });
    return `Highlighted: ${selector}`;
  }

  async evaluate(script) {
    const { context } = await this.actionContext();
    return await context.evaluate(`(async () => { ${script} })()`);
  }

  async getText(selector) {
    const { context } = await this.actionContext();
    const sel = selector || "body";
    const text = await context.evaluate((s) => {
      const el = document.querySelector(s);
      return el ? el.innerText : `Element not found: ${s}`;
    }, sel);
    const maxLength = 50000;
    return text.length > maxLength ? `${text.substring(0, maxLength)}\n\n[...truncated at ${maxLength} characters]` : text;
  }

  async scroll(direction = "down", amount = 500, selector) {
    const { context } = await this.actionContext();
    const pixels = direction === "up" ? -amount : amount;
    if (selector) {
      await context.evaluate(
        (s, px) => {
          const el = document.querySelector(s);
          if (el) {
            el.scrollBy(0, px);
          }
        },
        selector,
        pixels
      );
    } else {
      await context.evaluate((px) => window.scrollBy(0, px), pixels);
    }
    const scrollY = await context.evaluate(() => window.scrollY);
    return `Scrolled ${direction} by ${amount}px. Page is now at scrollY=${Math.round(scrollY)}`;
  }

  async status() {
    const page = await this.ensureBrowser();
    const cookieSummary = await this.cookieDomainCounts();
    return {
      url: page.url(),
      title: await page.title(),
      cookieSummary,
    };
  }

  async currentUrl() {
    const page = await this.ensureBrowser();
    return {
      url: page.url(),
      title: await page.title(),
    };
  }

  async back() {
    const page = await this.ensureBrowser();
    await page.goBack({ waitUntil: "networkidle2", timeout: 15000 });
    return {
      url: page.url(),
      title: await page.title(),
    };
  }

  async forward() {
    const page = await this.ensureBrowser();
    await page.goForward({ waitUntil: "networkidle2", timeout: 15000 });
    return {
      url: page.url(),
      title: await page.title(),
    };
  }

  async reload() {
    const page = await this.ensureBrowser();
    await page.reload({ waitUntil: "networkidle2", timeout: 30000 });
    return {
      url: page.url(),
      title: await page.title(),
    };
  }

  async close() {
    if (!this.browser?.connected && fs.existsSync(WS_FILE)) {
      const wsEndpoint = fs.readFileSync(WS_FILE, "utf8").trim();
      try {
        this.browser = await puppeteer.connect({ browserWSEndpoint: wsEndpoint, defaultViewport: null });
      } catch {
        this.browser = null;
      }
    }
    if (this.browser?.connected) {
      await this.browser.close();
    }
    this.browser = null;
    this.page = null;
    fs.rmSync(WS_FILE, { force: true });
    fs.rmSync(ACTIVE_FILE, { force: true });
  }

  disconnect() {
    if (this.browser?.connected) {
      this.browser.disconnect();
    }
    this.browser = null;
    this.page = null;
  }
}
