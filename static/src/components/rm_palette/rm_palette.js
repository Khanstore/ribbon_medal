/** @odoo-module **/
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class ReviewPalette extends Component {
    static template = "ribbon_medal.ReviewPalette";
    static props = standardFieldProps;

    get colors() {
        return this.props.record.data[this.props.name] || {};
    }

    update(score, index, event) {
        const pair = [...this.colors[score]];
        pair[index] = event.target.value;
        return this.props.record.update({
            [this.props.name]: { ...this.colors, [score]: pair },
        });
    }
}

registry.category("fields").add("rm_palette", { component: ReviewPalette, supportedTypes: ["json"] });
