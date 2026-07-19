import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { BrowserManager } from "./browser-manager.js";

const browser = new BrowserManager();

const server = new McpServer({
  name: "browser-mcp",
  version: "1.1.0",
});

function textResult(text) {
  return { content: [{ type: "text", text: String(text) }] };
}

function jsonResult(value) {
  return textResult(JSON.stringify(value, null, 2));
}

function errorResult(error) {
  return {
    content: [{ type: "text", text: `Error: ${error.message}` }],
    isError: true,
  };
}

function tool(handler) {
  return async (args) => {
    try {
      return await handler(args);
    } catch (error) {
      return errorResult(error);
    }
  };
}

const waitUntilSchema = z
  .enum(["load", "domcontentloaded", "networkidle0", "networkidle2"])
  .default("networkidle2")
  .optional();

server.tool(
  "browser_navigate",
  "Navigate the browser to a URL and wait for the page to load",
  {
    url: z.string().describe("The URL to navigate to"),
    waitUntil: waitUntilSchema.describe("When to consider navigation complete"),
  },
  tool(async ({ url, waitUntil }) => {
    return jsonResult(await browser.navigate(url, waitUntil || "networkidle2"));
  })
);

server.tool(
  "browser_screenshot",
  "Take a screenshot of the current page or a specific element",
  {
    selector: z.string().describe("Optional CSS selector to screenshot").optional(),
    fullPage: z.boolean().default(false).describe("Capture entire scrollable page").optional(),
  },
  tool(async ({ selector, fullPage }) => {
    const base64 = await browser.screenshot(selector, fullPage || false);
    return { content: [{ type: "image", data: base64, mimeType: "image/png" }] };
  })
);

server.tool(
  "browser_click",
  "Click an element identified by CSS selector",
  {
    selector: z.string().describe("CSS selector of the element to click"),
    waitForNavigation: z.boolean().default(false).describe("Wait for navigation after clicking").optional(),
    timeout: z.number().int().positive().default(30000).describe("Navigation timeout in ms").optional(),
  },
  tool(async ({ selector, waitForNavigation, timeout }) => {
    return textResult(await browser.click(selector, { waitForNav: waitForNavigation, timeout }));
  })
);

server.tool(
  "browser_type",
  "Type text into an input field identified by CSS selector",
  {
    selector: z.string().describe("CSS selector of the input element"),
    text: z.string().describe("Text to type"),
    clearFirst: z.boolean().default(true).describe("Clear the field before typing").optional(),
    pressEnter: z.boolean().default(false).describe("Press Enter after typing").optional(),
  },
  tool(async ({ selector, text, clearFirst, pressEnter }) => {
    return textResult(await browser.type(selector, text, clearFirst ?? true, pressEnter ?? false));
  })
);

server.tool(
  "browser_select",
  "Select an option from a select dropdown by value or visible text",
  {
    selector: z.string().describe("CSS selector of the select element"),
    value: z.string().describe("Option value or visible label"),
  },
  tool(async ({ selector, value }) => textResult(await browser.select(selector, value)))
);

server.tool(
  "browser_upload",
  "Upload a local file to a file input",
  {
    selector: z.string().describe("CSS selector of the file input"),
    filepath: z.string().describe("Local file path to upload"),
  },
  tool(async ({ selector, filepath }) => textResult(await browser.upload(selector, filepath)))
);

server.tool(
  "browser_wait",
  "Wait for an element to appear",
  {
    selector: z.string().describe("CSS selector to wait for"),
    timeout: z.number().int().positive().default(30000).describe("Timeout in ms").optional(),
  },
  tool(async ({ selector, timeout }) => textResult(await browser.waitForElement(selector, timeout || 30000)))
);

server.tool(
  "browser_wait_navigation",
  "Wait for the next page navigation to complete",
  {
    timeout: z.number().int().positive().default(30000).describe("Timeout in ms").optional(),
    waitUntil: waitUntilSchema.describe("When to consider navigation complete"),
  },
  tool(async ({ timeout, waitUntil }) => {
    return textResult(await browser.waitForNavigation(timeout || 30000, waitUntil || "networkidle2"));
  })
);

server.tool(
  "browser_tabs",
  "List open browser tabs with index, title, URL, and active flag",
  {},
  tool(async () => jsonResult(await browser.listTabs()))
);

server.tool(
  "browser_switch_tab",
  "Switch to a tab by index",
  {
    index: z.number().int().nonnegative().describe("Tab index from browser_tabs"),
  },
  tool(async ({ index }) => jsonResult(await browser.switchTab(index)))
);

server.tool(
  "browser_new_tab",
  "Open a new tab and optionally navigate to a URL",
  {
    url: z.string().describe("Optional URL to open").optional(),
  },
  tool(async ({ url }) => jsonResult(await browser.newTab(url)))
);

server.tool(
  "browser_close_tab",
  "Close the current tab or a tab by index",
  {
    index: z.number().int().nonnegative().describe("Optional tab index").optional(),
  },
  tool(async ({ index }) => textResult(await browser.closeTab(index)))
);

server.tool(
  "browser_fill_form",
  "Fill a selector-keyed JSON form file",
  {
    jsonFile: z.string().describe("Path to selector-keyed JSON file"),
  },
  tool(async ({ jsonFile }) => jsonResult(await browser.fillForm(jsonFile)))
);

server.tool(
  "browser_pdf",
  "Save the current page as a PDF",
  {
    filename: z.string().describe("PDF filename or absolute path"),
  },
  tool(async ({ filename }) => textResult(await browser.savePdf(filename)))
);

server.tool(
  "browser_cookies",
  "List cookies without exposing cookie values",
  {
    domain: z.string().describe("Optional domain filter").optional(),
  },
  tool(async ({ domain }) => jsonResult(await browser.cookieDomainCounts(domain)))
);

server.tool(
  "browser_highlight",
  "Add a red outline to an element for visual debugging",
  {
    selector: z.string().describe("CSS selector to highlight"),
  },
  tool(async ({ selector }) => textResult(await browser.highlight(selector)))
);

server.tool(
  "browser_eval_file",
  "Execute JavaScript from a local file in the active page or frame",
  {
    scriptFile: z.string().describe("Path to a JavaScript file"),
  },
  tool(async ({ scriptFile }) => jsonResult(await browser.evalFile(scriptFile)))
);

server.tool(
  "browser_key",
  "Press a keyboard key one or more times",
  {
    key: z.string().describe("Puppeteer keyboard key, such as Tab, Escape, Enter, ArrowDown"),
    count: z.number().int().positive().max(100).default(1).describe("Number of presses").optional(),
  },
  tool(async ({ key, count }) => textResult(await browser.pressKey(key, count || 1)))
);

server.tool(
  "browser_describe",
  "Inspect a single element's tag, state, text, value, and bounds",
  {
    selector: z.string().describe("CSS selector to inspect"),
  },
  tool(async ({ selector }) => jsonResult(await browser.describe(selector)))
);

server.tool(
  "browser_screenshot_element",
  "Save a screenshot of a single element",
  {
    selector: z.string().describe("CSS selector to screenshot"),
    filename: z.string().describe("Optional filename or absolute path").optional(),
  },
  tool(async ({ selector, filename }) => textResult(await browser.saveElementScreenshot(selector, filename)))
);

server.tool(
  "browser_form_state",
  "Dump current form values, masking password inputs",
  {
    selector: z.string().describe("Optional form or container selector").optional(),
  },
  tool(async ({ selector }) => jsonResult(await browser.formState(selector)))
);

server.tool(
  "browser_form_map",
  "Map form controls and copy-pasteable selectors",
  {
    selector: z.string().describe("Optional form or container selector").optional(),
  },
  tool(async ({ selector }) => jsonResult(await browser.formMap(selector)))
);

server.tool(
  "browser_dismiss_alert",
  "Configure how the next browser dialog should be handled",
  {
    action: z.string().default("accept").describe("accept, dismiss, or prompt text").optional(),
  },
  tool(async ({ action }) => jsonResult(browser.setDialogAction(action || "accept")))
);

server.tool(
  "browser_frame",
  "Target an iframe by index, name, or selector for subsequent element commands",
  {
    target: z.string().describe("Frame index, frame name, or iframe selector"),
  },
  tool(async ({ target }) => jsonResult(await browser.setFrame(target)))
);

server.tool(
  "browser_frame_top",
  "Return subsequent element commands to the top page",
  {},
  tool(async () => textResult(browser.clearFrame()))
);

server.tool(
  "browser_wait_text",
  "Wait for visible text substring in the active page or frame",
  {
    text: z.string().describe("Text substring to wait for"),
    timeout: z.number().int().positive().default(30000).describe("Timeout in ms").optional(),
    selector: z.string().describe("Optional selector to scope the search").optional(),
  },
  tool(async ({ text, timeout, selector }) => textResult(await browser.waitForText(text, timeout || 30000, selector)))
);

server.tool(
  "browser_run",
  "Run a multi-step browser script JSON file",
  {
    jsonFile: z.string().describe("Path to a browser script JSON file"),
    continueOnError: z.boolean().default(false).describe("Continue after failed steps").optional(),
  },
  tool(async ({ jsonFile, continueOnError }) => jsonResult(await browser.runScript(jsonFile, { continueOnError })))
);

server.tool(
  "browser_network",
  "Start, stop, show, or clear captured network responses",
  {
    action: z.enum(["start", "stop", "show", "clear"]).default("show").describe("Network monitor action").optional(),
  },
  tool(async ({ action }) => jsonResult(browser.network(action || "show")))
);

server.tool(
  "browser_retry",
  "Retry an existing browser command",
  {
    command: z.string().describe('Command line such as "wait #applicationForm"'),
    attempts: z.number().int().positive().max(10).default(3).describe("Maximum attempts").optional(),
    delayMs: z.number().int().nonnegative().default(2000).describe("Delay between attempts").optional(),
  },
  tool(async ({ command, attempts, delayMs }) => jsonResult(await browser.retryCommand(command, attempts || 3, delayMs ?? 2000)))
);

server.tool(
  "browser_evaluate",
  "Execute JavaScript code in the browser page context and return the result",
  {
    script: z.string().describe("JavaScript code to execute in the page"),
  },
  tool(async ({ script }) => jsonResult(await browser.evaluate(script)))
);

server.tool(
  "browser_get_text",
  "Extract visible text content of the page or a specific element",
  {
    selector: z.string().describe("Optional CSS selector. Defaults to body.").optional(),
  },
  tool(async ({ selector }) => textResult(await browser.getText(selector)))
);

server.tool(
  "browser_scroll",
  "Scroll the page or a scrollable container",
  {
    direction: z.enum(["up", "down"]).default("down").describe("Scroll direction").optional(),
    amount: z.number().default(500).describe("Pixels to scroll").optional(),
    selector: z.string().describe("Optional selector of scrollable container").optional(),
  },
  tool(async ({ direction, amount, selector }) => {
    return textResult(await browser.scroll(direction || "down", amount || 500, selector));
  })
);

server.tool(
  "browser_status",
  "Return current URL, title, and cookie-domain counts",
  {},
  tool(async () => jsonResult(await browser.status()))
);

server.tool(
  "browser_current_url",
  "Return current page URL and title",
  {},
  tool(async () => jsonResult(await browser.currentUrl()))
);

server.tool(
  "browser_back",
  "Navigate back",
  {},
  tool(async () => jsonResult(await browser.back()))
);

server.tool(
  "browser_forward",
  "Navigate forward",
  {},
  tool(async () => jsonResult(await browser.forward()))
);

server.tool(
  "browser_reload",
  "Reload the current page",
  {},
  tool(async () => jsonResult(await browser.reload()))
);

server.tool(
  "browser_close",
  "Close the browser instance and free resources",
  {},
  tool(async () => {
    await browser.close();
    return textResult("Browser closed.");
  })
);

const transport = new StdioServerTransport();
await server.connect(transport);
