import { BrowserManager, SCREENSHOT_DIR } from "./browser-manager.js";

const command = process.argv[2];
const args = process.argv.slice(3);
const browser = new BrowserManager();

function help() {
  console.log(`
Browser Control CLI
Usage: node browser-control.js <command> [args...]

Commands:
  launch                                  Launch or reconnect to visible Chrome
  navigate <url>                          Navigate to a URL
  screenshot [filename]                   Take a viewport screenshot
  screenshot-full [filename]              Take a full-page screenshot
  screenshot-el <selector> [filename]     Screenshot a specific element
  click <selector> [--wait-nav [timeout]] Click an element
  type <selector> <text>                  Type text into an element
  select <selector> <value>               Select dropdown option by value or label
  upload <selector> <filepath>            Upload a file to a file input
  wait <selector> [timeout]               Wait for an element to appear
  wait-nav [timeout]                      Wait for the next navigation
  wait-text <text> [timeout] [selector]   Wait for visible text substring
  tabs                                    List open tabs
  tab <index>                             Switch to a tab
  new-tab [url]                           Open a new tab
  close-tab [index]                       Close current tab or tab by index
  frame <index|name|selector>             Target an iframe for element commands
  frame-top                               Return commands to the top page
  fill-form <json-file>                   Fill selector-keyed form JSON
  form-state [selector]                   Dump current form values
  form-map [selector]                     Map fields and copy-pasteable selectors
  describe <selector>                     Inspect an element
  eval <script>                           Run JavaScript in the page
  eval-file <script.js>                   Run JavaScript from a file
  key <key> [count]                       Press a keyboard key up to 100 times
  dismiss-alert [accept|dismiss|text]     Configure next dialog action
  network <start|stop|show|clear>         Capture or inspect network responses
  run <json-file> [--continue-on-error]   Run a multi-step browser script
  retry "<command>" [attempts] [delay]    Retry a browser command
  pdf <filename>                          Save current page as PDF
  cookies [domain]                        List cookies without values
  highlight <selector>                    Add a red outline for visual debugging
  scroll <up|down> [pixels]               Scroll the page
  text [selector]                         Get visible text content
  status                                  Check browser status and sessions
  url                                     Print current URL and title
  back                                    Navigate back
  forward                                 Navigate forward
  reload                                  Reload current page
  close                                   Close the browser

Screenshots and PDFs default to:
  ${SCREENSHOT_DIR}
`);
}

function printUrl(label, result) {
  console.log(`${label}: ${result.url}`);
  console.log(`Title: ${result.title}`);
}

function printTabs(tabs) {
  for (const tab of tabs) {
    const marker = tab.active ? "*" : " ";
    console.log(`${marker} [${tab.index}] ${tab.title || "(untitled)"}`);
    console.log(`      ${tab.url}`);
  }
}

function printCookieSummary(summary, includeCookies = false) {
  console.log(`Cookies: ${summary.total}`);
  for (const entry of summary.domains) {
    console.log(`  ${entry.domain}: ${entry.count}`);
  }
  if (includeCookies) {
    console.log("\nCookie names only; values are intentionally hidden:");
    for (const cookie of summary.cookies) {
      console.log(
        `  ${cookie.domain}${cookie.path} ${cookie.name} secure=${cookie.secure} httpOnly=${cookie.httpOnly} sameSite=${cookie.sameSite || ""}`
      );
    }
  }
}

function printDescribe(result) {
  console.log(`Tag: ${result.tag}`);
  console.log(`ID: ${result.id}`);
  console.log(`Name: ${result.name}`);
  console.log(`Classes: ${result.classes}`);
  console.log(`Text: ${JSON.stringify(result.text)}`);
  console.log(`Value: ${JSON.stringify(result.value)}`);
  console.log(`Type: ${result.type || "-"}`);
  console.log(`Visible: ${result.visible}`);
  console.log(`Enabled: ${result.enabled}`);
  console.log(`Aria-label: ${JSON.stringify(result.ariaLabel)}`);
  console.log(
    `Bounding box: ${result.boundingBox.width}x${result.boundingBox.height} at (${result.boundingBox.x}, ${result.boundingBox.y})`
  );
  if (result.options) {
    console.log(`Options: ${JSON.stringify(result.options.map((option) => option.label))}`);
  }
}

function printFormMap(forms) {
  for (const form of forms) {
    console.log(`Form ${form.selector} action="${form.action}" method="${form.method}"`);
    for (const control of form.controls) {
      const type = control.type ? `[${control.type}]` : "";
      const flags = [
        control.required ? "required" : "",
        control.disabled ? "disabled" : "",
        control.accept ? `accept="${control.accept}"` : "",
        control.rows ? `rows=${control.rows}` : "",
        control.options !== undefined ? `options: [${control.options}]` : "",
      ]
        .filter(Boolean)
        .join(" ");
      console.log(
        `  ${control.tag}${type}`.padEnd(18) +
          `${control.selector}`.padEnd(36) +
          `name="${control.name}"`.padEnd(24) +
          `label="${control.label}" ${flags}`.trimEnd()
      );
    }
  }
}

function printNetwork(entries) {
  if (!Array.isArray(entries)) {
    console.log(JSON.stringify(entries, null, 2));
    return;
  }
  for (const entry of entries) {
    const duration = entry.durationMs === null ? "?" : `${entry.durationMs}ms`;
    const body = entry.body ? ` -> ${entry.body.replace(/\s+/g, " ").slice(0, 300)}` : "";
    console.log(`[${entry.status}] ${entry.method} ${entry.url} ${duration}${body}`);
  }
}

function printResult(activeCommand, result) {
  if (activeCommand === "tabs") {
    printTabs(result);
  } else if (["navigate", "url", "back", "forward", "reload", "tab", "new-tab"].includes(activeCommand)) {
    printUrl(activeCommand === "tab" ? `Switched to tab ${result.index}` : "URL", result);
  } else if (activeCommand === "status") {
    console.log("Browser Status:");
    console.log(`  URL: ${result.url}`);
    console.log(`  Title: ${result.title}`);
    console.log("  Active sessions:");
    printCookieSummary(result.cookieSummary);
  } else if (activeCommand === "cookies") {
    printCookieSummary(result, true);
  } else if (activeCommand === "describe") {
    printDescribe(result);
  } else if (activeCommand === "form-map") {
    printFormMap(result);
  } else if (activeCommand === "network") {
    printNetwork(result);
  } else if (activeCommand === "screenshot" || activeCommand === "screenshot-full" || activeCommand === "screenshot-el") {
    console.log(`Screenshot saved to: ${result}`);
  } else if (activeCommand === "pdf") {
    console.log(`PDF saved to: ${result}`);
  } else if (typeof result === "string") {
    console.log(result);
  } else {
    console.log(JSON.stringify(result, null, 2));
  }
}

try {
  if (!command) {
    help();
  } else {
    const result = await browser.runCommand(command, args);
    printResult(command, result);
  }
} catch (err) {
  process.exitCode = 1;
  console.error(`Error: ${err.message}`);
} finally {
  browser.disconnect();
  process.exit(process.exitCode || 0);
}
