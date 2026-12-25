import {lstatSync,readFileSync} from 'node:fs';
import {reference} from './links.mjs';

// Optional private snapshot. No user-provided paths, remote commands or raw JSON in the RPC.
const natural=n=>Number.isSafeInteger(n) && n>0;
const score=n=>Number.isFinite(n) && n>=0;
const name=s=>typeof s==='string' && /^[a-zA-Z0-9_.-]{1,90}$/.test(s);
export function readModels(path,tasks,sessions){
  try{
    const stat=lstatSync(path);
    if(!stat.isFile() || stat.size>256*1024 || (stat.mode & 0o077)) return null;
    const {taskId,sessionId,sessionKey,report}=JSON.parse(readFileSync(path,'utf8'));
    const task=tasks.find(t=>t.id===taskId);
    if(!task?.sessionRef || !sessions.some(s=>s.key===sessionKey &&
        s.sessionId===sessionId && reference(s)===task.sessionRef)) return null;
    const {collectedAt,projects,runs,samples,flagged}=report;
    if(!natural(collectedAt) || !natural(samples) || !natural(flagged) || flagged>=samples ||
       !Array.isArray(projects) || !projects.length || !Array.isArray(runs) || !runs.length) return null;
    return {taskId,collectedAt,samples,flagged,
      projects:projects.map(({group,model,stages})=>{
        if(!name(group)||!name(model)||!Array.isArray(stages)||
           !stages.every(n=>natural(n) && n<=12)) throw Error();
        return {group,model,stages};
      }),
      runs:runs.map(({run,step,raw,rmse,affine,normal,severe})=>{
        if(!natural(run)||!natural(step)||![raw,rmse,affine,normal,severe].every(score)) throw Error();
        return {run,step,raw,rmse,affine,normal,severe};
      })};
  }catch{return null}
}
