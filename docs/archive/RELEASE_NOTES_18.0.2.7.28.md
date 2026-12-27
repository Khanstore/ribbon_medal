# Ribbon Medal 18.0.2.7.28

## Changes
- Corrected the package manifest version to `18.0.2.7.28`.
- Updated the person-search result Select action to set the wizard's `person_id` Many2one directly in the active form record. The wizard modal remains open and normal onchange behavior refreshes dependent fields.
- Simplified the production copy for Medal Rack lines: removed the expanded BOM component list and now show the associated Medal Part name and stock count plus the Medal Rack in-stock unit count.

## Validation boundary
Python compilation, XML parsing, JavaScript syntax, archive integrity, and source-level consistency checks were run for this package. A live Odoo 18 installation, browser interaction, ORM onchange execution, and PDF rendering were not available in this environment; those behaviors still require a test-database verification.
