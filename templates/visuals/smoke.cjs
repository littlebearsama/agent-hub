// Run with the local demo's Node and Chromium, never with a personal Chrome profile.
const assert = require('node:assert/strict');
const {chromium} = require('./claw3d/node_modules/playwright');

async function check() {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome',
    headless: !process.env.GUI,
    args: process.env.GUI ? ['--no-proxy-server'] : ['--no-proxy-server', '--enable-unsafe-swiftshader'],
  });
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 900}});
    page.setDefaultTimeout(25000);
    const errors = [];
    page.on('pageerror', err => errors.push(err.message));
    page.on('response', res => {
      if (res.status() >= 400) errors.push(res.status() + ' ' + new URL(res.url()).pathname);
    });
    await page.goto('http://127.0.0.1:47500/');
    for (const width of [1440, 390]) {
      await page.setViewportSize({width, height: 900});
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth
        && document.images.length === 2 && [...document.images].every(img => img.naturalWidth > 0)));
    }
    await page.setViewportSize({width: 1440, height: 900});
    await page.getByText('进入 2D 办公室').click();
    const office = page.getByText('ResearchClaw', {exact: true}).first();
    await office.waitFor();
    for (let i = 0; i < 2; i++) {
      await page.getByText('切到 3D').click();
      if (!i) await page.getByRole('button', {name: 'Close onboarding'}).click();
      await page.getByText(/roster 3\s*\|\s*loaded/i).first().waitFor();
      await page.getByText(/demo\s*•\s*connected/i).first().waitFor();
      await page.waitForFunction(() => [...document.querySelectorAll('canvas')].some(c => c.width >= 600));
      await page.getByText('切到 2D').click();
      await office.waitFor();
    }
    await page.getByRole('button', {name: '测流畅度'}).click();
    await page.locator('demo-selector output').waitFor({state: 'visible'});
    await page.getByText('模拟 · 2D').click();
    await page.getByText('选择办公室视图').waitFor();
    assert.deepEqual(errors, []);
    console.log('Launcher, 2D, 3D roster, two round trips and sampling OK');
  } finally {
    await browser.close();
  }
}
check().catch(err => {console.error(err); process.exitCode = 1});
