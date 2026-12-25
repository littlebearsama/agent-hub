import test from 'node:test';
import assert from 'node:assert/strict';
import {visibleSessions,linkTasks,resolveTarget,reference} from '../../templates/hub-office/links.mjs';

const key='agent:main:one';
const row={key,agentId:'main',sessionId:'initial'};
const allowed=new Set([key]);
const base={id:'a',title:'Task',status:'backlog',metadata:{automation:{boardId:'alpha'}}};
const card={...base,sessionKey:key,agentId:'main'};
const ref=reference(row);
const query={taskId:'a',ref};

test('Explicit execution fallback and same agent navigation',()=>{
  const tasks=linkTasks([{...base,execution:{sessionKey:key}}],'alpha',[row]);
  assert.equal(tasks[0].sessionRef,ref);
  assert.deepEqual(resolveTarget(tasks,[row],query),{sessionKey:key,agentId:'main'});
});
test('A hidden, duplicate, revoked, replaced or archived session invalidates old targets',()=>{
  for(const sessions of [[],[row,row],[{...row,archived:true}],[{...row,sessionId:'new'}],
    [{...row,agentId:'elsewhere'}],visibleSessions([row],new Set())]){
    const rows=visibleSessions(sessions,allowed);
    const tasks=linkTasks([card],'alpha',rows);
    assert.throws(()=>resolveTarget(tasks,rows,query));
  }
});
test('Do not infer links or resolve ambiguous cards',()=>{
  for(const cards of [[base],[card,card],[{...card,agentId:'other'}],[{...card,execution:{sessionKey:'other'}}],
    [{...card,execution:{sessionId:'previous'}}],[{...card,metadata:{automation:{boardId:'beta'}}}],
    [{...card,metadata:{...base.metadata,archivedAt:1}}]]){
    const tasks=linkTasks(cards,'alpha',[row]);
    assert(!tasks.some(t=>t.sessionRef));
    assert.throws(()=>resolveTarget(tasks,[row],query));
  }
});
