def migrate(cr, version):
    if version:
        cr.execute('ALTER TABLE IF EXISTS rm_bulk_order_rate ALTER COLUMN award_id DROP NOT NULL')
