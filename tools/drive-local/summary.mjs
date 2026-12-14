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

const tool = {name:'drive_backup_summary',description:'Local audit totals only. No file names, tokens or write access. Counts are historical, not approval to delete.',
  inputSchema:{type:'object',properties:{},additionalProperties:false},
  annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}};
import {statfsSync, statSync} from 'node:fs';
const names = {
 td_verify_backup:'Recalcular SHA-256 de la muestra de 1 MiB y su restauración nativa local',
 td_list_folders:'Presencia de las trece carpetas previstas en la última comprobación de T',
 td_search:'Buscar candidatos del inventario por categoría o unidad sin revelar nombres',
 td_list_files:'Candidatos del inventario local por identificador anónimo, hasta 25',
 td_health:'Disponibilidad de la unidad y cuota local',
 td_inventory:'Metadatos agregados por unidad y tipo',
 td_storage_summary:'Espacio y consumo semanal',
 td_backup_status:'Comprobaciones históricas por SHA-256',
 td_space_report:'Espacio disponible en C y candidatos',
 td_transfer_status:'Contadores semanales y operaciones sin resolver',
 td_pending_actions:'Revisión pendiente sin autorización de limpieza',
 td_error_report:'Discrepancias y resultados sin confirmar',
 td_find_duplicates:'Posibles duplicados por tamaño y extensión'
};
const filters={type:'object',additionalProperties:false,properties:{
 drive:{type:'string',enum:['C','G','H']},category:{type:'string',enum:['video','foto','audio','paquete','documento','otros']},
 offset:{type:'integer',minimum:0,maximum:1000000}}};
const registry = [tool,...Object.entries(names).map(([name,description])=>({...tool,name,description,
 inputSchema:['td_search','td_list_files'].includes(name)?filters:tool.inputSchema}))];
function report(name,args={}){
 if(!args || typeof args!=='object'||Array.isArray(args))throw Error();
 const schema=registry.find(t=>t.name===name).inputSchema;
 for(const k of Object.keys(args)){
  if(!Object.hasOwn(schema.properties,k))throw Error();
  const rule=schema.properties[k];
  if(rule.enum?!rule.enum.includes(args[k]):!Number.isSafeInteger(args[k])||args[k]<0||args[k]>rule.maximum)throw Error();
 }
 if(process.platform!=='win32')return views.get(name)[1](summary());
 if(name==='td_verify_backup'){
  const hash=path=>createHash('sha256').update(readFileSync(path)).digest('hex').toUpperCase();
  const src=journalPath('Synthetic/td-pilot-1-MiB.bin');
  const dst=journalPath('restore');
  if(lstatSync(src).size!==1048576||lstatSync(dst).size!==1048576)throw Error();
  const digest=hash(src);
  const receipt=readFileSync(journalPath('Synthetic/td-pilot-1-MiB.bin.sha256'),'utf8').trim();
  return {bytes:1048576,localMatch:digest===receipt&&digest===hash(dst),liveTelegramCheck:false};
 }
 if(name==='td_list_folders'){
  const r=JSON.parse(readFileSync(journalPath('folders.json'),'utf8'));
  if(!Array.isArray(r.present)||r.present.length!==13||r.present.some(x=>typeof x!=='boolean'))throw Error();
  return {utc:Number(r.utc),folders:r.present.map((present,i)=>({number:i+1,present}))};
 }
 if(schema===filters){
  const items=JSON.parse(readFileSync(journalPath('items.json'),'utf8'));
  const offset=args.offset??0;
  return items.filter(x=>(!args.drive||args.drive===x.drive)&&(!args.category||args.category===x.category))
   .slice(offset,offset+25).map(({id,drive,bytes,category})=>{
    if(typeof id!=='string'||!/^[a-f0-9]{64}$/.test(id)||!filters.properties.drive.enum.includes(drive)||
       !Number.isSafeInteger(bytes)||!filters.properties.category.enum.includes(category))throw Error();
    return {id,drive,bytes,category};
   });
 }
 if(name===tool.name || name==='td_backup_status')return summary();
 if(name==='td_error_report'){
  const {mismatch,uncertain}=summary();
  return {mismatch,uncertain};
 }
 if(name==='td_inventory'||name==='td_find_duplicates'||name==='td_pending_actions'||name==='td_space_report'){
  const inv=JSON.parse(readFileSync(journalPath('inventory.json'),'utf8'));
  const categories={};
  for(const [key,value] of Object.entries(inv.categories)){
   if(!/^[CGH]_(video|foto|audio|paquete|documento|otros)$/.test(key))throw Error();
   categories[key]={files:Number(value.files),logical:Number(value.logical),large:Number(value.large),offline:Number(value.offline)};
  }
  const candidates=Number(inv.candidates);
  if(name==='td_inventory')return {categories,candidates,utc:Number(inv.utc),errors:Number(inv.errors)};
  if(name==='td_find_duplicates')return {possibleFiles:Number(inv.possibleFiles),confirmed:false};
  if(name==='td_pending_actions')return {requiresIndependentRecovery:summary().legacyMatches+summary().webdavMatched-(summary().independentRecovery==='native-1MiB-local-match'?1:0),candidates,cleanupAuthorized:false,unresolved:summary().uncertain};
  const fs=statfsSync('C:/');
  return {freeBytes:fs.bavail*fs.bsize,candidates};
 }
 const b=JSON.parse(readFileSync(journalPath('bandwidth.json'),'utf8'));
 const usage={weekly:b.period==='weekly',limit:Number(b.limit_bytes),up:Number(b.up_bytes),down:Number(b.down_bytes)};
 if(name==='td_transfer_status')return {...usage,uploadReserved:summary().uploadReserved,downloadReserved:summary().downloadReserved,unresolved:summary().uncertain};
 if(name==='td_storage_summary')return {...usage,...report('td_space_report')};
 let accessible=false;
 try{accessible=statSync('T:/').isDirectory()}catch{}
 return {accessible,weekly:usage.weekly,limit:usage.limit};
}

function journalPath(name='events.jsonl'){
 const win=process.platform==='win32';
 const root=win?process.env.LOCALAPPDATA:process.env.XDG_DATA_HOME;
 if(!root||resolve(root)!==root)throw Error();
 if(win&&(!/^C:\\[^:*?"<>|/]+$/i.test(root)||
    root.toLowerCase()!==join(process.env.USERPROFILE,'AppData','Local').toLowerCase()))throw Error();
 const file=name==='restore'?join(process.env.USERPROFILE,'Downloads','td-pilot-1-MiB.bin'):name==='bandwidth.json'?join(process.env.USERPROFILE,'AppData','Roaming','com.cameronamer.telegramdrive',name):join(root,'DriveLocal',name);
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
 if(process.platform==='win32'){out.uploadReserved+=2*1024**2;out.downloadReserved+=1700*1024**2;
  try{if(report('td_verify_backup').localMatch)out.independentRecovery='native-1MiB-local-match'}catch{}}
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
  else if(req.method==='tools/list')res.result={tools:registry};
  else if(req.method==='tools/call' && registry.some(t=>t.name===req.params?.name) &&
    (req.params.arguments===undefined || (req.params.arguments && typeof req.params.arguments==='object' && !Array.isArray(req.params.arguments) && (!Object.keys(req.params.arguments).length || ['td_search','td_list_files'].includes(req.params.name))))){
   try{res.result={content:[{type:'text',text:JSON.stringify(report(req.params.name,req.params.arguments))}]}}
   catch{res.result={isError:true,content:[{type:'text',text:'Registro ausente o inválido'}]}}
  }else res.error={code:-32601,message:'Operación no disponible'};
  console.log(JSON.stringify(res));
 }
}
