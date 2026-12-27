import fs from 'node:fs';
import assert from 'node:assert/strict';
const code = fs.readFileSync(new URL("../static/src/utils/rack_ledger.js",import.meta.url),"utf8").replace(/^import .*$/gm,'');
const ledger=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
const personalRows=[{prb_id:[5,"BPM"],add_to_ribbon:false,award_year:2015},{prb_id:7,active:false}];
const missionRows=[{prb_id:[6,"UNAMID"],attachment_id:[10,"2"],add_to_mini_medal:false}];
const args={personalRows, missionRows,prbAttrs:{5:{default_attachment_id:9,ribbon_decoration_id:11},6:{default_attachment_id:12},7:{}}};
assert.deepEqual([...ledger.getReferencedPrbIds(personalRows,missionRows)],[5,7,6]);
const rows=ledger.computeMergedLedger(args);
assert.deepEqual(rows.map(x=>[x.source,x.award_id,x.attachment_id]),[['personal',5,9],['mission',6,10]]);
assert.equal(rows[0].add_to_ribbon,false);
assert.equal(rows[1].add_to_mini_medal,false);
assert.equal(ledger.computeMergedLedger({...args,excludedDecorationIds:[11]}).length,1);
console.log("Rack ledger JS OK");

let person = 1, force = 5, ids = [11,7];
const calls = [];
const services = {
    orm: {call: (model, method, args) => new Promise(resolve => calls.push({args,resolve}))},
};
const hook = new Function("useEnv","useState","onWillDestroy",
    code.replace(/^export /gm,"") + "\nreturn useRackLedgerContext;")(
    () => ({services}), state => state, () => {}
);
const widgets = Array.from({length:3}, () => hook(() => person, () => force, () => ids));
widgets.forEach(widget => assert.equal(widget.ensureFresh(), false));
assert.equal(calls.length,1);
assert.deepEqual(calls[0].args,[1,5,[7,11]]);
person=2;
widgets.forEach(widget => widget.ensureFresh());
assert.equal(calls.length,2);
calls[1].resolve({prb_attrs:{7:{id:7}},seniority_rules:[1],batch_rules:[2],excluded_decoration_ids:[3]});
await new Promise(setImmediate);
calls[0].resolve({prb_attrs:{9:{id:9}}});
await new Promise(setImmediate);
for (const w of widgets) {
    assert(w.ensureFresh());
    assert.deepEqual(w.state.prbAttrs,{7:{id:7}});
    assert.deepEqual(w.state.excludedDecorationIds,[3]);
    assert.deepEqual(w.state.seniorityRules,[1]);
    assert.deepEqual(w.state.batchRules,[2]);
}
force=false;
ids=[];
widgets.forEach(w => w.ensureFresh());
await new Promise(setImmediate);
widgets.forEach(w => assert.deepEqual(w.state.prbAttrs,{}));
console.log("Three widgets, one pending call per person. Stale response discarded.");
