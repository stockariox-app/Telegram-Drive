// Private stdio. All tools read local aggregates only.
import { readFileSync, lstatSync, realpathSync } from 'node:fs';
import { join, parse, resolve, sep } from 'node:path';
import { createInterface } from 'node:readline';
import { createHash } from 'node:crypto';

const views = new Map([
 ['drive_backup_summary', ['Resumen histórico sin permisos de limpieza', s=>s]],
 ['td_health', ['Disponibilidad del diario local', ()=>({journal:'readable',telegram:'unknown',mount:'unknown'})]],
 ['td_storage_summary', ['Bytes lógicos del inventario y coincidencias WebDAV', s=>({inventoryBytes:s.lastInventoryLogicalBytes, matchedBytes:s.matchedBytes})]],
 ['td_inventory', ['Último inventario de videos locales', s=>({count:s.inventoryCount,logicalBytes:s.lastInventoryLogicalBytes})]],
 ['td_backup_status', ['Comparaciones locales y estados sin reconciliar', s=>s]],
 ['td_transfer_status', ['Reservas históricas del piloto, no consumo real del servidor', s=>({uploadReserved:s.uploadReserved,downloadReserved:s.downloadReserved,unresolved:s.uncertain})]],
 ['td_pending_actions', ['Revisión e intervención pendientes', s=>({requiresIndependentRecovery:s.webdavMatched+s.legacyMatches,uncertain:s.uncertain,mismatch:s.mismatch})]],
 ['td_error_report', ['Discrepancias y resultados inciertos', s=>({mismatch:s.mismatch,uncertain:s.uncertain})]],
]);
const tools=Array.from(views,([name,[description]])=>({name,description,
  inputSchema:{type:'object',properties:{},additionalProperties:false},
  annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}}));
function journalPath(){
 const win=process.platform==='win32';
 const root=win?process.env.LOCALAPPDATA:process.env.XDG_DATA_HOME;
 if(!root||resolve(root)!==root)throw Error();
 if(win&&(!/^C:\\[^:*?"<>|/]+$/i.test(root)||
    root.toLowerCase()!==join(process.env.USERPROFILE,'AppData','Local').toLowerCase()))throw Error();
 const file=join(root,'DriveLocal','events.jsonl');
 let part=parse(file).root;
 for(const segment of file.slice(part.length).split(sep)){
  part=join(part,segment);
  const stat=lstatSync(part);
  if(stat.isSymbolicLink() || (part===file?(!stat.isFile()||stat.nlink!==1||stat.size>16777216):!stat.isDirectory()))throw Error();
  if(realpathSync.native(part)!==part)throw Error();
 }
 return file;
}
function summary(){
 const events = new Map();
 const out={lastInventoryLogicalBytes:null,inventoryCount:null,legacyMatches:0,webdavMatched:0,matchedBytes:0,
   mismatch:0,uncertain:0,uploadReserved:0,downloadReserved:0,independentRecovery:'unknown'};
 const hash=/^[A-F0-9]{64}$/;
 for(const line of readFileSync(journalPath(),'utf8').split(/\r?\n/)){
  if(!line)continue;
  const row=JSON.parse(line);
  if(!Number.isSafeInteger(row.bytes)||row.bytes<0)throw Error();
  if(row.id==='inventory'&&row.status==='CANDIDATE'){
   out.lastInventoryLogicalBytes=row.bytes;
   out.inventoryCount=Number.isSafeInteger(row.count)&&row.count>=0?row.count:null;
   continue;
  }
  if(!hash.test(row.id)||!['VERIFIED','MATCHED','MISMATCH','UNCERTAIN','READING'].includes(row.status))throw Error();
  if(row.v===2){
   if(![row.account,row.destination,row.digest].every(x=>hash.test(x))||
      createHash('sha256').update(row.account+'|'+row.destination).digest('hex').toUpperCase()!==row.id)throw Error();
   if(row.status==='MATCHED'&&row.digest!==row.recovered)throw Error();
  }else if(['MATCHED','READING'].includes(row.status))throw Error();
  if(row.status==='UNCERTAIN')out.uploadReserved+=row.bytes;
  if(row.status==='READING')out.downloadReserved+=row.bytes;
  events.set(row.id,row);
 }
 for(const {status,bytes} of events.values()){
  if(status==='VERIFIED')out.legacyMatches++;
  if(status==='MATCHED'){out.webdavMatched++;out.matchedBytes+=bytes}
  if(status==='MISMATCH')out.mismatch++;
  if(status==='UNCERTAIN'||status==='READING')out.uncertain++;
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
     capabilities:{tools:{}},serverInfo:{name:'drive-local-audit',version:'0.2.0'}};
  }else if(req.method==='ping')res.result={};
  else if(req.method==='tools/list')res.result={tools};
  else if(req.method==='tools/call' && views.has(req.params?.name) &&
    (req.params.arguments===undefined || (req.params.arguments && typeof req.params.arguments==='object' && !Array.isArray(req.params.arguments) && !Object.keys(req.params.arguments).length))){
   try{res.result={content:[{type:'text',text:JSON.stringify(views.get(req.params.name)[1](summary()))}]}}
   catch{res.result={isError:true,content:[{type:'text',text:'Registro ausente o inválido'}]}}
  }else res.error={code:-32601,message:'Operación no disponible'};
  console.log(JSON.stringify(res));
 }
}
