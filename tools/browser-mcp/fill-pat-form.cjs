const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');

const BROWSER_MCP = 'c:/Users/Dad\'s PC/Desktop/AI-Hub/tools/browser-mcp';

(async () => {
  const wsEndpoint = fs.readFileSync(
    path.join(BROWSER_MCP, '.browser-ws-endpoint'), 'utf8'
  ).trim();

  const browser = await puppeteer.connect({ browserWSEndpoint: wsEndpoint });
  const pages = await browser.pages();
  const page = pages[0];

  // Step 1: Fill token name using evaluate + dispatchEvent to trigger React
  const nameResult = await page.evaluate(() => {
    const inputs = document.querySelectorAll('input');
    for (const inp of inputs) {
      if (inp.type === 'text' && !inp.value) {
        // React needs native input setter
        const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
          window.HTMLInputElement.prototype, 'value'
        ).set;
        nativeInputValueSetter.call(inp, 'Antigravity-Push-v4');
        inp.dispatchEvent(new Event('input', { bubbles: true }));
        inp.dispatchEvent(new Event('change', { bubbles: true }));
        return 'filled';
      }
    }
    return 'no-input-found';
  });
  console.log(`Token name: ${nameResult}`);

  // Step 2: Click "All repositories" radio
  const repoResult = await page.evaluate(() => {
    const labels = document.querySelectorAll('label');
    for (const label of labels) {
      if (label.textContent.trim().startsWith('All repositories')) {
        label.click();
        return 'clicked';
      }
    }
    // Try radio inputs
    const radios = document.querySelectorAll('input[type="radio"]');
    for (const radio of radios) {
      const parent = radio.closest('label') || radio.parentElement;
      if (parent && parent.textContent.includes('All repositories')) {
        radio.click();
        return 'radio-clicked';
      }
    }
    return 'not-found';
  });
  console.log(`All repositories: ${repoResult}`);

  await new Promise(r => setTimeout(r, 1500));

  // Step 3: Need to expand "Repository permissions" and enable Contents: Read and Write
  const permResult = await page.evaluate(() => {
    // Look for expandable permission sections
    const summaries = document.querySelectorAll('summary, button, [role="button"]');
    for (const el of summaries) {
      if (el.textContent.includes('Repository permissions')) {
        el.click();
        return 'expanded';
      }
    }
    return 'not-found';
  });
  console.log(`Repository permissions: ${permResult}`);

  await new Promise(r => setTimeout(r, 1000));

  // Step 4: Screenshot current state
  await page.screenshot({
    path: path.join(BROWSER_MCP, 'screenshots', 'pat-filled.png')
  });
  console.log('📸 Screenshot saved');
})();
