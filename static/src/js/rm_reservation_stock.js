/** @odoo-module **/
import { Component, markup } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { useService } from "@web/core/utils/hooks";

class ReservationStock extends Component {
    static template = "ribbon_medal.ReservationStock";
    static props = { ...standardFieldProps };
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.busy = false;
    }
    get content() { return markup(this.props.record.data[this.props.name] || ""); }
    async onClick(ev) {
        const button = ev.target.closest(".rm-reservation-link, .rm-moves-link");
        if (!button || this.busy) { return; }
        ev.preventDefault();
        this.busy = true;
        try {
            if (!await this.props.record.save()) { return; }
            const method = button.classList.contains("rm-moves-link") ? "action_view_stock_moves" : "action_view_reservations";
            const action = await this.orm.call("rm.sale.line.person.wizard", method,
                [[this.props.record.resId], Number(button.dataset.productId)]);
            await this.action.doAction(action, { onClose: () => this.props.record.load() });
        } finally { this.busy = false; }
    }
}
registry.category("fields").add("rm_reservation_stock", {component: ReservationStock, supportedTypes: ["html"]});
