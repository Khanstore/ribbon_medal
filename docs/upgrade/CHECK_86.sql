-- Run in pgAdmin against the affected database. Read-only.
SELECT current_database() AS database_name, p.id, p.name, p.active,
       d.module || '.' || d.name AS external_id, d.noupdate,
       (SELECT count(*) FROM rm_rack_line_item i WHERE i.award_id=p.id) AS rack_items
FROM rm_prb p LEFT JOIN ir_model_data d ON d.model='rm.prb' AND d.res_id=p.id
WHERE p.id=567;

SELECT id AS rack_item_id, line_id, sequence, award_id
FROM rm_rack_line_item WHERE award_id=567 ORDER BY line_id, sequence;
