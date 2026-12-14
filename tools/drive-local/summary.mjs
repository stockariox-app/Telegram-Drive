// Local stdio only. Never accepts a path, URL, credentials or action from the client.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
const tool = {name:'drive_backup_summary',description:'Local audit totals only. No file names, tokens or write access. Counts are historical, not approval to delete.',
  inputSchema:{type:'object',properties:{},additionalProperties:false},
  annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}};
import {statfsSync, statSync} from 'node:fs';
const names = {
 td_search:'Buscar candidatos del inventario por categor韆 o unidad sin revelar nombres',
 td_list_files:'Candidatos del inventario local por identificador an髇imo, hasta 25',
 td_health:'Disponibilidad de la unidad y cuota local',
 td_inventory:'Metadatos agregados por unidad y tipo',
 td_storage_summary:'Espacio y consumo semanal',
 td_backup_status:'Comprobaciones hist贸ricas por SHA-256',
 td_space_report:'Espacio disponible en C y candidatos',
 td_transfer_status:'Contadores semanales y operaciones sin resolver',
 td_pending_actions:'Revisi贸n pendiente sin autorizaci贸n de limpieza',
 td_error_report:'Discrepancias y resultados sin confirmar',
 td_find_duplicates:'Posibles duplicados por tama帽o y extensi贸n'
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
 const root=process.env.LOCALAPPDATA;
 if(schema===filters){
  const items=JSON.parse(readFileSync(join(root,'DriveLocal','items.json'),'utf8'));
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
  const inv=JSON.parse(readFileSync(join(root,'DriveLocal','inventory.json'),'utf8'));
  const categories={};
  for(const [key,value] of Object.entries(inv.categories)){
   if(!/^[CGH]_(video|foto|audio|paquete|documento|otros)$/.test(key))throw Error();
   categories[key]={files:Number(value.files),logical:Number(value.logical),large:Number(value.large),offline:Number(value.offline)};
  }
  const candidates=Number(inv.candidates);
  if(name==='td_inventory')return {categories,candidates,utc:Number(inv.utc),errors:Number(inv.errors)};
  if(name==='td_find_duplicates')return {possibleFiles:Number(inv.possibleFiles),confirmed:false};
  if(name==='td_pending_actions')return {candidates,cleanupAuthorized:false,unresolved:summary().uncertain};
  const fs=statfsSync('C:/');
  return {freeBytes:fs.bavail*fs.bsize,candidates};
 }
 const b=JSON.parse(readFileSync(join(process.env.APPDATA,'com.cameronamer.telegramdrive','bandwidth.json'),'utf8'));
 const usage={weekly:b.period==='weekly',limit:Number(b.limit_bytes),up:Number(b.up_bytes),down:Number(b.down_bytes)};
 if(name==='td_transfer_status')return {...usage,unresolved:summary().uncertain};
 if(name==='td_storage_summary')return {...usage,...report('td_space_report')};
 let accessible=false;
 try{accessible=statSync('T:/').isDirectory()}catch{}
 return {accessible,weekly:usage.weekly,limit:usage.limit};
}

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
 try{console.log(JSON.stringify(summary()))}catch{console.error('No hay un registro v谩lido.');process.exitCode=1}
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
  else if(req.method==='tools/list')res.result={tools:registry};
  else if(req.method==='tools/call' && registry.some(t=>t.name===req.params?.name)){
   try{res.result={content:[{type:'text',text:JSON.stringify(report(req.params.name,req.params.arguments))}]}}
   catch{res.result={isError:true,content:[{type:'text',text:'Registro ausente o inv谩lido'}]}}
  }else res.error={code:-32601,message:'Operaci贸n no disponible'};
  console.log(JSON.stringify(res));
 }
}
