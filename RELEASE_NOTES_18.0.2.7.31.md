# 18.0.2.7.31 — First-rack eligibility, material units and personnel design

- Open persisted rack configuration wizards and populate explicit award names/acquired counts from current eligibility. Previously manufactured racks are not needed. Server-side person selection and Refresh Awards synchronize the rows.
- Separate acquired-per-rack, required-for-order and customer-supplied totals. Preserve repeated medal occurrences and validate supplied quantities against live eligibility.
- Normalize compatible component quantities to inventory units without rounding away small material requirements. Reject incompatible dimensions with material-specific guidance.
- Add manager-only Material Unit Review. Corrections require an explicitly entered stock-unit quantity and an Apply selection. No grams-to-Units ratio is guessed.
- Rebuild stale invalid generated BOMs after correcting the underlying rules, retaining old BOM history. Confirmed snapshots and existing MOs are preserved.
- Make rack-report stock lookup read-only and independent of BOM creation/validation, fixing the reported QWeb error path.
- Redesign the personnel/contact workspace with service/posting information, award/order/delivery metrics, quote shortcuts and grouped personnel tabs. Preserve standard contact fields and third-party business tabs.
- Improve the rack modal with a full-width medal list, clearer labels and no empty image frame.
- Update user/developer manuals and upgrade notes.

**Existing inconsistent material configuration needs a reviewed correction.** Use Rack Operations → Material Unit Review for fixed-product rule mismatches; variable rules/manual BOMs may require correction in Set Templates or Manufacturing. Never assume grams and individual units are interchangeable.

Validation: 32 focused standalone tests, Python/XML/schema/manifest/access checks, official partner-view target checks and SCSS compilation pass. Twenty-six database-backed tests are included but not run. Live installation, browser rendering and PDF generation require staging validation.
