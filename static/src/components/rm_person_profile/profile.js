/** @odoo-module **/
import { Component, useState, useRef, useEffect, onWillDestroy, toRaw, onWillUpdateProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

// Share a single RPC and the current selection across notebook page mounts.
const profiles = new WeakMap();
function profileFor(record) {
    const key = toRaw(record);
    if (!profiles.has(key)) profiles.set(key, {
        data: null, busy: false, loading: false, error: false,
        focus: null, mode: "zoom", selected: [], history: false,
    });
    return profiles.get(key);
}

export class PersonnelProfile extends Component {
    static template = "ribbon_medal.PersonnelProfile";
    static props = { ...standardFieldProps, header: {type: Boolean, optional: true} };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notify = useService("notification");
        this.root = useRef("root");
        this.viewer = useRef("viewer");
        this.binding = useState({current: profileFor(this.props.record)});
        onWillUpdateProps(next => {
            if (toRaw(next.record) !== toRaw(this.props.record)) {
                this.binding.current = profileFor(next.record);
                this.lastId = null;
            }
        });
        if (!this.props.header) return;
        this.request = 0;
        onWillDestroy(() => { this.request++; });
        useEffect(() => {
            if (this.lastId !== this.props.record.resId) {
                this.request++;
                this.viewer.el?.close();
                this.state.data = this.state.focus = null;
                this.state.history = this.state.error = this.state.loading = false;
                this.lastId = this.props.record.resId;
            }
            if (this.lastId && !this.props.record.dirty) {
                this.load();
            }
        }, () => [this.props.record.resId, this.props.record.dirty,
            this.props.record.data.write_date?.toMillis?.()]);
    }

    get state() { return this.binding.current; }

    async load() {
        const id = this.props.record.resId;
        const token = ++this.request;
        this.state.loading = true;
        this.state.error = false;
        try {
            const data = await this.orm.call("res.partner", "rm_profile_data", [[id]]);
            if (token !== this.request || id !== this.props.record.resId) return;
            this.state.data = data;
            this.state.selected = data.cards.filter(c => c.points).map(c => c.kind);
        } catch (err) {
            if (token === this.request) {
                this.state.error = err.data?.message || _t("Could not load rack information. Try again.");
                this.state.data = null;
            }
        } finally {
            if (token === this.request) this.state.loading = false;
        }
    }

    get metrics() {
        return [
            ["acquired", _t("Acquired"), "certificate", 3],
            ["awards", _t("Awards"), "star", 1],
            ["missions", _t("Missions"), "globe", 2],
            ["orders", _t("Orders"), "shopping-bag"],
            ["pending", _t("Pending"), "truck"],
            ["delivered", _t("Delivered"), "check-circle"],
        ].filter(([key]) => key in this.state.data.counts);
    }

    get additions() {
        const names = this.state.data.cards.flatMap(c => c.added || []);
        return [...new Set(names)].join(" · ");
    }

    get whatsapp() {
        const data = this.props.record.data;
        let value = (data.mobile || data.phone || "").replace(/[\s().-]/g, "");
        if (/^01\d{9}$/.test(value)) value = "88" + value;
        value = value.replace(/^(\+|00)/, "");
        return /^[1-9]\d{6,14}$/.test(value) ? "https://wa.me/" + value : false;
    }

    async copy(value) {
        try {
            await navigator.clipboard.writeText(value);
            this.notify.add(_t("Copied"), { type: "success" });
        } catch {
            this.notify.add(_t("Clipboard unavailable. Select and copy the number."), { type: "warning" });
        }
    }

    tab(index, field) {
        const form = this.root.el.closest(".o_form_view") || this.root.el.closest(".o_form_renderer");
        const tabs = form?.querySelectorAll(".o_notebook .nav-tabs .nav-link");
        if (tabs?.[index + 1]) {
            tabs[index + 1].click();
            tabs[index + 1].scrollIntoView({ block: "nearest" });
            if (field) requestAnimationFrame(() => form.querySelector('[name="' + field + '"] input')?.focus());
        }
    }

    async run(method, ...args) {
        if (this.state.busy || this.state.loading) return;
        const record = this.props.record;
        this.state.busy = true;
        try {
            if (record.dirty && !(await record.save())) return;
            const result = await this.orm.call("res.partner", method, [[record.resId], ...args]);
            if (result) {
                this.viewer.el?.close();
                await this.action.doAction(result);
            }
        } finally {
            this.state.busy = false;
        }
    }

    openMetric(metric) {
        if (metric.length === 4) return this.tab(metric[3]);
        return this.run("action_rm_profile_history", metric[0] === "orders" ? "confirmed" : metric[0]);
    }

    async refresh() {
        if (this.props.record.dirty) {
            await this.props.record.save();
        } else await this.load();
    }

    inspect(card, mode = "zoom") {
        if ((mode === "previous" && !card.previous) || (mode === "standard" && !card.standard)) return;
        this.state.mode = mode;
        this.state.focus = card;
        this.viewer.el.showModal();
    }

    toggle(kind) {
        const selected = this.state.selected;
        this.state.selected = selected.includes(kind) ? selected.filter(k => k !== kind) : [...selected, kind];
    }

    quote(kinds, previous = false) {
        if (!this.props.record.dirty && kinds.length) {
            return this.run("action_rm_profile_quote", [...kinds], previous);
        }
    }

    openOrder(id) {
        return this.action.doAction({ type: "ir.actions.act_window", res_model: "sale.order",
            res_id: id, views: [[false, "form"]] });
    }
}
registry.category("fields").add("rm_person_profile", {
    component: PersonnelProfile, supportedTypes: ["datetime"],
    extractProps: ({options}) => ({header: Boolean(options?.header)}),
});
