// Local stdio only. Never accepts a path, URL, credentials or action from the client.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
const tool = {name:'drive_backup_summary',description:'Local audit totals only. No file names, tokens or write access. Counts are historical, not approval to delete.',
  inputSchema:{type:'object',properties:{},additionalProperties:false},
  annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}};
function summary(){
  const root = process.platform==='win32'?process.env.LOCALAPPDATA:process.env.XDG_DATA_HOME;
  if(!root) throw Error();
  const events = new Map();
  for (const line of readFileSync(join(root,'DriveLocal','events.jsonl'),'utf8').split(/\r?\n/)){
    if(!line) continue;
    const row=JSON.parse(line);
    if(!/^(inventory|[A-F0-9]{64})$/.test(row.id) || !Number.isSafeInteger(row.bytes) || row.bytes<0 ||
       !['CANDIDATE','VERIFIED','MISMATCH','UNCERTAIN'].includes(row.status)) throw Error();
    events.set(row.id,row);
  }
  const out={lastInventoryLogicalBytes:null,verified:0,verifiedBytes:0,mismatch:0,uncertain:0};
  for(const {status,bytes} of events.values()){
    if(status==='CANDIDATE') out.lastInventoryLogicalBytes=bytes;
    if(status==='VERIFIED'){out.verified++;out.verifiedBytes+=bytes}
    if(status==='MISMATCH')out.mismatch++;
    if(status==='UNCERTAIN')out.uncertain++;
  }
  return out;
}
if(process.argv.includes('--summary')){
 try{console.log(JSON.stringify(summary()))}catch{console.error('No hay un registro válido.');process.exitCode=1}
}else{
 for await (const line of createInterface({input:process.stdin})){
  let req;
  try{req=JSON.parse(line)}catch{continue}
  if(!req || req.jsonrpc!=='2.0'||req.id===undefined)continue;
  const res={jsonrpc:'2.0',id:req.id};
  if(req.method==='initialize'){
   const v=req.params?.protocolVersion;
   res.result={protocolVersion:['2024-11-05','2025-03-26','2025-06-18','2025-11-25'].includes(v)?v:'2025-06-18',
     capabilities:{tools:{}},serverInfo:{name:'drive-local-audit',version:'0.1.0'}};
  }else if(req.method==='ping')res.result={};
  else if(req.method==='tools/list')res.result={tools:[tool]};
  else if(req.method==='tools/call' && req.params?.name===tool.name && !Object.keys(req.params.arguments??{}).length){
   try{res.result={content:[{type:'text',text:JSON.stringify(summary())}]}}
   catch{res.result={isError:true,content:[{type:'text',text:'Registro ausente o inválido'}]}}
  }else res.error={code:-32601,message:'Operación no disponible'};
  console.log(JSON.stringify(res));
 }
}
