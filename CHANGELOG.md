# Changelog

## 18.0.2.7.1 — 2026-10-16
- Fixed personnel search-view registry error: removed filters/grouping on `is_retired`, a computed non-stored field that Odoo cannot search/group.
- Kept personnel lookup by name and English name, ID number, rank, force, workplace and phone.
- Added dedicated user and developer manuals under `docs/`.
- Updated manifest author and summary.
- No business-model or database-schema change in this hotfix.
