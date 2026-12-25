const assert=require('node:assert/strict');
const fs=require('node:fs');
const crypto=require('node:crypto');
const {chromium}=require(process.env.HOME+'/.local/share/agenthub-visuals/claw3d/node_modules/playwright');

async function test(){
  const fixture=JSON.parse(fs.readFileSync(0,'utf8'));
  const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true,
    args:['--no-proxy-server','--host-resolver-rules=MAP login.example.test 127.0.0.1:'+fixture.port]});
  try {
    const origin='https://login.example.test';
    const page=await browser.newPage({locale:'zh-CN',ignoreHTTPSErrors:true});
    page.setDefaultTimeout(9000);
    page.on('pageerror',e=>console.error(e.message.slice(0,120)));
    const nav=page.locator('#agenthub-login-nav');
    const back=nav.locator('[href="/login"]');
    const local=page.locator('[href="/login/local"]');
    const choose=async ()=>{
      await local.waitFor();
      assert.equal(await page.locator('[href="/login/google"][target="_blank"]').count(),1);
      assert.equal(await page.locator('[href="http://127.0.0.1:47444/"]').count(),1);
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    };
    // Keep the cross-site loopback hop in Chrome without touching the live host.
    const shortcut='http://127.0.0.1:47444/';
    await page.context().route(shortcut, route=>route.fulfill({
      status:303, headers:{location:origin+'/login/resume'}
    }));
    async function clickShortcut(expected){
      await page.goto(origin+'/login');
      const opened=page.waitForEvent('popup');
      await page.locator('a[href="'+shortcut+'"]').click();
      const tab=await opened;
      await tab.waitForURL(origin+(expected?'/plugin?plugin=hub-office&id=office':'/login'));
      if(expected) await tab.getByText(expected,{exact:true}).waitFor();
      await tab.close();
    }
    const resume=async expected=>{
      await page.goto(origin+'/login/resume');
      assert.equal(page.url(),origin+(expected?'/plugin?plugin=hub-office&id=office':'/login'));
      if(expected) await page.getByText(expected,{exact:true}).waitFor();
      else await choose();
    };
    const google=async value=>page.context().addCookies([{
      url:origin,name:'__Host-agenthub',value,secure:true,httpOnly:true,sameSite:'Lax'
    }]);
    await resume(null);
    await clickShortcut(null);
    await google('test-expired');
    await resume(null);
    await google('test-valid');
    await resume('TEST_GOOGLE_OFFICE');
    await clickShortcut('TEST_GOOGLE_OFFICE');
    await page.goto(origin);
    await choose();
    await page.context().clearCookies();
    for(const [width,height] of [[1280,850],[360,740]]){
      await page.setViewportSize({width,height});
      await page.goto(origin);
      await choose();
      await local.click();
      await page.locator('input[type=password]').waitFor();
      await nav.waitFor();
      await choose();
      assert(await nav.evaluate(n=>n.getBoundingClientRect().bottom <
        document.querySelector('input[type=password]').getBoundingClientRect().top));
      console.log('Navigation ready',page.viewportSize().width,new URL(page.url()).pathname);
      await back.click();
      await page.waitForURL(origin+'/login');
      await choose();
    }
    await local.click();
    await page.getByRole('textbox').first().fill('agenthub');
    await page.locator('input[type=password]').fill(fixture.password);
    await page.locator('input[type=password]').press('Enter');
    await page.waitForURL('**/authelia/2fa/one-time-password**');
    console.log('Navigation ready',page.viewportSize().width,new URL(page.url()).pathname);
    await back.click();
    await page.waitForURL(origin+'/login');
    await choose();
    await google('test-valid');
    await resume(null); // A pending local second factor must not switch to Google.
    await local.click();
    await page.waitForURL('**/authelia/2fa/one-time-password**');
    await nav.waitFor();
    const input=page.locator('input').first();
    await input.waitFor();
    const counter=Buffer.alloc(8);
    counter.writeBigUInt64BE(BigInt(Math.floor(Date.now()/30000)));
    const mac=crypto.createHmac('sha1',Buffer.from(fixture.key,'hex')).update(counter).digest();
    const otp=(mac.readUInt32BE(mac[19]&15)&0x7fffffff)%1000000;
    await input.pressSequentially(String(otp).padStart(6,'0'));
    await page.getByText('TEST_OFFICE').waitFor();
    assert.equal(page.url(),origin+'/plugin?plugin=hub-office&id=office');
    await page.goto(origin);
    await choose();
    await local.click();
    await page.getByText('TEST_OFFICE').waitFor();
    await resume('TEST_OFFICE');
    await clickShortcut('TEST_OFFICE');
    await page.context().clearCookies({name:'__Host-agenthub'});
    await page.context().clearCookies({name:'__Host-ah-route'});
    await resume('TEST_OFFICE');
    await page.context().clearCookies({name:'ah_authelia'});
    await resume(null);
    console.log('Chooser, password, TOTP, authenticated shortcuts, pending and expired sessions OK');
  }finally{await browser.close()}
}
test().catch(e=>{console.error(e.message.split('Call log:')[0]);process.exitCode=1});
