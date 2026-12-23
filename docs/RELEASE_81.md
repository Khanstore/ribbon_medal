# Ribbon Medal 18.0.2.7.81

## Upgrade

Back up the database and filestore. Test the upgrade on a restored copy first. Replace the ribbon_medal directory with the one inside the ZIP, restart Odoo and upgrade Ribbon Medal from Apps. The manifest already loads the police units after forces and ranks. No manual CSV or XML import is needed.

## Personnel

Search Current Workplace for a police station. The directory includes 749 unit records from the supplied file. The upgrade keeps all 26 earlier external IDs, adds 723 IDs, and updates six names and three parent links across eight units only where the old default still matches. Existing manually entered units without these IDs can appear separately. Review duplicates before merging.

Personal Awards offers PRBs from Awards. Missions offers PRBs from Missions. This applies in the Personnel pages and the bulk review popup. A saved entry with an old category stays in the ledger. If a choice is missing, check the PRB Rules Category. Automatic seniority and batch calculations are unchanged. The BCS file still loads once.

## Adhesive stock

The supplied recipe quantity of 1 now means 1 gram per ribbon cell or medal. Check a physical sample before production. For example, five cells consume 5 g with the default rule. Adjust the template quantities if your actual usage differs. Module-owned bills of materials are updated during upgrade. Manual bills of materials outside the module require separate review.

An unused, uncosted single-variant item can change units in place. When existing stock, movements, cost, purchase or sales history requires a separate item, look for Gum / Adhesive Portion (legacy stock). Check the gram product's supplier, valuation, purchase price and cost per gram. Weigh remaining stock and reconcile quantity and value before using the gram product. The update does not infer physical weight or transfer existing balances. Keep the old product available for earlier orders. Review open production and frozen orders separately.

## Rack Insights

Select Production priority, enter daily rack capacity and choose the workshop schedule. You can exclude Friday, Friday and Saturday, or Sunday. The default keeps all days open. Estimates start on the next open day if today is closed. Review holidays, capacity and shortages before promising delivery.

Managers can enter optional labour per rack in the active company's currency under Estimated margin. For example, 60 in untaxed sales less 24 in materials and 5 labour each for three racks gives an estimated margin of 21. The default labour cost is zero. Estimates use current component costs. They do not change sale prices, accounting, inventory or production orders.

## Staging checklist

1. Check fresh installation and upgrade from .80. Verify Wari Zone and Paltan parents, Nabinagar, a locally renamed unit, the BCS records and both category pickers.
2. Test adhesive with existing stock and without history. Review the inventory and purchase units, both recipe defaults, generated bills, open orders, one production completion and the material report.
3. For five racks, enter three pins and check two Velcro. Then set four Velcro and check one pin. Review checkout twice, confirm one draft invoice, cancel, reopen, then pay in the test database. Check mobile validation, handover details, and the receipt.
4. Sign in with two different portal contacts. Each should see only its own orders in the active company. Test restricted staff, switching companies, PDFs and the dashboard on a phone.
5. Run the optional database benchmark in a disposable configured Odoo test database only. Use the Odoo test tag rm_benchmark with --test-enable --test-tags rm_benchmark -u ribbon_medal --stop-after-init. Allow sufficient CPU and memory. Record the log timings for import and preparation. TransactionCase rolls back test records.
