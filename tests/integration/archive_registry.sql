-- Run inside a rolled-back integration test transaction.
DO $$
DECLARE
    site uuid;
    other_site uuid;
    recorder uuid;
    camera uuid;
BEGIN
    INSERT INTO archive_sites(name, timezone) VALUES ('A','UTC') RETURNING id INTO site;
    INSERT INTO archive_sites(name, timezone) VALUES ('B','UTC') RETURNING id INTO other_site;
    INSERT INTO archive_sources(site_id,adapter) VALUES (site,'fixture') RETURNING id INTO recorder;
    FOR i IN 1..32 LOOP
        INSERT INTO archive_cameras(site_id,name) VALUES (site,i::text) RETURNING id INTO camera;
        INSERT INTO archive_channel_bindings(site_id,source_id,channel,camera_id,active)
        VALUES (site,recorder,i::text,camera,'[2026-01-01,2026-02-01)');
    END LOOP;
    BEGIN
        INSERT INTO archive_channel_bindings(site_id,source_id,channel,camera_id,active)
        VALUES (site,recorder,'1',camera,'[2026-01-15,)');
        RAISE EXCEPTION 'overlap accepted';
    EXCEPTION WHEN exclusion_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO archive_channel_bindings(site_id,source_id,channel,camera_id,active)
        VALUES (other_site,recorder,'1',camera,'[2026-02-01,)');
        RAISE EXCEPTION 'cross-site binding accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    INSERT INTO archive_channel_bindings(site_id,source_id,channel,camera_id,active)
    VALUES (site,recorder,'1',camera,'[2026-02-01,)');
END $$;
