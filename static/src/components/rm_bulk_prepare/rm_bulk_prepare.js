/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

class BulkPreparation extends Component {
    static template = "ribbon_medal.BulkPreparation";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        const { cursor, attempted, total } = this.props.action.params;
        this.state = useState({ cursor, attempted, total, paused: false, failed: false });
        this.closed = false;
        onMounted(() => this.prepare());
        onWillUnmount(() => { this.closed = true; });
    }

    get percent() {
        const { attempted, total } = this.state;
        return total ? Math.min(100, Math.floor(100 * attempted / total)) : 0;
    }

    async prepare() {
        if (this.running || this.closed) {
            return;
        }
        this.running = true;
        this.state.failed = false;
        this.state.paused = false;
        const { bulk_id } = this.props.action.params;
        try {
            while (this.state.cursor && !this.state.paused && !this.closed) {
                const progress = await this.orm.call("rm.bulk.order", "action_prepare_next_batch", [
                    [bulk_id], this.state.cursor,
                ]);
                if (this.closed) {
                    return;
                }
                if (progress.cursor && progress.cursor === this.state.cursor) {
                    this.state.failed = true;
                    return;
                }
                Object.assign(this.state, progress);
            }
        } catch {
            if (!this.closed) {
                this.state.failed = true;
            }
            return;
        } finally {
            this.running = false;
        }
        if (!this.closed) {
            await this.backToOrder();
        }
    }

    pause() {
        this.state.paused = true;
    }

    backToOrder() {
        return this.action.doAction(this.props.action.params.return_action, { stackPosition: "replaceCurrentAction" });
    }
}

registry.category("actions").add("ribbon_medal.bulk_prepare", BulkPreparation);
