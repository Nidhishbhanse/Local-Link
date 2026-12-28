const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync(__dirname + '/index.html', 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes = new Map();
function element(id) {
  if (!nodes.has(id)) nodes.set(id, {
    hidden: true, disabled: false, textContent: '', value: '',
    classList: { toggle() {}, add() {}, remove() {} },
    removeAttribute(key) { delete this[key]; }
  });
  return nodes.get(id);
}
let now = 0, xhr;
class MockXHR {
  constructor() { this.upload = {}; xhr = this; }
  open(method, url) { assert.equal(method, 'POST'); assert.equal(url, '/upload'); }
  send(body) { assert.ok(body); }
}
const ctx = vm.createContext({
  document: { getElementById: element },
  performance: { now: () => now },
  XMLHttpRequest: MockXHR,
  FormData: class { append() {} },
  fetch: () => new Promise(() => {}),
});
vm.runInContext(script, ctx);
const call = code => vm.runInContext(code, ctx);
(async () => {
  assert.equal(call('formatDuration(65)'), '1m 5s');
  assert.equal(call('formatDuration(Infinity)'), 'Estimating…');
  call("resetMeter({name:'sample.bin',size:1024},0,2)");
  assert.equal(element('activeFile').textContent, '1 / 2 · sample.bin');
  assert.equal(element('progress').value, 0);
  const upload = call("upload({name:'sample.bin',size:1024},0,2)");
  now = 1000;
  xhr.upload.onprogress({lengthComputable:true,loaded:512,total:1024});
  assert.equal(element('percent').textContent, '50%');
  assert.equal(element('bytes').textContent, '512 B / 1.0 KiB');
  assert.equal(element('speed').textContent, '512 B/s');
  assert.equal(element('eta').textContent, '1s remaining');
  xhr.upload.onload();
  assert.equal(element('eta').textContent, 'Waiting for server…');
  xhr.status = 201; xhr.onload(); await upload;
  const fail = call("upload({name:'duplicate.bin',size:1},1,2)");
  xhr.status=409; xhr.responseText=JSON.stringify({detail:'A file with that name already exists'}); xhr.onload();
  await assert.rejects(fail,/already exists/);
  const unknown = call("upload({name:'empty.txt',size:0},0,1)");
  xhr.upload.onprogress({lengthComputable:false,loaded:0,total:0});
  assert.equal(element('percent').textContent,'Uploading…');
  xhr.upload.onload(); assert.equal(element('bytes').textContent,'0 B / 0 B');
  xhr.status=201; xhr.onload(); await unknown;
  const batch=call("send([{name:'one.txt',size:10},{name:'two.txt',size:20}])");
  assert.equal(element('choose').disabled,true);
  xhr.status=201; xhr.onload(); await new Promise(setImmediate);
  assert.equal(element('activeFile').textContent,'2 / 2 · two.txt');
  xhr.onerror(); await batch;
  assert.match(element('transfer').textContent,/1\/2 files uploaded.*Network connection failed/);
  assert.equal(element('choose').disabled,false);
  assert.equal(element('disconnect').disabled,false);
  assert.equal(element('meter').hidden,true);
  console.log('PASS: progress, speed, ETA, saved state, duplicate error, unknown length, empty file, mixed-result batch');
})().catch(error=>{console.error(error);process.exitCode=1;});
