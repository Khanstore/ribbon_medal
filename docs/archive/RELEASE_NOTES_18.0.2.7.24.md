# Ribbon Medal 18.0.2.7.24

- Hardened Select Person row-button context propagation from the embedded result list to the parent rack wizard.
- Persisted the selected `res.partner` record ID directly into the existing wizard `person_id` Many2one field, then reopened the same wizard record so the field displays the selected person immediately.
- Kept the search results and wizard workflow intact; no browser-page refresh is requested.
- Static validation passed. A live Odoo 18 UI/database test is still required to confirm the browser action in the target instance.
