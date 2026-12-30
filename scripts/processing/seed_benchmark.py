"""Copy the local SCOUT preview catalogue into the empty M11 Compose stack."""

import subprocess

TABLES = (
    "sites",
    "locations",
    "cameras",
    "sources",
    "channel_bindings",
    "recordings",
    "recording_revisions",
    "revision_status",
    "source_files",
    "segments",
    "segment_inputs",
    "topology_revisions",
)


def main():
    source = [
        "docker",
        "exec",
        "personreid-legacy-on-demand-postgres-1",
        "pg_dump",
        "-U",
        "reid_user",
        "-d",
        "m1_m5_preview",
        "--data-only",
        "--column-inserts",
    ]
    target = [
        "docker",
        "exec",
        "-i",
        "personreid-legacy-performance-postgres-1",
        "psql",
        "-X",
        "-U",
        "reid_user",
        "-d",
        "m11_cold",
        "-1",
        "-v",
        "ON_ERROR_STOP=1",
        "-q",
    ]
    for table in TABLES:
        source.extend(["-t", f"archive_{table}"])
    # Keep the small demo dump in memory and preserve UTF-8 across Windows pipes.
    dump = subprocess.check_output(source)
    guard = b"""
    LOCK TABLE archive_sites IN EXCLUSIVE MODE;
    DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM archive_sites) THEN
            RAISE EXCEPTION 'M11 catalogue already populated';
        END IF;
    END $$;
    """
    subprocess.run(target, input=guard + dump, check=True)


if __name__ == "__main__":
    main()
