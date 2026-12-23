def migrate(cr, version):
    cr.execute("""
        SELECT count(*) FROM pg_attribute
         WHERE attrelid = 'rm_bulk_order'::regclass
           AND attname IN ('default_rack_type', 'default_rack_qty')
           AND NOT attisdropped
    """)
    if cr.fetchone()[0] != 2:
        return
    cr.execute("""
        ALTER TABLE rm_bulk_order
          ADD COLUMN IF NOT EXISTS default_ribbon_qty integer,
          ADD COLUMN IF NOT EXISTS default_tunic_qty integer,
          ADD COLUMN IF NOT EXISTS default_meskit_qty integer
    """)
    cr.execute("""
        UPDATE rm_bulk_order
           SET default_ribbon_qty = CASE WHEN default_rack_type IN ('tunic_medal', 'meskit_medal') THEN 0 ELSE COALESCE(default_rack_qty, 1) END,
               default_tunic_qty = CASE WHEN default_rack_type = 'tunic_medal' THEN COALESCE(default_rack_qty, 1) ELSE 0 END,
               default_meskit_qty = CASE WHEN default_rack_type = 'meskit_medal' THEN COALESCE(default_rack_qty, 1) ELSE 0 END
         WHERE default_ribbon_qty IS NULL
            OR default_tunic_qty IS NULL
            OR default_meskit_qty IS NULL
    """)
    cr.execute("""
        ALTER TABLE rm_bulk_order
          ALTER COLUMN default_rack_type DROP NOT NULL,
          ALTER COLUMN default_rack_qty DROP NOT NULL
    """)
