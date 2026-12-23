# Ribbon Medal 18.0.2.7.83

## Report changes

- Customer and production copies now share a header with the QR code on the left, order information in the middle and the barcode and order reference on the right. Both retain their own contact and delivery information.
- Horizontal dividers between adjacent ribbon award names are removed. Rack labels keep their borders, and the outer grid remains.
- The customer copy uses the order currency code, such as BDT, in the total labels and line amount header. Amounts use the currency's decimal precision.
- The production copy and Production and Materials List both reverse medal names for tunic and messkit racks and increase the medal list font size by 5%. Repeated awards remain visible. Ribbon order, stored designs and manufacturing data stay unchanged.
- Report generation reuses fastening and deposit labels across copies and calculates design details once per finished rack group.
- Short orders keep the cut line. Longer orders start the production copy on a new page. The A4 page estimate now includes names, instructions, deposits, options and award text. Fonts, margins and the local PDF renderer can still affect page breaks.

## Upgrade and print check

Back up the database and filestore. Test on a copy. Replace the ribbon_medal folder, restart Odoo and upgrade Ribbon Medal in Apps. Generate a fresh Special Rack Report for S06395. Confirm the two headers match, only the rack labels have internal row separators, and the amount labels show BDT. Scan both codes. Check a repeated medal, a long customer name and a multipage order.

## Verification

137 standalone tests and the Order Control Centre client checks passed. The package includes an Odoo HTML rendering test for both headers. The live Odoo test, wkhtmltopdf rendering and physical barcode scans require a configured installation.
