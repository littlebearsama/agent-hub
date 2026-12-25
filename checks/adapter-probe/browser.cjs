const assert=require('node:assert/strict');
const fs = require('node:fs');
const {spawn} = require('node:child_process');
const {setTimeout: delay} = require('node:timers/promises');
const dir = process.argv[2];
const home = process.env.HOME;
const {chromium} = require(home+'/.local/share/agenthub-visuals/claw3d/node_modules/playwright');
const origin = 'http://127.0.0.1:47991';
fs.writeFileSync(dir+'/browser','');
async function main() {
  let proxy, browser;
  try {
    for(let i=0; i<120 && !fs.existsSync(dir+'/gateway.sock'); i++) await delay(500);
    if (!fs.existsSync(dir+'/gateway.sock')) throw Error('Missing sandbox socket');
    fs.writeFileSync(dir+'/Caddyfile',`{
      admin off
      auto_https off
    }
    ${origin} {
      bind 127.0.0.1
      @local header Cookie *fixture=local*
      reverse_proxy @local unix/${dir}/gateway.sock {
        header_up X-Forwarded-Email agenthub-local
        header_up X-Forwarded-For 192.0.2.2
        header_up X-Forwarded-Proto https
        header_up X-OpenClaw-Scopes operator.read,operator.write,operator.approvals,operator.questions
      }
      reverse_proxy unix/${dir}/gateway.sock {
        header_up X-Forwarded-Email owner@example.org
        header_up X-Forwarded-For 192.0.2.2
        header_up X-Forwarded-Proto https
        header_up X-OpenClaw-Scopes operator.admin
      }
    }`);
    proxy=spawn(home+'/.local/opt/agenthub/caddy-2.11.9',['run','--config',dir+'/Caddyfile'],{cwd:dir});
    process.once('SIGTERM',()=>{proxy.kill();process.exit(1)});
    browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true});
    const page=await browser.newPage({locale:'zh-CN'});
    const url=origin+'/plugin?plugin=hub-office&id=office';
    const root=page.locator('.hub-office');
    page.setDefaultTimeout(10000);
    await page.goto(url);
    await root.locator('[data-view=office2d] img').evaluate(img=>img.decode());
    await root.getByText('Fixture alpha').waitFor();
    assert(!((await root.innerText()).includes('unrelated')));
    if(process.env.OFFICE_SCREENSHOT) await page.screenshot({path:process.env.OFFICE_SCREENSHOT});
    await root.getByRole('button',{name:'任务看板',exact:true}).click();
    await root.getByText('已保存为首页').waitFor();
    if(process.env.OFFICE_RETRY_TEST){
      await page.context().addCookies([{name:'fixture',value:'local',url:origin}]);
    }
    let attempts=0, mismatches=0;
    page.on('websocket',socket=>{
      socket.on('framesent',frame=>{if(JSON.parse(frame.payload).method==='connect')attempts++});
      socket.on('framereceived',frame=>{if(JSON.parse(frame.payload).error?.details?.code==='AUTH_DEVICE_TOKEN_MISMATCH') mismatches++});
    });
    await page.reload();
    if(process.env.OFFICE_RETRY_TEST==='baseline'){
      await page.getByText('此 Gateway 需要令牌',{exact:true}).waitFor();
      assert.deepEqual([attempts,mismatches],[1,1]);
      console.log('Reproduced stale-token prompt on stock Control UI');
      return;
    }
    await root.locator(process.env.OFFICE_RETRY_TEST?'[data-view=office2d]':'[data-view=tasks]').waitFor();
    if(process.env.OFFICE_RETRY_TEST){
      assert.deepEqual([attempts,mismatches],[2,1]);
      console.log('Stale cache recovered after exactly one reconnect');
    }
    await page.setViewportSize({width:390,height:844});
    await root.getByText('协作会话').click();
    await root.getByText('已保存为首页').waitFor();
    const second=await browser.newPage();
    if(process.env.OFFICE_RETRY_TEST) await second.context().addCookies([{name:'fixture',value:'local',url:origin}]);
    await second.goto(url);
    await second.locator('.hub-office [data-view=sessions]').waitFor({timeout:9000});
    await second.close();
    await root.getByText('2D 办公室').click();
    await root.getByText('已保存为首页').waitFor();
    await root.locator('img').evaluate(img=>img.decode());
    assert(await root.evaluate(node=>node.scrollWidth<=node.clientWidth));
    if(process.env.OFFICE_SCREENSHOT) await page.screenshot({path:process.env.OFFICE_SCREENSHOT+'.mobile.png'});
    if(process.env.OFFICE_RETRY_TEST==='patched'){
      await page.context().clearCookies();
      await page.reload();
      await root.locator('[data-view=tasks]').waitFor();
      assert(attempts<=4 && mismatches<=2);
      console.log('Original identity restored its own preference after switching back');
      await root.getByText('协作会话').click();
    }
    await root.getByText('进入会话').click();
    await page.waitForURL('**/chat/main/agenthub-check');
    await page.reload();
    await page.getByText('已连接',{exact:true}).first().waitFor();
    assert.equal(new URL(page.url()).pathname,'/chat/main/agenthub-check');
    console.log('Office browser desktop, mobile, reload, second profile and native session deep link OK');
  } finally {
    await browser?.close();
    proxy?.kill();
    fs.writeFileSync(dir+'/done','');
  }
}
main().catch(e=>{console.error(e);process.exitCode=1});
