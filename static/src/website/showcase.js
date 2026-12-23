/** @odoo-module **/

function setupRibbonShowcase() {
    const page = document.querySelector(".rm-showcase");
    if (!page || page.dataset.ready) {
        return;
    }
    page.dataset.ready = "true";
    const form = page.querySelector(".rm-order-form");
    if (!form) {
        return;
    }
    page.querySelectorAll("[data-rm-product]").forEach((link) => {
        link.addEventListener("click", () => {
            const input = form.elements.namedItem(link.dataset.rmProduct);
            if (input) {
                input.value = Math.max(1, Number(input.value) || 0);
            }
        });
    });
    const unit = form.elements.namedItem("unit_name");
    const updateKind = () => {
        unit.required = form.elements.namedItem("order_kind").value === "unit";
    };
    form.querySelectorAll('[name="order_kind"]').forEach((input) => {
        input.addEventListener("change", updateKind);
    });
    updateKind();
    const error = document.getElementById("rm-form-error");
    if (error) {
        error.scrollIntoView({ block: "center" });
        error.focus({ preventScroll: true });
    }
}
if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", setupRibbonShowcase);
} else {
    setupRibbonShowcase();
}
