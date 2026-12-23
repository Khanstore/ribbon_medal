# 18.0.2.7.83 · Rack printing

Both copies share the QR and barcode layout. Award row dividers, currency labels, medal order and page breaks have been updated. See RELEASE_83.md for the upgrade and print checklist.

# 18.0.2.7.82 · Bulk review, delivery and production printing

132 standalone tests and the control client checks passed. The transaction suite, upgrade and printed report require staging. See RELEASE_82.md.

# 18.0.2.7.81 · Police units, award selection and adhesive stock

123 standalone tests passed. The Node control client checks and Python and XML parsing passed. The in-memory matching run took 0.052 seconds for 2,000 rows and 20,000 synthetic contacts with one simulated lookup. This excludes Odoo database time. The Odoo transaction tests, live upgrade, browser and physical stock checks are pending.

# 18.0.2.7.76

116 standalone tests passed with python -m unittest discover -s tests -p '*standalone.py'. Run node tests/control_client.mjs for control checks. Synthetic CSV parsing and 2,000 candidate matches against 20,000 in-memory contacts used one simulated search_fetch for one bulk order. SQL, ORM writes, rack preparation and quotation creation are outside this benchmark.

Live database, PDF, portal isolation, security groups, browser and inventory workflow tests remain pending. Use docs/ROADMAP.md and the prior staging checklist below.

# 18.0.2.7.75 · Verification

112 standalone core tests, Node client checks and six separate assistant tests passed. The image test uses synthetic input. Reference profile uniqueness is not a measure of accuracy on real photographs.

Odoo 18, PostgreSQL, browser rendering, PDF rendering and live transactions were unavailable. Before deployment test these steps in a restored database.

1. Upgrade twice and compare rates across companies including manually entered zero and untouched rates.
2. Save personnel, compare awards and estimates against the ledger, then configure five sets split three and two. Verify both stock recipes and totals.
3. Test reviews with sales staff and managers. Switch company and verify ratings and access.
4. Cancel invoice review, reopen the same draft, then post and test partial payment. Try two cashiers concurrently.
5. Cancel and then validate a representative handover. Verify stock, signature and receipt. Test a standard unrelated transfer.
6. Inspect negative stock and a missing BOM in the audit. Verify the audit alone changes no quantities.
7. Test the optional assistant with ambiguous BP numbers, local dates and real photos. Verify operator approval before order creation.

# 18.0.2.7.74 · Confirmation and payment

104 standalone Python tests and the Node control client checks passed. Checkout tests simulate recordsets. Live installation, database tests, concurrent checkout, accounting entries, warehouse moves and UI rendering still require an Odoo 18 test system.

# 18.0.2.7.72 · Point rates

93 standalone Python tests and Node client checks passed. All 113 rows matched the catalog. All 565 values passed the CSV parser and deduction checks. Live Odoo upgrade and database application were unavailable.

# 18.0.2.7.71 · Ribbon update

93 standalone Python tests and Node client checks passed. Checked XML, manifest paths, Python syntax and ZIP contents. Live Odoo installation, database reload, rack regeneration and browser rendering were unavailable.

# 18.0.2.7.70 · Decoration Kanban repair

93 standalone Python tests and Node client checks passed. Static checks cover decoration field references, XML syntax, Python and JavaScript syntax, manifest paths and ZIP integrity. Odoo and PostgreSQL were unavailable, so registry loading, live install, upgrade, database tests and browser rendering remain unverified.

# 18.0.2.7.69 · Decoration cards

92 standalone Python tests and the Node client checks passed, including offline checks for card selection, missing medal artwork and view configuration. XML parsing, Python compilation and ZIP checks passed. Live Odoo installation, database upgrade and browser rendering were unavailable.

# 18.0.2.7.68 · Production shortages and CSV rates

90 standalone Python tests passed. Node client checks exercise modal dispatch and refresh with mocked services. Static checks include manifest files, XML parsing, Python and JavaScript syntax, access row structure, template mapping and archive integrity. All previous static artwork is retained.

Odoo, PostgreSQL and wkhtmltopdf were unavailable. Live install, upgrade, database transaction tests, browser interaction, actual stock consumption, delivery validation, CSV application and PDF rendering have not been verified. Staging tests for shortage review, force, replenishment, delivery and CSV preview are included.

# 18.0.2.7.67 · Active ribbon and medal rates

85 standalone Python tests and the Node client checks passed. Tests cover flag combinations, inactive amounts and deductions, reactivation, wizard eligibility, mixed updates, bulk indexing and XML modifiers. Static checks include Python and JS syntax, XML parsing, manifest paths, ZIP integrity and preservation of the prior artwork.

Odoo, PostgreSQL and wkhtmltopdf are unavailable here. Live installation and upgrade, the Odoo transaction suite, actual spreadsheet import/export, UI rendering, quotation and manufacturing flows and PDF output remain unverified.

# 18.0.2.7.66 · Sample artwork

80 standalone Python tests and the Node control checks passed. The image tests compare all 131 index entries with module seed data, decode all 247 PNGs including three defaults, verify replacement decisions and reject malformed files. Checked Python and JS syntax, XML parsing, manifest paths and ZIP integrity.

Odoo 18, PostgreSQL and wkhtmltopdf were unavailable. The database transaction suite, installation, upgrade, actual filestore writes, live manager action, browser rendering and PDF output were not run.

# 18.0.2.7.65 · Validation scope

76 standalone Python tests passed, including the supplied award values, deposit totals over multiple racks, device priority, negotiated prices, zero and invalid amounts. The Node control client checks passed. Static checks covered Python compilation, XML parsing, JS syntax, manifest paths, rate fields in views, seed IDs, access CSV structure and local backend SCSS compilation. The module styles contain no external font import.

Odoo, PostgreSQL and wkhtmltopdf were unavailable. Installation, migration, ORM and access rules, live quotation and manufacturing flows, browser layout, full Odoo asset assembly and PDF output were not tested. The Odoo transaction test for device rate edits and customer deposits is included for staging. Older entries below apply to earlier releases only.

# 18.0.2.7.64

71 standalone Python tests passed. The Node client test with stub services covered ambiguous matches, repeat scans, workflow buttons, cancellation and duplicate submissions. Python compilation, XML parsing, JS syntax, manifest paths and archive integrity were checked. ReportLab generated example Code 128 and QR SVGs.

Odoo 18, PostgreSQL and wkhtmltopdf are unavailable here. The updated database tests, live upgrade, module loading, actual OWL browser rendering, permissions, concurrent users, confirmation, inventory, payment, delivery, QWeb PDFs, phone login, physical scan and throughput tests remain unverified.

# Validation for 18.0.2.7.63

65 standalone tests passed, including five fastening tests. Offline checks cover Python compilation, XML syntax, manifest paths and archive integrity. The ORM workflow test now checks the required choice, wizard reopening and a 12 cm recipe. Odoo 18, PostgreSQL and wkhtmltopdf were unavailable. The database suite, upgrade, browser workflow, live inventory and MO transactions, PDF rendering and bulk performance benchmark were not run.

# Validation — 18.0.2.7.59

55 standalone tests passed, including reverse/duplicate descriptions and ledger key collision boundaries. All Python files parse, XML files parse and manifest data files exist. Added an Odoo integration test for ledger ID stability and batched counts; it was not run because Odoo/PostgreSQL is unavailable. No live module upgrade, PDF rendering or speed benchmark was performed. Prior validation history follows.

# Validation Report — 18.0.2.7.58

Passed: Python syntax for all files, XML parsing for all views/reports,
manifest data paths, version verification and presence of both new fields in
each Personnel form path. Compared against the delivered .57 ZIP: edits are
limited to the partner model, partner views, manifest and documentation.
ZIP integrity checked during packaging.

No live Odoo database is available here. Installation/upgrade, persistence
and rendered forms were not tested in Odoo. The 52 standalone tests recorded
below belong to release .57; they were not rerun for this two-field change.

# Validation Report — 18.0.2.7.57

52 standalone tests passed (7 Word imports, 8 preview/presentation, 12 unit/award,
12 recipe calculations, 6 reservation helper/presentation, 7 website validation).
Python syntax, all XML files, manifest data and asset paths, access CSV shape
and unique IDs, all eight tracked seed product records and new JavaScript
syntax passed. ZIP integrity is checked during packaging.

Database-backed tests were added for reservation review, transfer/replacement,
repeat confirmation, overquantity rollback, picked-stock rejection and bulk
report HTML rendering before quotations. These were NOT RUN: no Odoo or
PostgreSQL runtime is available here. Installation/upgrade migration, stock
reservation posting, concurrent transfers, OWL dialogs and rendered PDFs remain
unverified. Validate on a copied Odoo 18 database before production rollout.

# Validation Report — 18.0.2.7.56

Forty-six standalone tests passed, including seven public form validation cases. Frontend JavaScript syntax, Python syntax, XML structure, manifest paths, access CSV and ZIP integrity were checked. Odoo transaction tests were added for request conversion, repeat conversion, unit imports and public access denial. Live Odoo installation, browser rendering, CSRF/session submission and transaction tests remain unverified in this workspace.

# Validation Report — 18.0.2.7.55

Thirty-nine standalone tests passed, including seven Word and name-preservation regression tests. A generated 2,000-person Word table was parsed successfully. Python syntax, XML, manifest paths and ZIP integrity were checked. An Odoo transaction test for DOCX mapping, review and contact linking is included. Live Odoo installation, upgrade and the transaction test require an Odoo 18 database and were not run here.

# Validation Report — 18.0.2.7.54

Thirty-two standalone tests passed. Python, XML, manifest entries and ZIP integrity were checked. The Odoo transaction suite now covers opening the dialog without posting, preserving the initial reservations, consuming a shortage, completing a supporting order before the parent, and retrying the same confirmation. Run that suite against an Odoo 18 database to verify stock posting and the live wizard.

# Validation Report — 18.0.2.7.51

Twenty-four standalone tests and package syntax checks passed. A database regression test covers shared manufacturing, delivery links, report totals, cancellation and repeated starts. Run that test on Odoo 18 to verify stock reservation and manufacturing behavior. PDF rendering requires an Odoo test environment.

## Validation for 18.0.2.7.50

The 24 standalone tests and focused checks for duplicate precedence, zero rates, attachment pricing and report serial placement passed. Python, XML and archive integrity were checked. Live Odoo upgrade, report rendering, delivery and server timings require an Odoo database.

## Validation for 18.0.2.7.49

Package Python and XML validation and 24 standalone checks passed. Odoo transaction tests were updated for the quotation wizard, split quotations, automatic default quantities and repeated points. Live Odoo and PDF rendering were unavailable in this workspace. The rack order estimates copy height from report content.

## Validation for 18.0.2.7.48

Focused local checks cover reusing a compatible transfer, creating a shared transfer, keeping each recipient move separate, and retrying delivery creation. The 24 standalone tests available in this runtime passed. Python sources, XML and ZIP integrity were checked.

Odoo transaction tests cover mixed ordinary and rack products on one transfer, identical racks with separate recipients, a pending rack blocking validation, and cancellation of one rack while the other remains deliverable. Live Odoo transaction, view inheritance and upgrade tests require an Odoo database.

## Validation for 18.0.2.7.47

Focused checks exercised rack staging, quotation creation guards, carrying the reviewed unit price to the quotation, retrying creation, and point-rate formulas. The two standalone suites available in the local runtime passed 24 tests. The older presentation suite requires MarkupSafe, which is unavailable in this runtime. Python sources, XML, manifest paths, security CSV and ZIP integrity were checked.

The Odoo transaction suite includes preparation without a quotation, blocking an unresolved row or missing rate, conversion with reviewed prices, and updating defaults across draft personnel rows. Live database upgrade and browser checks are pending.

## Validation for 18.0.2.7.46

The extracted CSV parser and mapping code took a median of about 0.7 ms for 100 rows and 6.1 ms for 2,000 rows in the local harness. These timings cover parsing and mapping only. A 2,001-row CSV was rejected. Simulated preparation verified that a stale cursor does not repeat a batch and that duplicate checks span batch boundaries. All 24 standalone tests passed.

The Odoo transaction suite includes the 2,000-row import and checks that import leaves the quotation uncreated. Live Odoo import and preparation timings, database upgrade and browser testing are pending.

## Validation for 18.0.2.7.45

Focused checks passed for saving individual rates before repricing, mixed rack pricing, and draft quantity changes. All 24 standalone tests passed. The Odoo transaction suite includes assertions for immediate repricing and opening an existing draft with a stale price. Live Odoo testing is pending.

## Validation for 18.0.2.7.44

Focused checks passed for per-type defaults, updating only edited quantities, adding rack types, removing zero-quantity lines, and protecting lines with customer-supplied medals. The legacy default conversion was checked against ribbon, tunic and meskit examples. All 24 existing standalone tests passed.

The Odoo transaction tests cover draft quantity synchronization, confirmation with pending edits, and import precedence for explicit zero. Live Odoo installation, migration and UI testing are pending.

## Validation for 18.0.2.7.43

| Check | Result |
|---|---|
| Mixed rack quantities and rate formulas | Focused simulated checks passed for whole quantities, individual and average rates, missing-rate validation, and accessory and supplied-medal adjustments. |
| Contact review | Focused checks passed for duplicate serial messages, normalized mobile numbers, corrected BP values, and BP-only matching inputs. |
| Existing standalone suites | All 24 award, unit, report, and recipe tests passed. |
| Package checks | Python compilation, XML parsing, manifest references and archive CRC were checked. |

Odoo transaction tests for mixed lines, acquisition refresh, pricing, and contact recheck are included. Installation, database migration and UI rendering still require an Odoo 18 staging run.

## Contact matching checks from 18.0.2.7.42

Simulated matching checks passed for exact BP and mobile matches, saved rank precedence, an unrecognized roster rank on a contact without a rank, and ambiguous matches. The standalone award, unit and report tests passed. Odoo transaction cases are included for a staging run.

## Service date checks from 18.0.2.7.41


| Check | Result |
|---|---|
| Police BP dates | Focused checks passed for Bengali and ASCII digits, both centuries, invalid BP values, and missing or non-Police ranks. |
| Date precedence | Server-side creation used the supplied joining date and preserved supplied confirmation dates. The date fallback also rejected a future joining date. |
| Linked draft rows | Simulated matching filled missing dates, preserved populated dates, and applied an explicit roster correction. |
| Rack review | A simulated eligible result prepared a quotation line. Other rows reported a missing rank, a missing service date, or the need for verified awards. |
| Standalone tests | Twelve award, unit and report checks and twelve recipe checks passed. |
| Package | Checked the saved date fields in the view, Python compilation, XML parsing, manifest paths and ZIP integrity. |

The Odoo transaction tests cover imported joining dates, explicit confirmation dates, BP-only creation and recovery of an existing bulk row. The focused checks used a simulated record layer. Live Odoo 18 transaction tests are pending.

## Personnel award review checks from 18.0.2.7.40

| Check | Result |
|---|---|
| Insert as Person | The simulated workflow filled both Personnel fields, reused a previous link, and kept invalid or locked rows protected. |
| Award review | A simulated quote with no eligible awards opened the correct contact for all three rack types. The bulk row returned the review instruction. After an award was supplied, the ribbon quote used the normal sale order action. |
| First-rack eligibility | The simulation verified that the Personnel fields are flushed before the live ribbon ledger query. |
| Form and package | Checked action wiring, dialog buttons, field modifiers, Python compilation, XML parsing, manifest paths and ZIP integrity. |
| Existing standalone tests | Twelve recipe quantity checks and twelve award, unit and report checks passed. |

The included Odoo transaction tests cover the Personnel selector, manual awards, and automatic eligibility from a qualifying service confirmation date. Run these tests and verify the dialog in an Odoo 18 staging database.

## OCR checks from 18.0.2.7.39

| Check | Result |
|---|---|
| Outlined English PDF | The submitted PDF had no extractable characters. Tesseract and PDFium recovered 22 personnel rows, eight columns and serials 29 through 50. |
| Ruled Bangla JPEG | Tesseract with Bangla and English data recovered the 22 row positions and eight columns. The review flagged uncertain cells. |
| Review before import | A simulated Odoo wizard confirmed that OCR requires approval, respects corrections and skips excluded rows. |
| Bangla name suggestions | The wizard retained the original name and suggested a Latin spelling. Bengali BP and mobile digits became ASCII digits with leading zeros preserved. |
| Existing file formats | The searchable 89-row PDF read as text, and CSV and XLSX tests passed. |
| Python, XML, manifest and ZIP checks | Passed |

OCR was run with Tesseract 5.3.4 and PDF rendering with pdfplumber 0.11.9. The wizard tests used a simulated Odoo record layer. The database test for approved name updates is included for a staging run.

## Personnel row checks from 18.0.2.7.38

| Check | Result |
|---|---|
| Single-row personnel action | Created and linked one person from repeated source rows. A repeat click reused the link, and the extra row was flagged when processed individually. |
| Existing match and review | Linked the verified existing contact, displayed invalid mobile and date reasons, and blocked an excluded row and a confirmed order. |
| Quotation boundary | Inserting a person left the rack to the separate preparation action. |
| Form configuration | The personnel row uses the dedicated form, with the review reason above the details and the quotation section hidden until prepared. |
| Python, XML, manifest and ZIP checks | Passed |

The action checks used simulated Odoo records. The release includes a database regression case for the new action. A staging Odoo upgrade and browser run are pending for this release.

## Date import checks from 18.0.2.7.37

| Check | Result |
|---|---|
| Sample personnel PDF | Suggested Joining Date and parsed all 89 date cells. Explicit remapping to Service Confirmation Date worked. |
| Excel workbook | Native date cells and alternate headings mapped to the corresponding dates. |
| CSV import and row review | The import logic saved dates separately, preserved existing values for blanks, and accepted a correction after an invalid date. The test used simulated Odoo records. |
| Standalone recipe tests | 12 passed |
| Python, XML, manifest and ZIP checks | Passed |

The database regression case for date import and retry is in `tests/test_bulk_order.py`. A staging database run is pending for this release.

## Contact form checks from 18.0.2.7.36

| Check | Result |
|---|---|
| Odoo 18 Community upgrade from 18.0.2.7.35 | Partner form and notebook loaded successfully |
| Odoo database regression suite | 32 test cases passed |
| Contact form browser check | Contact Details opened for a regular individual and a company. Personnel opened on Service Info and could switch to both contact tabs. Toggling Personnel changed the default in both directions. |
| Inherited partner fields | Synthetic writer and publisher controls, Thana, BIN and two phone actions moved into Contact Details. A separate addon group and page stayed accessible. |
| Python compilation, XML schema, manifest and ZIP integrity | Passed |

The browser checks used a disposable Odoo 18 Community database with a test extension that supplied the optional fields and phone buttons.

## Bulk order baseline checks from 18.0.2.7.35

| Check | Result |
|---|---|
| Odoo 18 Community upgrade from 18.0.2.7.34 | Loaded bulk models, permissions, views and reports |
| Odoo database regression suite | 32 test cases passed, including import conflict recovery, repeat preparation, point rates, and stock-adjusted production quantities |
| Standalone recipe, preview and material-unit tests | 32 tests passed |
| Personnel file formats | CSV import through the browser, 89 original serials preserved from the sample PDF, and normalized mobile matching with a zero-padded serial from XLSX |
| Browser and native PDF | Quotation smart button, upload and mapping, prepared and review rows, confirmation, and generated Bulk Production and Materials PDF |
| Decoration and award CSV integrity | 113 rows in each file, unique external IDs, complete references and byte-for-byte equality with 18.0.2.7.34 |
