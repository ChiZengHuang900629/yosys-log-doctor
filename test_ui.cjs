const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const read = file => fs.readFileSync(__dirname+'/'+file,'utf8');
const app = read('app.js');
assert.doesNotMatch(app,/innerHTML|outerHTML|insertAdjacentHTML|document\.write|localStorage|sessionStorage|eval\(/);
assert.match(read('index.html'),/connect-src 'none'/);
const ctx = vm.createContext({});
vm.runInContext(read('catalog.js')+'\n'+app,ctx);
for (const item of JSON.parse(read('cases.json'))){
  const r = ctx.analyze(item.log);
  assert.equal(r.answer?.key??null,item.expected,item.id);
  if (r.answer) assert.equal(new URL(r.answer.url).hostname,'yosyshq.readthedocs.io');
}
const sample = 'Yosys 0.53\nWarning: Wire <img src=x onerror=alert(1)> has no driver.';
assert.equal(ctx.analyze(sample).answer.id,'undriven');
assert.equal(ctx.analyze('Yosys 0.40\nERROR: <script>alert(1)</script>').answer,null);
assert.equal(ctx.analyze('Yosys 0.53\nERROR: Unknown option\n> check -force-detailed-loop-check').answer,null);
console.log('Browser logic: 40 cases and boundary checks passed.');
