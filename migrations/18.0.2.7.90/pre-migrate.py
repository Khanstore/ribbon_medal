def migrate(cr, version):
    """When Sr SP was entered manually, reuse it before the noupdate XML loads."""
    cr.execute("""
        INSERT INTO ir_model_data (module, name, model, res_id, noupdate)
        SELECT 'ribbon_medal', 'Police_ranks_sr_sp', 'rm.ranks', min(r.id), TRUE
        FROM rm_ranks r
        JOIN ir_model_data f ON f.res_id = r.force_id AND f.model = 'rm.forces'
         AND f.module = 'ribbon_medal' AND f.name = 'force_police'
        WHERE lower(trim(r.code)) = 'sr sp'
        HAVING count(*) = 1
        ON CONFLICT (module, name) DO NOTHING
    """)
