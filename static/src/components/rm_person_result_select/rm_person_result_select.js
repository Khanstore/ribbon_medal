/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component } from "@odoo/owl";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { useService } from "@web/core/utils/hooks";

export class RmPersonResultSelect extends Component {
    static template = "ribbon_medal.RmPersonResultSelect";
    static props = { ...standardFieldProps };

    setup() {
        this.notification = useService("notification");
    }

    get rows() {
        const value = this.props.record.data[this.props.name];
        return value && value.records ? value.records : [];
    }

    async selectPerson(row) {
        const personValue = row.data.person_id;
        const personId = Array.isArray(personValue) ? personValue[0] : personValue;
        const displayName = Array.isArray(personValue) ? personValue[1] : row.data.name;
        if (!personId) {
            this.notification.add("This search result has no linked person.", { type: "warning" });
            return;
        }
        try {
            // Update the wizard's Many2one field in the active form record.
            // This keeps the modal open and lets the normal onchange pipeline
            // refresh deposits, price and preview for the selected person.
            await this.props.record.update({
                person_id: [personId, displayName || row.data.name || ""],
            });
        } catch (error) {
            this.notification.add(
                error && error.message ? error.message : "Could not select this person.",
                { type: "danger" }
            );
        }
    }
}

registry.category("fields").add("rm_person_result_select", {
    component: RmPersonResultSelect,
    displayName: "Person search results with Select",
    supportedTypes: ["one2many"],
});
