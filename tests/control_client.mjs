// Run with node tests/control_client.mjs. Exercise the client with stubbed Odoo services.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
const src=readFileSync(new URL("../static/src/components/rm_control/rm_control.js",import.meta.url),"utf8")
    .replace(/^import .*;$/gm,"").replace("export class","class").split("registry.category")[0];
const Control=new Function("Component","ConfirmationDialog",src+"\nreturn OrderControl;")(class {}, class {});
const c=new Control();
c.props={action:{}};
c.s={data:{},order:null,busy:false,term:"",page:0};
c.focus=()=>{};
const calls=[];
const roles={sales:true,production:true,delivery:true,manager:true};
c.orm={call:async (model,method,args)=>{
    calls.push(method);
    if (method==="rm_control_list") return {orders:args[0]==="017"?[{id:1},{id:2}]:[{id:42}]};
    if (method==="rm_control_detail") return {id:42,stage:"quote",roles,pending:1};
    return false;
}};
await c.query("all","017");
assert.equal(c.s.order,null);
await c.query("all","RM-42");
await c.query("all","RM-42");
assert.equal(c.s.order.id,42);
assert(!calls.includes("rm_control_run"));
assert(!c.jobs.some(j=>j.key==="confirm_start"));
c.s.order.needs_production=true;
assert(c.jobs.some(j=>j.key==="confirm_start"));
Object.assign(c.s.order,{stage:"production",pending:0,manufacturing:3,transfers:1});
assert.deepEqual(c.jobs.map(j=>j.key),["finish","both"]);
let dialog;
c.addDialog=(_view,data)=>{dialog=data;};
c.confirm("both");
assert(!calls.includes("rm_control_run"));
dialog.cancel();
assert(!calls.includes("rm_control_run"));
await Promise.all([dialog.confirm(),dialog.confirm()]);
assert.equal(calls.filter(v=>v==="rm_control_run").length,1);
Object.assign(c.s.order,{stage:"ready",pending:0,manufacturing:0,transfers:1});
assert.deepEqual(c.jobs.map(j=>j.key),["deliver"]);
c.s.order.stage="done";
assert.equal(c.jobs.length,0);
const baseCall=c.orm.call;
let opened;
c.orm.call=async (model,method,args)=>{
    if(method==="rm_control_run"){
        assert.equal(args[1],"finish");
        return {type:"ir.actions.act_window",res_model:"rm.control.shortage",res_id:27,target:"new"};
    }
    return baseCall(model,method,args);
};
c.action={doAction:async (action,opts)=>{opened=action;await opts.onClose();}};
Object.assign(c.s.order,{stage:"production",manufacturing:3,transfers:1});
c.confirm("finish");
await dialog.confirm();
assert.equal(opened.res_model,"rm.control.shortage");
assert.equal(opened.target,"new");
assert.deepEqual(calls.slice(-2),["rm_control_list","rm_control_detail"]);
assert.equal(c.s.order.id,42);
console.log("Client checks passed");
