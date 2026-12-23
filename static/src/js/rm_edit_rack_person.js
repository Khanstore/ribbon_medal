/** @odoo-module **/

import { Component, xml } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useOwnedDialogs } from "@web/core/utils/hooks";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

class EditRackPerson extends Component {
    static props = { ...standardFieldProps };
    static template = xml`<button type="button" class="btn btn-link p-0" t-on-click="edit">
        <i class="fa fa-pencil me-1"/>Edit personnel
    </button>`;

    setup() {
        this.addDialog = useOwnedDialogs();
    }

    edit() {
        const { record, name } = this.props;
        const person = record.data.person_id;
        if (person) {
            this.addDialog(FormViewDialog, {
                resModel: "res.partner",
                resId: person[0],
                context: { form_view_ref: "ribbon_medal.view_res_person_form" },
                onRecordSaved: () => record.update({ [name]: (record.data[name] || 0) + 1 }),
            });
        }
    }
}

registry.category("fields").add("rm_edit_rack_person", {
    component: EditRackPerson,
    supportedTypes: ["integer"],
});
