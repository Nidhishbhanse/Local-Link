const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const html=fs.readFileSync(__dirname+'/index.html','utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes=new Map();
function el(id){
  if(!nodes.has(id))nodes.set(id,{hidden:true,disabled:false,textContent:'',value:'',
    classList:{toggle(){},add(){},remove(){}},removeAttribute(k){delete this[k]}});
  return nodes.get(id);
}
let now=0, response, received, revoked=[];
const ctx=vm.createContext({
  document:{getElementById:el},
  performance:{now:()=>now},
  fetch:path=>path.startsWith('/download/')?Promise.resolve(response):new Promise(()=>{}),
  Blob,
  URL:{createObjectURL:blob=>{received=blob;return 'blob:test'},revokeObjectURL:url=>revoked.push(url)}
});
vm.runInContext(script,ctx);
const call=code=>vm.runInContext(code,ctx);
function mock({parts=[],length=null,status=200,fail=false,onRead=null}={}){
  let i=0,cancelled=false;
  const reader={async read(){
    if(onRead)onRead(i);
    if(fail)throw Error('Network interrupted');
    if(i===parts.length)return {done:true};
    now+=1000;return {done:false,value:parts[i++]};
  },async cancel(){cancelled=true},releaseLock(){}};
  response={ok:status===200,status,headers:{get:()=>length},body:{getReader:()=>reader,async cancel(){cancelled=true}}};
  return ()=>cancelled;
}
(async()=>{
  mock({length:'4',parts:[new Uint8Array([1,2]),new Uint8Array([3,4])],onRead:i=>{if(i===1){assert.equal(el('downloadPercent').textContent,'50%');assert.equal(el('downloadEta').textContent,'1s remaining');}}});
  const running=call("downloadTracked({name:'test.bin',size_bytes:4})");
  await running;
  assert.equal(el('downloadPercent').textContent,'100%');
  assert.equal(el('downloadEta').textContent,'Ready to save');
  assert.equal(el('downloadSpeed').textContent,'2 B/s');
  assert.deepEqual([...new Uint8Array(await received.arrayBuffer())],[1,2,3,4]);
  assert.equal(el('saveDownload').download,'test.bin');
  assert.equal(el('saveDownload').hidden,false);
  mock({length:'4',parts:[new Uint8Array([1,2])]});
  await call("downloadTracked({name:'short.bin'})");
  assert.match(el('downloadMessage').textContent,/incomplete/);
  assert.equal(el('saveDownload').hidden,true);
  assert.deepEqual(revoked,['blob:test']);
  mock({length:null,parts:[new Uint8Array([5])]});
  await call("downloadTracked({name:'unknown.bin'})");
  assert.equal(el('saveDownload').hidden,false);
  assert.equal(received.size,1);
  mock({length:'0'});
  await call("downloadTracked({name:'empty.bin'})");
  assert.equal(received.size,0);
  const cancelled=mock({length:String(101*1024*1024)});
  await call("downloadTracked({name:'large.bin'})");
  assert.equal(cancelled(),true);
  assert.match(el('downloadMessage').textContent,/Direct download/);
  const over=mock({parts:[{byteLength:101*1024*1024}]});
  await call("downloadTracked({name:'unknown-large.bin'})");
  assert.equal(over(),true);
  assert.equal(el('saveDownload').hidden,true);
  mock({status:401});
  await call("downloadTracked({name:'private.bin'})");
  assert.match(el('downloadMessage').textContent,/401/);
  mock({fail:true});
  await call("downloadTracked({name:'interrupted.bin'})");
  assert.match(el('downloadMessage').textContent,/Network interrupted/);
  assert.equal(el('choose').disabled,false);
  assert.equal(el('disconnect').disabled,false);
  console.log('PASS: download bytes, speed, save handoff, incomplete, unknown length, empty, size limits, authorization and network errors');
})().catch(e=>{console.error(e);process.exitCode=1});
