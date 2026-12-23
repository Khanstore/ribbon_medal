# Release 18.0.2.7.25

- Replaced context-dependent person selection in the rack wizard with dedicated transient result rows linked directly to their owning wizard.
- The Select button now writes the selected res.partner record ID to the wizard person_id and reopens the same wizard record.
- Moved wizard Python classes and dedicated wizard views into the standard wizard/ directory, including the set-order manufacturing wizard.
