/** @odoo-module **/
import { Component, useState, useRef, onWillStart, onMounted } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService, useOwnedDialogs } from "@web/core/utils/hooks";
import { router } from "@web/core/browser/router";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

const remembered = new WeakMap();
const jobs = {
    confirm: "Confirm quotation",
    confirm_start: "Confirm & Start Production",
    start: "Start Production",
    finish: "Complete Production",
    deliver: "Validate Delivery",
    both: "Complete & Deliver",
    cancel: "Cancel order",
};

export class OrderControl extends Component {
    static template = "ribbon_medal.OrderControl";
    static props = ["*"];
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.addDialog = useOwnedDialogs();
        this.scan = useRef("scan");
        this.s = useState({ busy: false, data: {roles:{},counts:{},orders:[]}, order: null,
            offset: 0, page: 0, tab: "all", term: "", input: "" });
        this.tiles = [["quote","Quotations"],["confirmed","Confirmed"],["production","In production"],
            ["partial","Partially ready"],["ready","Ready"],["late","Overdue"]];
        this.filters = [["all","All orders"],["today","Ordered today"],["due","Due today"],["bulk","Bulk orders"],
            ["done","Delivered"],["cancel","Cancelled"]];
        this.steps = ["Quotation","Confirmed","Production","Ready","Delivered"];
        onWillStart(async () => {
            const params = this.props.action?.params || {};
            const last = remembered.get(this.props.action);
            const selected = last === undefined ? params.orderId : last;
            const code = last === undefined && (params.rm_scan || router.current.rm_scan ||
                new URLSearchParams(window.location.search).get("rm_scan"));
            if (!selected && code) { this.s.term = code; }
            await this.load(!selected && Boolean(code));
            if (selected) { await this.detail(selected); }
        });
        onMounted(() => this.focus());
    }
    focus() { requestAnimationFrame(() => this.scan.el?.focus()); }
    async guard(fn) {
        if (this.s.busy) { return; }
        this.s.busy = true;
        try { await fn(); } finally { this.s.busy = false; this.focus(); }
    }
    async detail(id, offset=0) {
        this.s.order = await this.orm.call("sale.order","rm_control_detail",[[id],offset]);
        remembered.set(this.props.action,id);
        this.s.offset = offset;
    }
    async load(auto=false) {
        this.s.data = await this.orm.call("sale.order","rm_control_list",[this.s.term,this.s.tab,this.s.page]);
        if (auto && this.s.data.orders.length === 1) { await this.detail(this.s.data.orders[0].id); }
    }
    async reload() {
        const id = this.s.order?.id;
        await this.load();
        if (id) { await this.detail(id,this.s.offset); }
    }
    query(tab="all", term="", page=0) {
        return this.guard(async () => {
            remembered.set(this.props.action,false);
            Object.assign(this.s,{ tab,term,page,order:null,input:"" });
            await this.load(Boolean(term) && !page);
        });
    }
    submit() { return this.query("all",this.scan.el.value.trim()); }
    select(id,offset=0) { return this.guard(() => this.detail(id,offset)); }
    get step() { return {quote:0,confirmed:1,production:2,partial:2,ready:3,done:4}[this.s.order.stage]; }
    get jobs() {
        const o=this.s.order, r=o.roles, choices=[];
        if (o.stage==="quote" && r.sales) {
            choices.push("confirm");
            if (o.pending && o.needs_production && r.production) { choices.push("confirm_start"); }
            if (r.manager) { choices.push("cancel"); }
        } else if (o.stage!=="done" && o.stage!=="cancel" && o.stage!=="quote") {
            if (o.pending && r.sales && (!o.needs_production || r.production)) { choices.push("start"); }
            if (o.manufacturing && r.production) { choices.push("finish"); }
            if (o.transfers && !o.pending && r.delivery) {
                if (o.manufacturing && r.production) { choices.push("both"); }
                else if (!o.manufacturing && o.stage==="ready") { choices.push("deliver"); }
            }
        }
        return choices.map(key=>({key,label:jobs[key]}));
    }
    confirm(key) {
        const o=this.s.order;
        const notes=[o.name+" · "+o.customer, o.manufacturing+" open manufacturing orders · "+o.transfers+" pending deliveries"];
        if (o.balance) { notes.push("Outstanding: "+o.balance); }
        if (["finish","both"].includes(key)) { notes.push("Confirm all linked racks and components have been made."); }
        if (["deliver","both"].includes(key)) { notes.push("Confirm handover of all outstanding rack deliveries. This does not register payment."); }
        if (["confirm_start","start"].includes(key)) { notes.push("Use the fulfillment choice saved on each line to reserve stock or start manufacturing."); }
        this.addDialog(ConfirmationDialog,{ title:jobs[key]+"?", body:notes.join("\n"),
            confirmLabel:jobs[key],confirm:()=>this.run(key,false,o.id),cancel:()=>this.focus() });
    }
    run(key,line=false,id=this.s.order.id) {
        return this.guard(async () => {
            const result=await this.orm.call("sale.order","rm_control_run",[[id],key,line]);
            if (result) {
                if (key === "pay") { await this.reload(); }
                await this.action.doAction(result,{onClose:()=>this.reload().finally(()=>this.focus())});
            } else { await this.reload(); }
        });
    }
    open(kind) {
        const id=this.s.order?.id;
        const options={
            create:["sale.order","New quotation"], order:["sale.order","Order"],
            mo:["mrp.production","Manufacturing orders",["|",["rm_order_line_id.order_id","=",id],["rm_batch_line_ids.order_id","=",id]]],
            delivery:["stock.picking","Deliveries and returns",[["sale_id","=",id]]],
            bills:["account.move","Invoices",[["invoice_line_ids.sale_line_ids.order_id","=",id],["move_type","in",["out_invoice","out_refund"]]]],
        };
        const [res_model,name,domain]=options[kind];
        const action={type:"ir.actions.act_window",name,res_model,target:"new",
            views:domain?[[false,"list"],[false,"form"]]:[[false,"form"]],domain:domain||[],
            context:domain?{create:false}:{}};
        if (kind==="order") { action.res_id=id; action.target="current"; }
        if (domain || kind==="create") { action.target="current"; }
        return this.action.doAction(action,{onClose:()=>this.reload().finally(()=>this.focus())});
    }
}
registry.category("actions").add("ribbon_medal.control",OrderControl);
