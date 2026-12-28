// Pi native tool definitions; replace only their OS operations with the same worker.
import {execFileSync} from "node:child_process";
import {readFileSync, mkdtempSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join,relative,isAbsolute} from "node:path";
import {pathToFileURL,fileURLToPath} from "node:url";
import {randomUUID} from "node:crypto";
import assert from "node:assert/strict";
const cwd=process.cwd(), agentDir=mkdtempSync(join(tmpdir(),"pi-empty-"));
const root=join(process.env.APPDATA,"npm/node_modules/@earendil-works/pi-coding-agent");
const exe=fileURLToPath(new URL("../target/release/harness.exe",import.meta.url));
const version=JSON.parse(readFileSync(join(root,"package.json"),"utf8")).version;
assert.equal(version,"1.12.0");
process.env.PI_CODING_AGENT_DIR=agentDir;
const pi=await import(pathToFileURL(join(root,"dist/index.js")));
const trace=[];
function file(path){
  let p=relative(cwd,path).replaceAll("\\","/");
  if(isAbsolute(p)||p.split("/").includes("..")) throw Error("outside workspace");
  return p;
}
function tool(name,args){
  trace.push(name);
  return execFileSync(exe,["--tool",name,JSON.stringify(args)],{cwd,windowsHide:true,timeout:60000,stdio:["ignore","pipe","pipe"],maxBuffer:5<<20,encoding:"utf8"}).replace(/\r?\n$/,"");
}
const cache=new Map();
const operations={
  async access(p){cache.set(p,tool("read",{path:file(p)}))},
  async readFile(p){const text=cache.get(p)??tool("read",{path:file(p)}); cache.delete(p);return Buffer.from(text)},
  async mkdir(p){file(p)},
  async writeFile(p,text){
    const encoded=Buffer.from(JSON.stringify([file(p),text])).toString("base64");
    const py=`import pathlib,json,base64; p,t=json.loads(base64.b64decode("${encoded}")); f=pathlib.Path(p); f.parent.mkdir(parents=True,exist_ok=True); f.write_text(t,encoding="utf8")`;
    const result=tool("exec",{command:`python3 -I -c '${py}'`});
    if(!/^exit=0(?:\n|$)/.test(result)) throw Error(result);
  },
  async exec(command,dir,opts){
    const result=tool("exec",{command});
    const [,code,output]=/^exit=(-?\d+)([\s\S]*)$/.exec(result);
    opts.onData(Buffer.from(output.replace(/\n(?:stdout|stderr)\n/g,"\n").trimStart()));
    return {exitCode:Number(code)};
  }
};
const customTools=[pi.createReadToolDefinition,pi.createBashToolDefinition,pi.createEditToolDefinition,pi.createWriteToolDefinition].map(make=>make(cwd,{operations}));
const names=customTools.map(t=>t.name);
const modelId="deepseek-v4.1-flash", provider="go-bench";
const self=process.argv[2]==="--selftest";
let stage="setup",session;
async function main(){
  const runtime=await pi.ModelRuntime.create({authPath:join(agentDir,"auth.json"),modelsPath:null,modelsStorePath:join(agentDir,"models.db"),allowModelNetwork:false});
  runtime.registerProvider(provider,{api:"openai-completions",baseUrl:"https://opencode.ai/inference/go/openai/v1",
    headers:{"x-opencode-session":randomUUID()},models:[{id:modelId,name:modelId,reasoning:false,input:["text"],contextWindow:128000,maxTokens:4096,
    cost:{input:0,output:0,cacheRead:0,cacheWrite:0},compat:{maxTokensField:"max_tokens",supportsDeveloperRole:false}}]});
  await runtime.setRuntimeApiKey(provider,self?"offline-placeholder":await key());
  const model=runtime.getModel(provider,modelId); assert.equal(model.id,modelId);
  const settingsManager=pi.SettingsManager.inMemory({retry:{enabled:false}});
  const budgets=[];
  const budget=api=>{api.on("before_provider_request",event=>{
    const payload={...event.payload,max_tokens:4096};
    delete payload.max_completion_tokens;
    budgets.push(payload.max_tokens);
    return payload;
  })};
  const resourceLoader=new pi.DefaultResourceLoader({cwd,agentDir,settingsManager,extensionFactories:[budget],noExtensions:true,noSkills:true,noContextFiles:true,noPromptTemplates:true,noThemes:true});
  await resourceLoader.reload();
  ({session}=await pi.createAgentSession({cwd,agentDir,modelRuntime:runtime,model,resourceLoader,settingsManager,tools:names,customTools,sessionManager:pi.SessionManager.inMemory(cwd)}));
  assert.deepEqual(session.getActiveToolNames().sort(),[...names].sort());
  if(self){
    const [read,bash,edit,write]=customTools;
    const f="check-"+randomUUID()+".txt";
    await write.execute("w",{path:f,content:"hello"});
    assert.equal((await read.execute("r",{path:f})).content[0].text,"hello");
    await edit.execute("e",{path:f,edits:[{oldText:"hello",newText:"world"}]});
    const b=await bash.execute("b",{command:`test ! -e /mnt/c && cat ${f} && rm ${f}`});
    assert.equal(b.content[0].text.trim(),"world");
    await assert.rejects(operations.readFile(join(cwd,"..","other")),/outside/);
    console.log(JSON.stringify({version,names,trace,model:model.id}));return;
  }
  stage="inference";
  const turns=[];
  session.subscribe(e=>{
    if(e.type!=="message_end" || e.message.role!=="assistant")return;
    const m=e.message;
    turns.push({tokens:m.usage?.totalTokens,stop:m.stopReason,model:m.model});
    if(turns.length>=16 && m.stopReason==="toolUse")void session.abort();
  });
  await session.prompt(process.argv[2]);
  console.log(JSON.stringify({version,turns,trace,budgets}));
}
async function key(){
  const ps=join(process.env.SystemRoot,"System32/WindowsPowerShell/v1.0/powershell.exe");
  const code=`$ErrorActionPreference="Stop"; $s=ConvertTo-SecureString -String ([IO.File]::ReadAllText((Join-Path $env:LOCALAPPDATA "HarnessLocal/opencode-go.dpapi"))); $p=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($s); try{[Console]::Write([Runtime.InteropServices.Marshal]::PtrToStringBSTR($p))}finally{[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($p);$s.Dispose()}`;
  const data=execFileSync(ps,["-NoProfile","-NonInteractive","-Command",code],{stdio:["ignore","pipe","pipe"],windowsHide:true});
  try{return data.toString()}finally{data.fill(0)}
}
try{await main()}catch(e){console.error(self?e.stack:`failed: ${stage}`);process.exitCode=1}
finally{session?.dispose();rmSync(agentDir,{recursive:true,force:true})}
