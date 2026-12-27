# Ribbon Medal 18.0.2.7.82

Odoo 18 upgrade from 18.0.2.7.81

## Upgrade on a test copy first

1. Back up the database, filestore and current addon. Restore them into a test instance.
2. Stop Odoo, replace the ribbon_medal folder with the folder from the ZIP, then restart Odoo. Keep only one copy on the addons path.
3. In Apps, upgrade Ribbon Medal and reload the browser. An upgrade is needed to create the new review flag and delivery reference. Keep the database unavailable to other workers during the upgrade.
4. Check Constable (PC, seniority 1, Police) and Nirapotta (Missions, sequence 4000). The migration updates the existing PC rank and Nirapotta category by external ID. It preserves the links to personnel. Check local customizations before upgrading. Historical award entries are not rewritten.
5. If coming from before .81, review RELEASE_81.md for the adhesive conversion and stock reconciliation. To roll back, restore the matching database, filestore and old addon together.

## Daily use

**Bulk review.** Finish Prepare Rack Lines. Click Rows to Review or Show Review Only. Open a row, check the combined reasons and correct the contact, dates, quantities or awards. Use Resolve & Retry. The status follows the checks. Pending Preparation is counted separately. Retrying does not create a quotation. Use Create Quotation when ready.

**Delivery.** On a rack delivery with open production, choose to complete manufacturing and deliver. Missing materials open Review Material Availability. Cancel to leave that attempt unchanged, or receive the missing materials and choose Check Availability & Retry. If appropriate, select Force Availability & Confirm Delivery, then approve the warning. Supporting production runs first. The receipt form opens for the original delivery. Enter the recipient and confirm handover to validate the delivery.

**Stock warning.** Approved consumption can make stock negative. It does not create a purchase receipt. Required lots and serials still need entry. Closing the handover after successful production leaves production completed and the delivery open. Mixed transfers require separate review.

**Printing.** The production copy places the QR on the left, the order information in the middle and the barcode with its reference on the right. The ribbon rows keep their order and individual separators. The medal names print in reverse order at 105% size, preserving duplicates. Stored designs and manufacturing order are unchanged.

## Performance and checks

- The Order Control Centre uses one grouped stage count plus one overdue count. Unit and rank totals use grouped counts.
- Personnel matching batches existing links, fetches contact fields together and reuses rank matches. Preparation limits repeat checks on later batches. Backorder rows are collected in one pass. Attachment planning for newly prepared racks shares acquisition reads.
- With 2,000 eligible rows and uninterrupted 50-row batches, the old loop evaluated pending requests 41,000 times. The new window test counted 3,988 evaluations and verified each row was processed once. These are operation counts. Actual runtime depends on stock, rules, contact data and database load.
- 132 standalone tests passed, along with the Order Control Centre JavaScript checks. The separate simulated CSV/contact lookup used 2,000 rows and 20,000 contacts. It excludes live SQL, pricing and rack creation.

## Required staging checks before deployment

- Run the included Odoo transaction tests on a disposable database. Verify single-row correction, duplicate BP handling and an interrupted bulk preparation. Compare points, attachments, prices and quotation totals with a known order. Measure actual import and preparation using the optional rm_benchmark test tag described in RELEASE_81.md.
- Test shortage cancellation, receipt and retry, manufacture only, approved force and representative handover. Check stock movements and ensure the delivery is validated only once. Test changed quantities, lot requirements and permissions.
- Print a ribbon rack, a medal rack with repeats and a multi-page order. Scan both codes from paper and check page breaks.

No live Odoo or PostgreSQL instance was available for the upgrade or transaction tests. The Odoo PDF renderer and physical scanner were unavailable. No external AI service or automatic force approval was enabled.
