-- Read-only. In pgAdmin, select your target database and open Messages for counts.
DO $inspect$
DECLARE
    rel text;
    n bigint;
BEGIN
    RAISE NOTICE 'Database %', current_database();
    FOREACH rel IN ARRAY ARRAY[
        'rm_personal_awards', 'rm_personal_awards_before_84', 'rm_personal_awards_retry_85',
        'rm_mission_posting', 'rm_mission_posting_before_84', 'rm_mission_posting_retry_85',
        'rm_personal_acquisition'
    ] LOOP
        IF to_regclass(rel) IS NULL THEN
            RAISE NOTICE '% missing', rel;
        ELSE
            EXECUTE format('SELECT count(*) FROM %I', rel) INTO n;
            RAISE NOTICE '% rows %', rel, n;
        END IF;
    END LOOP;
END $inspect$;
