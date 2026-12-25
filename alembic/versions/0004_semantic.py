"""Independent CLIP crop index and resumable work queue."""

from alembic import op

revision = "0004_semantic"
down_revision = "0003_recordings"


def upgrade():
    op.execute("""
        CREATE TABLE semantic_jobs (
            run_id text REFERENCES runs(id) ON DELETE CASCADE,
            model text NOT NULL, error text,
            PRIMARY KEY(run_id,model)
        )
    """)
    op.execute("""
        CREATE TABLE semantic_crops (
            run_id text, model text, track text, frame integer,
            quality real NOT NULL, embedding vector(512),
            PRIMARY KEY(run_id,model,track,frame),
            FOREIGN KEY(run_id,model) REFERENCES semantic_jobs ON DELETE CASCADE,
            FOREIGN KEY(run_id,track) REFERENCES tracklets(run_id,key) ON DELETE CASCADE
        )
    """)
    op.execute("""CREATE INDEX semantic_pending ON semantic_crops(model,run_id)
                   WHERE embedding IS NULL""")


def downgrade():
    op.drop_table("semantic_crops")
    op.drop_table("semantic_jobs")
