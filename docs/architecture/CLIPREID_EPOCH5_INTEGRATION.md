# Epoch 5 integration and rollback

## Decision

Integrate support for the optional visual encoder. The active default remains `base`. Final model selection, automatic association and a 22-camera deployment remain separate decisions. The academic chapter is deferred at the project owner's request.

| Evidence | Frozen Rank-1 | Epoch 5 Rank-1 | Frozen mAP | Epoch 5 mAP |
|---|---:|---:|---:|---:|
| [Sequence 1 held-out](CLIPREID_EPOCH5_PHASE6A_REPORT.md), 232 queries | 37.07% | 95.69% | 21.70% | 90.59% |
| [Sequence 2 weak labels](CLIPREID_EPOCH5_PHASE6B_REPORT.md), 637 queries | 6.59% | 33.59% | 4.28% | 24.91% |

The two datasets differ in identity count, camera coverage, gallery and annotation quality. The [transfer audit](CLIPREID_EPOCH5_PHASE6B2_REPORT.md) leaves independent label verification open. Six of 19 high-tier Sequence 2 suggestions were wrong under the available annotations. The [browser rehearsal](CLIPREID_EPOCH5_PHASE6C_REPORT.md) established playback and human decision persistence on short clips. These results support human review only.

## Operator setup

1. Keep the default environment for normal use. An installation without private candidate files can continue to use the frozen model. Keep checkpoints, embeddings and recordings outside Git.
2. For a candidate trial, place the verified private model.json and visual.npz together under `artifacts/encoders/<model ID>/` in the worker and API project root. Use the matching reference checkout and ViT-B-16.pt described in the [checkpoint guide](../guides/clipreid_checkpoint_handoff.md). The visual archive SHA-256 must equal `9db6c8d357d225c470e1046166da44e392255aa4606e7174f853b36266a44feb`.
3. In the disposable trial environment set the two variables below. The policy path shown is for the Compose backend. For a native API use the absolute host path to the same YAML. Do not use the candidate policy for another model.

```dotenv
ARCHIVE_REID_MODEL=0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e
ARCHIVE_REID_POLICY_PATH=/app/configs/experiments/clipreid_epoch5_thresholds.yaml
```

4. Rebuild the backend after code changes, recreate it after environment changes and restart the matching native archive worker. Create a fresh search plan and index appearance features under that model ID and `clip-reid-stage2-cls-proj-v1`. Base and candidate each emit 1,280 dimensions. Keep their galleries separate. Verify the epoch5-conservative-v1 policy, review_only=true, auto_link_enabled=false and zero automatic links before using the trial. A high-tier score requires cosine 0.94 and a 0.02 margin. It still requires review.
5. To roll back, restore `ARCHIVE_REID_MODEL=base`, clear `ARCHIVE_REID_POLICY_PATH`, recreate the API and restart the worker. Create a fresh base plan, check its model and gallery identity, compare a known search with its prior ranking and check saved review history. Retain both registered models and prior indexes while saved investigations reference them. See [rollback rehearsal](CLIPREID_EPOCH5_PHASE5C_REPORT.md).

## Database compatibility

No schema migration or change to user records is needed for this integration. Alembic compares mapped tables with SQLAlchemy metadata. The additional 49 tables created directly by migrations have a separate PostgreSQL 16 definition contract in app/storage/migration_tables.txt. Its 696 rows record tables, columns, constraints and indexes. The check compares against the live catalog, keeps unexpected tables visible and accepts the two equivalent renderings of one site classification constraint seen after dump and restore. Future migrations affecting these tables should update the reviewed definitions from a fresh isolated database and rerun both checks. Never derive the contract from a live installation with unknown drift.

## Verification

The local combined projectV3 trial passed 506 tests with eight skips. Separate worker and tracking runs covered six skipped cases. The final main checkout passed 23 targeted checks. The candidate loaded with its matching policy, failed closed without a policy and switched back to base. Compose configuration was checked with both selections.

Alembic upgrade and check passed on fresh and restored disposable PostgreSQL 16 databases. Deliberately adding an unexpected column triggered drift detection. Concurrent archive claims passed in an isolated database. The second legacy test passed on a disposable restore of the scout7 archive. It replayed eight synthetic camera clocks and checked 1,939 tracks, 161,273 observations with matching evidence and adjusted timestamps, 1,308 identical appearance vectors and 3,660 media records with matching semantic vectors. The fixture used synthetic clock mappings for the test only. No user database was migrated or approved for import.

These checks cover local integration. They do not establish deployment readiness, independent label quality or final model selection.
