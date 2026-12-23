def migrate(cr, version):
    cr.execute('ALTER TABLE sale_order_line DROP CONSTRAINT IF EXISTS sale_order_line_unique_bulk_row')
