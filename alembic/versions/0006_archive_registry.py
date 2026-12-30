"""Site-scoped camera registry and recording provenance."""

from alembic import op

revision = "0006_archive_registry"
down_revision = "0005_maps"


def upgrade():
    op.execute(
        """
        CREATE TABLE archive_sites (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            name text NOT NULL,
            timezone text NOT NULL
        )
    """
    )
    for name, fields in (
        (
            "locations",
            """
            name text NOT NULL, parent_id uuid,
            CHECK (parent_id <> id),
            FOREIGN KEY (site_id,parent_id) REFERENCES archive_locations(site_id,id)
        """,
        ),
        (
            "cameras",
            """
            name text NOT NULL, location_id uuid,
            FOREIGN KEY (site_id,location_id) REFERENCES archive_locations(site_id,id)
        """,
        ),
        (
            "sources",
            """
            adapter text NOT NULL, secret_ref text, settings jsonb NOT NULL DEFAULT '{}'
        """,
        ),
        (
            "channel_bindings",
            """
            source_id uuid NOT NULL, channel text NOT NULL, camera_id uuid NOT NULL,
            active tstzrange NOT NULL,
            CHECK (NOT isempty(active) AND lower_inc(active) AND NOT upper_inc(active)),
            FOREIGN KEY (site_id,source_id) REFERENCES archive_sources(site_id,id),
            FOREIGN KEY (site_id,camera_id) REFERENCES archive_cameras(site_id,id),
            EXCLUDE USING gist (source_id WITH =, channel WITH =, active WITH &&)
        """,
        ),
        (
            "recordings",
            """
            source_id uuid NOT NULL, external_key text NOT NULL,
            FOREIGN KEY (site_id,source_id) REFERENCES archive_sources(site_id,id),
            UNIQUE (site_id,id,source_id),
            UNIQUE (source_id,external_key)
        """,
        ),
        (
            "recording_revisions",
            """
            recording_id uuid NOT NULL, binding_id uuid NOT NULL, source_id uuid NOT
                NULL,
            fingerprint text NOT NULL, raw_time text, time_base_num integer NOT NULL,
            time_base_den integer NOT NULL, clock_revision text NOT NULL,
            starts_at timestamptz, ends_at timestamptz,
            CHECK (time_base_num > 0 AND time_base_den > 0),
            CHECK ((starts_at IS NULL) = (ends_at IS NULL) AND starts_at < ends_at),
            FOREIGN KEY (site_id,recording_id,source_id)
                REFERENCES archive_recordings(site_id,id,source_id),
            FOREIGN KEY (site_id,binding_id,source_id)
                REFERENCES archive_channel_bindings(site_id,id,source_id),
            UNIQUE (recording_id,binding_id,fingerprint,clock_revision)
        """,
        ),
    ):
        if name == "channel_bindings":
            op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
            fields += ", UNIQUE (site_id,id,source_id)"
        op.execute(
            f"""CREATE TABLE archive_{name} (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            site_id uuid NOT NULL REFERENCES archive_sites(id),
            UNIQUE (site_id,id),
            {fields}
        )"""
        )
    op.execute(
        "CREATE INDEX archive_camera_bindings ON archive_channel_bindings(camera_id)"
    )
    op.execute(
        "CREATE INDEX archive_recording_time ON "
        "archive_recording_revisions(binding_id,starts_at)"
    )


def downgrade():
    for name in (
        "recording_revisions",
        "recordings",
        "channel_bindings",
        "sources",
        "cameras",
        "locations",
        "sites",
    ):
        op.execute(f"DROP TABLE archive_{name}")
