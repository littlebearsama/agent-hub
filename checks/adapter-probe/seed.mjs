import {mkdirSync,writeFileSync} from 'node:fs';
import {randomUUID} from 'node:crypto';
if(process.env.AGENTHUB_ISOLATED_PROBE!=='1'||process.env.HOME!=='/work/home') throw Error('sandbox only');
const dir='/work/home/.openclaw-agenthub/agents/main/sessions';
mkdirSync(dir,{recursive:true});
const rows={};
for(const key of ['agenthub-check','parallel','unrelated']) {
  rows['agent:main:'+key]={sessionId:randomUUID(),label:key==='unrelated'?'unrelated':'Example team',updatedAt:Date.now()};
}
writeFileSync(dir+'/sessions.json',JSON.stringify(rows));
