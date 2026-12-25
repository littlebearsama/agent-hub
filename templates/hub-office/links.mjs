import {createHash} from 'node:crypto';

export const reference = row =>
  createHash('sha256').update(JSON.stringify([row.key,row.sessionId])).digest('hex');

function unique(rows, field) {
  const map=new Map();
  for(const row of rows){
    const key=row[field];
    if(typeof key==='string' && key) map.set(key,map.has(key)?null:row);
  }
  return [...map.values()].filter(Boolean);
}

// Restrict the native response before deriving labels, counts or navigation.
export function visibleSessions(rows, allowed){
  return unique(rows,'key').filter(s=> !s.archived && typeof s.sessionId==='string' &&
    s.sessionId && allowed.has(s.key) && s.key.split(':')[1]===s.agentId);
}

export function linkTasks(cards,boardId,sessions){
  const byKey=new Map(sessions.map(s=>[s.key,s]));
  return unique(cards,'id').filter(c=>c.metadata?.automation?.boardId===boardId &&
    !c.archived && !c.metadata?.archivedAt).map(c=>{
    const task={id:c.id,title:c.title,status:c.status};
    const row=byKey.get(c.sessionKey ?? c.execution?.sessionKey);
    if(!row) return task;
    // A conflicting execution record must never silently redirect a card.
    for(const record of [c,c.execution]){
      if(!record) continue;
      for(const [field,value] of [['agentId',row.agentId],['sessionKey',row.key],['sessionId',row.sessionId]]){
        if(record[field]!=null && record[field]!==value) return task;
      }
    }
    return {...task,sessionRef:reference(row)};
  });
}

export function resolveTarget(tasks,sessions,{ref,taskId}){
  const row=sessions.find(s=>reference(s)===ref);
  if(!row || (taskId!==undefined && !tasks.some(t=>t.id===taskId && t.sessionRef===ref))){
    throw Error('Session unavailable');
  }
  return {sessionKey:row.key,agentId:row.agentId};
}
