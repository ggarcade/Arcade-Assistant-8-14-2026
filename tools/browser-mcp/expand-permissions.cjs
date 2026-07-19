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

  // Step 1: Click the "Repositories" tab / expand permissions
  const expandResult = await page.evaluate(() => {
    // Find and click the "Repositories 0" tab or expand button
    const elements = document.querySelectorAll('button, [role="tab"], summary, a');
    for (const el of elements) {
      const text = el.textContent.trim();
      if (text.includes('Repositories') && text.includes('0')) {
        el.click();
        return `clicked: ${text}`;
      }
    }
    return 'not-found';
  });
  console.log(`Repositories tab: ${expandResult}`);

  await new Promise(r => setTimeout(r, 1500));

  // Step 2: Screenshot to see permissions list
  await page.screenshot({
    path: path.join(BROWSER_MCP, 'screenshots', 'pat-permissions.png')
  });
  console.log('📸 Permissions screenshot saved');

  // Step 3: Get all text to understand the permissions layout
  const pageText = await page.evaluate(() => {
    return document.body.innerText.substring(
      document.body.innerText.indexOf('Permissions'),
      document.body.innerText.indexOf('Generate token') + 20
    );
  });
  console.log('\n--- Permissions section text ---');
  console.log(pageText);
})();
