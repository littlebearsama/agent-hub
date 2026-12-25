import {dispatchGatewayMethod as dispatch} from 'openclaw/plugin-sdk/gateway-method-runtime';
import {getGatewayRequestAuthorityV1} from 'openclaw/plugin-sdk/gateway-request-authority';
import {resolveStateDir} from 'openclaw/plugin-sdk/state-paths';
import {DatabaseSync} from 'node:sqlite';
import {join} from 'node:path';
import {reference,visibleSessions,linkTasks,resolveTarget} from './links.mjs';
import {readModels} from './models.mjs';

const views = new Set(['office2d','tasks','sessions','models']);

async function readBoard(auth, method, boardId, field) {
  const rows = [];
  let after, revision;
  // Discard partial results when the board changes during a paged read.
  for (let page=0; page<50; page++) {
    auth.assertCurrent();
    const {ok,payload} = await dispatch(method, {boardId,...(after ? {after} : {})});
    auth.assertCurrent();
    if (!ok || !Array.isArray(payload?.[field]) ||
        !(field==='sessions' ? payload.board?.id===boardId : payload.boards?.some(b=>b.id===boardId)) ||
        (page && revision!==payload.revision)) throw Error('Board unavailable');
    revision = payload.revision;
    rows.push(...payload[field]);
    after = payload.nextCursor;
    if (!after) return rows;
  }
  throw Error('Board limit');
}

export default {
  id:'hub-office',
  register(api) {
    const config = api.pluginConfig;
    // One project for the existing private owner Gateway. No client-selected board or identity.
    const allowed = new Set(config?.sessions);
    const workers = new Set(config?.workers);
    // One project on a single-owner gateway. This selection cannot launch a job.
    function backend(auth, row, value){
      if(!workers.has(row.key)) return {};
      auth.assertCurrent();
      const db=new DatabaseSync(join(resolveStateDir(),'hub-office.sqlite'));
      try{
        db.exec('create table if not exists workers (ref text primary key, backend text not null)');
        const ref=reference(row);
        if(value) db.prepare('insert or replace into workers values (?, ?)').run(ref,value);
        const saved=db.prepare('select backend from workers where ref=?').get(ref);
        return {backend:saved?.backend==='cursor'?'cursor':'codex',canSelect:auth.scopes.includes('operator.admin')};
      }finally{db.close()}
    }
    function preferences(auth, view) {
      auth.assertCurrent();
      const db = new DatabaseSync(join(resolveStateDir(),'hub-office.sqlite'));
      try {
        db.exec('create table if not exists preferences (profile text primary key, view text not null)');
        if (view) db.prepare('insert or replace into preferences values (?, ?)').run(auth.personProfileId,view);
        const saved = db.prepare('select view from preferences where profile=?').get(auth.personProfileId)?.view;
        return views.has(saved) ? saved : 'office2d';
      } finally {db.close()}
    }
    async function visible(auth) {
      const rows = await readBoard(auth,'workboard.sessionsBoard.read',config.team,'sessions');
      return visibleSessions(rows,allowed);
    }
    async function project(auth) {
      const cards = await readBoard(auth,'workboard.cards.list',config.cards,'cards');
      const sessions = await visible(auth);
      const tasks = linkTasks(cards,config.cards,sessions);
      return {tasks,sessions};
    }
    function models({tasks,sessions}){
      return readModels(join(resolveStateDir(),'hub-office-models.json'),tasks,sessions);
    }
    function method(name, scope, validate, run) {
      api.registerGatewayMethod('hub-office.'+name, async ({params,respond})=>{
        const auth = getGatewayRequestAuthorityV1();
        if (!auth?.personProfileId || !config || !validate(params)) {
          return respond(false,undefined,{code:'FORBIDDEN',message:'Unavailable'});
        }
        try {
          auth.assertCurrent();
          const result = await run(auth,params);
          auth.assertCurrent();
          respond(true,result);
        } catch {
          respond(false,undefined,{code:'UNAVAILABLE',message:'Office data unavailable'});
        }
      },{scope});
    }
    method('snapshot','operator.read', p=>!Object.keys(p).length, async auth=>{
      const {tasks,sessions} = await project(auth);
      return {
        version:1, view:preferences(auth),
        tasks, models:models({tasks,sessions}),
        sessions:sessions.map(s=>({ref:reference(s),agent:s.agentId,label:s.label || s.agentId,
          run:s.run,lastActivityAt:s.lastActivityAt,...backend(auth,s)})),
      };
    });
    method('worker','operator.admin',p=>Object.keys(p).length===2 &&
      /^[a-f0-9]{64}$/.test(p.ref) && ['codex','cursor'].includes(p.backend),
      async (auth,p)=>{
        const row=(await visible(auth)).find(s=>reference(s)===p.ref);
        if(!row || !workers.has(row.key) || !auth.scopes.includes('operator.admin')) throw Error('Unavailable');
        return backend(auth,row,p.backend);
      });
    method('remember','operator.write',p=>Object.keys(p).length===1 && views.has(p.view),
      async (auth,p)=>{
        if(p.view==='models' && !models(await project(auth))) throw Error('Unavailable');
        return {view:preferences(auth,p.view)};
      });
    method('resolve','operator.read',p=>typeof p.ref==='string' && /^[a-f0-9]{64}$/.test(p.ref) &&
      (Object.keys(p).length===1 || (Object.keys(p).length===2 && typeof p.taskId==='string' && !!p.taskId)),
      async (auth,p)=>{
        if(!p.taskId) return resolveTarget([],await visible(auth),p);
        const {tasks,sessions} = await project(auth);
        return resolveTarget(tasks,sessions,p);
      });
  },
};
