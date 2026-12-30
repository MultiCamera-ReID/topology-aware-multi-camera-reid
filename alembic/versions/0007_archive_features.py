"""Archive segment and feature ownership."""

from alembic import op

revision = "0007_archive_features"
down_revision = "0006_archive_registry"


def upgrade():
    op.execute(
        """
        CREATE TABLE archive_revision_status (
            site_id uuid NOT NULL, revision_id uuid PRIMARY KEY,
            available boolean NOT NULL, current_revision boolean NOT NULL,
            FOREIGN KEY(site_id,revision_id) REFERENCES
                archive_recording_revisions(site_id,id)
        )
    """
    )
    op.execute(
        """
        CREATE FUNCTION archive_frozen_revision() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Create a new recording revision';
        END $$
    """
    )
    op.execute(
        """CREATE TRIGGER archive_immutable BEFORE UPDATE ON archive_recording_revisions
                  FOR EACH ROW EXECUTE FUNCTION archive_frozen_revision()"""
    )
    tables = {
        "segments": """
            starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL,
            version text NOT NULL, CHECK(starts_at < ends_at),
            revision_id uuid NOT NULL,
            FOREIGN KEY(site_id,revision_id) REFERENCES
                archive_recording_revisions(site_id,id),
            UNIQUE(revision_id,starts_at,ends_at,version),
            UNIQUE(site_id,id,revision_id)
        """,
        "segment_inputs": """
            segment_id uuid NOT NULL, revision_id uuid NOT NULL,
            offset_us bigint NOT NULL CHECK(offset_us >= 0),
            FOREIGN KEY(site_id,segment_id,revision_id)
                REFERENCES archive_segments(site_id,id,revision_id),
            FOREIGN KEY(site_id,revision_id) REFERENCES
                archive_recording_revisions(site_id,id),
            UNIQUE(segment_id), UNIQUE(site_id,id,segment_id)
        """,
        "model_versions": """
            fingerprint text NOT NULL, dimensions integer NOT NULL CHECK(dimensions>0),
            preprocessing text NOT NULL, metric text NOT NULL,
            UNIQUE(site_id,fingerprint,dimensions,preprocessing,metric),
            UNIQUE(site_id,id,dimensions)
        """,
        "feature_work": """
            segment_id uuid NOT NULL, stage text NOT NULL, fingerprint text NOT NULL,
            state text NOT NULL DEFAULT 'pending'
                CHECK(state IN ('pending','leased','partial','complete','failed',
                    'evicted')),
            attempt integer NOT NULL DEFAULT 0, expires timestamptz, output_count
                integer,
            CHECK ((state='complete') = (output_count IS NOT NULL) AND output_count>=0),
            CHECK ((state='leased') = (expires IS NOT NULL)),
            FOREIGN KEY(site_id,segment_id) REFERENCES archive_segments(site_id,id),
            UNIQUE(segment_id,stage,fingerprint), UNIQUE(site_id,id,segment_id)
        """,
        "attempts": """
            work_id uuid NOT NULL, number integer NOT NULL, started timestamptz
                DEFAULT now(),
            FOREIGN KEY(site_id,work_id) REFERENCES archive_feature_work(site_id,id),
            UNIQUE(work_id,number)
        """,
        "tracks": """
            work_id uuid NOT NULL, local_key text NOT NULL,
            start_us bigint NOT NULL, end_us bigint NOT NULL CHECK(end_us>=start_us),
            FOREIGN KEY(site_id,work_id) REFERENCES archive_feature_work(site_id,id),
            UNIQUE(work_id,local_key)
        """,
        "observations": """
            track_id uuid NOT NULL, frame bigint NOT NULL, offset_us bigint NOT NULL,
            evidence jsonb NOT NULL,
            FOREIGN KEY(site_id,track_id) REFERENCES archive_tracks(site_id,id),
            UNIQUE(track_id,frame)
        """,
        "media": """
            observation_id uuid NOT NULL, locator text NOT NULL, expires timestamptz,
            FOREIGN KEY(site_id,observation_id) REFERENCES
                archive_observations(site_id,id),
            UNIQUE(observation_id,locator)
        """,
        "import_batches": """
            origin text NOT NULL, manifest_digest text NOT NULL
        """,
        "legacy_links": """
            batch_id uuid NOT NULL, origin text NOT NULL, run_id text NOT NULL,
            kind text NOT NULL, local_key text NOT NULL, mapping_version text NOT NULL,
            destination uuid, digest text NOT NULL, reason text NOT NULL,
            FOREIGN KEY(site_id,batch_id) REFERENCES archive_import_batches(site_id,id),
            UNIQUE(site_id,origin,run_id,kind,local_key,mapping_version)
        """,
    }
    for name, columns in tables.items():
        op.execute(
            f"""CREATE TABLE archive_{name} (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            site_id uuid NOT NULL REFERENCES archive_sites(id),
            UNIQUE(site_id,id), {columns})"""
        )
    for name, owner, size in (
        ("appearance", "tracks", 1280),
        ("semantic", "media", 512),
    ):
        op.execute(
            f"""CREATE TABLE archive_{name}_vectors (
            site_id uuid NOT NULL, owner_id uuid NOT NULL, model_id uuid NOT NULL,
            dimensions integer GENERATED ALWAYS AS ({size}) STORED,
            embedding vector({size}) NOT NULL, PRIMARY KEY(owner_id,model_id),
            FOREIGN KEY(site_id,owner_id) REFERENCES archive_{owner}(site_id,id),
            FOREIGN KEY(site_id,model_id,dimensions)
                REFERENCES archive_model_versions(site_id,id,dimensions))"""
        )
        op.execute(
            f"CREATE INDEX archive_{name}_model ON "
            f"archive_{name}_vectors(site_id,model_id)"
        )
    op.execute("CREATE INDEX archive_leases ON archive_feature_work(state,expires)")
    op.execute(
        "CREATE INDEX archive_inputs_revision ON archive_segment_inputs(revision_id)"
    )
    op.execute(
        "CREATE INDEX archive_segments_time ON archive_segments(site_id,starts_at)"
    )


def downgrade():
    for name in (
        "semantic_vectors",
        "appearance_vectors",
        "legacy_links",
        "import_batches",
        "media",
        "observations",
        "tracks",
        "attempts",
        "feature_work",
        "model_versions",
        "segment_inputs",
        "segments",
        "revision_status",
    ):
        op.execute(f"DROP TABLE archive_{name}")
    op.execute("DROP TRIGGER archive_immutable ON archive_recording_revisions")
    op.execute("DROP FUNCTION archive_frozen_revision()")
