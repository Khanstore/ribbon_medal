# 18.0.2.7.82 · Bulk review, delivery and production printing

Implemented the delivery shortage prompt, row retry, production header and medal sequence changes. Field testing, live performance measurements and printer validation remain open. See RELEASE_82.md.

# 18.0.2.7.81 · Police units, award selection and adhesive stock

The uploaded directory contains 749 police units. Personal Awards and Missions now use separate category filters. Adhesive stock, purchasing and recipes use grams. Rack Insights adds workshop closure days and optional labour estimates. See docs/RELEASE_81.md for upgrade steps and stock checks.

New staging coverage includes mixed quantities, repeated invoice review, representative mobile validation, gram rules and the opt-in import and preparation benchmark. See RELEASE_81.md. Live Odoo tests remain pending. Workshop validation, historical cost analysis, approved photo trials, device language tests and any consent-based external model integration remain open. No external AI service was enabled. The earlier tracker follows.

# Khan Store · Cross-application roadmap · 18.0.2.7.76

## Implemented in this release, pending staging

- Tailoring 18.0.1.4.0 shares the partner rating with authorized users, adds garment and worker filters, product defaults, rate presets and next-step assignment.
- Rack insights covers eight fixed topics in Bangla and English with source links, a capacity queue, estimated material margin and consumption forecasts.
- The optional assistant supports on-device dictation where available, WhatsApp drafts and comparison of centred ribbon or medal rows.
- Warehouse count review opens the inventory screen. Portal accounts can check their own orders at /my/rack-orders.
- Grouped contact lookups, synthetic matching benchmark and updated user and developer manuals.

## Remaining validation and future work

1. Run the Odoo upgrade, access checks, browser tests and customer portal isolation tests in staging before deployment. Verify checkout, mixed fastenings, handover and PDF printing.
2. Time complete database import and rack preparation with 2,000 people against 20,000 personnel. Keep this separate from the synthetic lookup benchmark.
3. Collect approved photographs for accuracy measurement on real ribbons and medals. Evaluate automatic alignment and image segmentation. Check actual local Bangla language support.
4. Validate capacity, weekends and cost assumptions with workshop records. Consider labour allocation and historical costing after review. Keep the existing estimate labelled.
5. Evaluate optional free-form language model support with controlled access and explicit consent for any external data. Keep transactions subject to staff review.

Review this tracker and update both manuals at each release. Carry forward unfinished checks. Wait for a coding command before making further changes.
