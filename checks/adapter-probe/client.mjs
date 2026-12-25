if (process.env.AGENTHUB_ISOLATED_PROBE!=="1" || process.env.HOME!=="/work/home") throw Error("sandbox only");
import assert from "node:assert/strict";
import {setTimeout as delay} from "node:timers/promises";
import Ws from '/work/node_modules/openclaw/node_modules/ws/wrapper.mjs';
import {once} from 'node:events';
async function connect(who, scopes) {
  const ws = new Ws('ws://127.0.0.1:47990/',{origin:'https://sandbox.example',headers:{
    'X-Forwarded-For':'192.0.2.2','X-Forwarded-Proto':'https',
    'X-Forwarded-Email':who+'@example.org','X-OpenClaw-Scopes':scopes.join(',')}});
  const events=[], pending=new Map();
  ws.on('message', data=>{
    const m=JSON.parse(data);
    if(m.type==='event') events.push(m);
    if(m.type==='res') pending.get(m.id)?.(m);
  });
  function call(method,params={}){
    const id=crypto.randomUUID();
    return new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(new Error(method+' timeout')),8000);
      pending.set(id,m=>{clearTimeout(timer); pending.delete(id);resolve(m)});
      ws.send(JSON.stringify({id,method,params,type:'req'}));
    });
  }
  await once(ws,'open');
  const hello=await call('connect',{minProtocol:4,maxProtocol:4,
    client:{id:'openclaw-control-ui',version:'1.0.0',platform:'linux',mode:'webchat'},
    role:'operator',scopes,caps:[]});
  if(!hello.ok){ws.close();throw Error('handshake')}
  assert.deepEqual(hello.payload.auth.scopes, scopes);
  return {ws,call,events};
}
const owner = await connect('owner', ['operator.admin']);
const reader = await connect('reader', ['operator.read']);
const writer = await connect('writer', ['operator.write']);
const guest = await connect('guest', ['operator.sessions.read']);
async function request(connection, method, params) {
  const result = await connection.call(method, params);
  assert(result.ok, method + ' ' + result.error?.message);
  return result.payload;
}
if(process.argv[2]==='restart'){
  assert.equal((await request(writer,'hub-office.snapshot')).view,'tasks');
  assert.equal((await request(owner,'hub-office.snapshot')).view,'office2d');
  console.log('Per-user preference survived Gateway restart');
  for(const c of [reader,owner,writer,guest]) c.ws.close();
  process.exit(0);
}
try {
  for (const id of ['alpha', 'beta', 'team']) {
    await request(owner, 'workboard.boards.upsert', {id, name:id, kind:id==='team'?'sessions':'cards'});
  }
  await delay(350);
  for (const boardId of ['alpha','beta']) {
    await request(owner, 'workboard.cards.create', {boardId, title:'Fixture '+boardId, status:'review'});
  }
  const a = await request(owner, 'lab.read');
  const b = await request(reader, 'lab.read');
  assert(a.profile && b.profile && a.profile !== b.profile);
  assert.deepEqual(b.scopes, ['operator.read']);
  assert.equal(b.cards,1);
  assert.equal(b.sessions,3);
  assert.equal((await guest.call('lab.read')).error.code, 'FORBIDDEN');
  assert.deepEqual(await request(reader,'lab.checkWriteDenied'), {ok:false,code:'FORBIDDEN'});
  console.log('Caller identity, nested Workboard reads, scope denial and write denial OK');

  const beta = await request(reader,'workboard.cards.list',{boardId:'beta'});
  assert.equal(beta.cards.length,1);
  assert(beta.boards.some(x=>x.id==='alpha'));
  assert(!beta.boards.some(x=>x.id==='should-not-exist'));
  const rev=await request(reader,'workboard.cards.list',{boardId:'beta',sinceRevision:beta.revision});
  assert.equal(rev.unchanged,true);
  console.log('Workboard read scope includes both boards and cross-board metadata. No project ACL inferred.');

  const alpha = {project:'alpha'};
  assert.equal((await reader.call('lab.snapshot',alpha)).error.code,'FORBIDDEN');
  assert.equal((await reader.call('lab.fixture',{reader:b.profile})).error.code,'FORBIDDEN');
  await request(owner,'lab.fixture',{reader:b.profile});
  const result = await request(reader,'lab.snapshot',alpha);
  assert.deepEqual(Object.keys(result).sort(), ['project','tasks']);
  assert.equal(result.tasks.length,1);
  assert.deepEqual(Object.keys(result.tasks[0]).sort(),['id','status']);
  for (const project of ['beta','unknown']) {
    assert.equal((await reader.call('lab.snapshot',{project})).error.code,'FORBIDDEN');
  }
  await request(owner,'lab.fixture',{reader:b.profile,revoke:true});
  assert.equal((await reader.call('lab.snapshot',alpha)).error.code,'FORBIDDEN');
  console.log('Explicit membership, narrow snapshot, unknown project denial and revocation OK');

  const changes = c => c.events.filter(x=>x.event==='plugin.workboard.changed');
  for (let i=0;i<40 && !changes(reader).length;i++) await delay(50);
  assert(changes(reader).length);
  assert.equal(changes(guest).length,0);
  for (const event of changes(reader)) {
    assert(Object.keys(event.payload).every(k=>['epoch','revision','cardsRevision','sessionsRevision'].includes(k)));
  }
  console.log('Scoped invalidations and conditional reads OK');

  const create=async (title,sessionKey)=>{
    const result=await request(owner,'workboard.cards.create',{boardId:'alpha',title,status:'backlog',agentId:'main',sessionKey});
    return result.card;
  };
  const one=await create('Linked A','agent:main:agenthub-check');
  const two=await create('Linked B','agent:main:parallel');
  const outside=await create('Hidden target','agent:main:unrelated');
  const getShot=()=>request(reader,'hub-office.snapshot');
  const shot=await getShot();
  const lookup=(id,rows=shot.tasks)=>rows.find(t=>t.id===id);
  assert.equal(shot.sessions.length,2);
  assert(!JSON.stringify(shot).includes('unrelated'));
  assert(!JSON.stringify(shot).includes('agent:main:'));
  assert(!lookup(outside.id).sessionRef);
  assert(!shot.tasks.find(t=>t.title==='Fixture alpha').sessionRef);
  const refA=lookup(one.id).sessionRef, refB=lookup(two.id).sessionRef;
  const resolve=(taskId,ref)=>reader.call('hub-office.resolve',{taskId,ref});
  assert(refA && refB && refA!==refB);
  const setWorker=(c,ref,backend)=>c.call('hub-office.worker',{ref,backend});
  assert.equal(shot.sessions.find(s=>s.ref===refB).backend,'codex');
  for(const c of [reader,writer,guest]) assert(!(await setWorker(c,refB,'cursor')).ok);
  assert(!(await setWorker(owner,refA,'cursor')).ok);
  assert(!(await setWorker(owner,refB,'shell')).ok);
  assert((await setWorker(owner,refB,'cursor')).ok);
  assert.equal((await getShot()).sessions.find(s=>s.ref===refB).backend,'cursor');
  assert((await setWorker(owner,refB,'codex')).ok);
  console.log('Only admins select an explicit worker, with no execution');

  assert.deepEqual((await resolve(one.id,refA)).payload,{agentId:'main',sessionKey:'agent:main:agenthub-check'});
  assert.deepEqual((await resolve(two.id,refB)).payload,{agentId:'main',sessionKey:'agent:main:parallel'});
  assert(!(await resolve(one.id,refB)).ok);
  assert(!(await resolve(outside.id,refA)).ok);
  assert(!(await guest.call('hub-office.resolve',{taskId:one.id,ref:refA})).ok);
  const rebind=key=>request(owner,'workboard.cards.update',{id:one.id,patch:{sessionKey:key}});
  await rebind('agent:main:parallel');
  assert(!(await resolve(one.id,refA)).ok);
  assert.equal(lookup(one.id,(await getShot()).tasks).sessionRef,refB);
  await rebind('agent:main:agenthub-check');
  console.log('Same-label sessions, precise task routing, stale link and hidden target denial OK');
  const fs=await import('node:fs');
  const state='/work/home/.openclaw-agenthub';
  const key='agent:main:agenthub-check';
  const rows=(await request(reader,'workboard.sessionsBoard.read',{boardId:'team'})).sessions;
  const modelPath=state+'/hub-office-models.json';
  const report={collectedAt:Date.now(),samples:20,flagged:3,private:'never-visible',
    projects:[{group:'mono_depth',model:'Sample',stages:[2,4]}],
    runs:[{run:901,step:200,raw:.2,rmse:1,affine:.05,normal:.12,severe:.65}]};
  const save=id=>fs.writeFileSync(modelPath,JSON.stringify({sessionKey:key,sessionId:id,taskId:one.id,report}),{mode:0o600});
  save('obsolete');
  assert.equal((await getShot()).models,null);
  save(rows.find(s=>s.key===key).sessionId);
  const models=(await getShot()).models;
  assert.equal(models.runs.length,1);
  assert(!JSON.stringify(models).includes('never-visible'));
  console.log('Model view bound to current card and session ID, raw fields excluded');
  if(fs.existsSync('/bridge/report.json')){
    Object.assign(report,JSON.parse(fs.readFileSync('/bridge/report.json','utf8')));
    save(rows.find(s=>s.key===key).sessionId);
  }
  const sample=await request(owner,'sessions.create',{key:'agent:main:empty-project',agentId:'main',label:'AgentHub sandbox project'});
  assert(sample.key==='agent:main:empty-project' && !sample.runId);
  assert.equal(one.status,'backlog');
  console.log('Native empty session creation and backlog card OK');
  const home=async c=>(await request(c,'lab.home')).view;
  assert.equal(await home(owner),'office2d');
  await request(owner,'lab.remember',{view:'tasks'});
  assert.equal(await home(writer),'office2d');
  await request(writer,'lab.remember',{view:'office3d'});
  assert.equal(await home(owner),'tasks');
  assert.equal((await reader.call('lab.remember',{view:'tasks'})).error.code,'FORBIDDEN');
  assert.equal((await owner.call('lab.remember',{view:'https://example.org'})).ok,false);
  assert.equal((await owner.call('lab.remember',{view:'tasks',profile:b.profile})).ok,false);
  const second=await connect('owner',['operator.admin']);
  try {
    assert.equal(await home(second),'tasks');
    await request(second,'lab.remember',{view:'sessions'});
    assert.equal(await home(owner),'sessions');
    assert.equal(await home(writer),'office3d');
    assert.equal(await home(reader),'office2d');
  } finally {second.ws.close()}
  console.log('Default 2D, remembered selection, reconnect, account separation and invalid inputs OK');
} finally {
  for(const c of [reader,owner,writer,guest]) c.ws.close();
}
const writer2 = await connect('writer',['operator.write']);
const reader2 = await connect('reader',['operator.read']);
try {
  const snapshot = c=>request(c,'hub-office.snapshot');
  const shot = await snapshot(reader2);
  assert.equal(shot.view,'office2d');
  assert.equal(shot.tasks.length,4);
  assert.equal(shot.sessions.length,2);
  const target=await request(reader2,"hub-office.resolve",{ref:shot.tasks.find(t=>t.title==="Linked A").sessionRef});
  assert.deepEqual(target,{agentId:"main",sessionKey:"agent:main:agenthub-check"});
  assert.equal((await reader2.call('hub-office.remember',{view:'tasks'})).ok,false);
  await request(writer2,'hub-office.remember',{view:'tasks'});
  assert.equal((await snapshot(writer2)).view,'tasks');
  assert.equal((await snapshot(reader2)).view,'office2d');
  assert.equal((await writer2.call('hub-office.remember',{view:'office3d'})).ok,false);
  assert.equal((await reader2.call('hub-office.snapshot',{boardId:'beta'})).ok,false);
  assert.equal((await writer2.call('hub-office.resolve',{ref:'a'.repeat(64)})).ok,false);
  console.log('Office plugin snapshot, filtering, preference scopes and invalid references OK');
} finally {writer2.ws.close();reader2.ws.close()}
