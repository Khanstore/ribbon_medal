import assert from "node:assert/strict";
import {readFileSync} from "node:fs";

const src = readFileSync(new URL("../static/src/components/rm_bulk_prepare/rm_bulk_prepare.js",import.meta.url),"utf8")
    .replace(/^import .*;$/gm,"").split("registry.category")[0];
const Page = new Function("Component",src+"\nreturn BulkPreparation;")(class {});
const page = new Page();
page.state = {cursor:4,attempted:1,total:4};
page.props = {action:{params:{bulk_id:31}}};
let saved=4, calls=0, exits=0;
page.backToOrder = () => exits++;
page.orm = {call:async (model,method,args) => {
    calls++;
    assert.deepEqual(args[0],[31]);
    if (calls===1) {
        saved=6;
        throw Error("Response lost after commit");
    }
    if (args[1] === saved) saved=0;
    return {cursor:saved, attempted:saved ? 2:4,total:4};
}};
await page.prepare();
assert.equal(page.percent,25);
assert(page.state.failed);
await Promise.all([page.prepare(),page.prepare()]);
assert.equal(exits,1);
assert.equal(calls,3);
assert.equal(page.percent,100);
page.state.cursor=9;
page.orm.call=async () => ({cursor:9});
await page.prepare();
assert(page.state.failed);
assert.equal(exits,1);
console.log("Retry, double-click and no-progress guards passed");
