# Repository layout and pre-merge cleanup

Start with the [release tracker](../architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md), [feature catalogue](FINAL_PRODUCT_FEATURES.md), [edit register](EDIT.md) and [local acceptance record](../architecture/LOCAL_RELEASE_ACCEPTANCE.md). The [project history](../../archive/project-history/README.md) preserves earlier decisions and evidence.

Run current tools with `python -m scripts.processing.<module>` from the repository root. Historical tools may need the original test fixtures and acceptance environment. Use Git history to retrieve the original runnable snapshot.

Database names, migrations, existing Compose project labels, network and volume names remain stable to preserve the installed deployment. In this workspace the primary stack's Compose identity is `personreid-r0`, including `personreid-r0_default` and `personreid-r0_postgres_data`. Container display names use `personreid-local-*`. A future Compose recreation may regenerate names for the existing project. Use the original Compose project and config set to manage it, or address containers by service in Compose. The rehearsal and primary preview ports are unchanged. Existing artifact directories and recorded evidence identifiers keep their original names.

The isolated frontends on 5178, 5180 and 5183 use their respective backend names in their bind-mounted nginx config. For a naming rollback, use the container table in reverse and revert those nginx upstreams before reloading nginx. No container recreation, database upgrade or volume migration is needed.

## File locations

| Previous path | Current path |
| --- | --- |
| `.github/workflows/phase7.yml` | [current file](../../.github/workflows/backend-tests.yml) |
| `PROJECT_AUDIT.md` | [current file](../../archive/project-history/reports/PROJECT_AUDIT.md) |
| `configs/pipeline_phase51.yaml` | [current file](../../configs/pipeline_scout_tracking.yaml) |
| `docs/architecture/M0_AUDIT.md` | [current file](../../archive/project-history/architecture/initial_repository_audit.md) |
| `docs/architecture/M10_CONVERSATIONAL_PROMPTS.md` | [current file](../../archive/project-history/architecture/conversational_prompts.md) |
| `docs/architecture/M11_PERFORMANCE.md` | [current file](../../archive/project-history/architecture/performance.md) |
| `docs/architecture/M12_INDEXING.md` | [current file](../../archive/project-history/architecture/continuous_archive_indexing.md) |
| `docs/architecture/M13_CACHE_LIFECYCLE.md` | [current file](../../archive/project-history/architecture/cache_lifecycle.md) |
| `docs/architecture/M14_SOURCE_SIMULATOR.md` | [current file](../../archive/project-history/architecture/source_simulator.md) |
| `docs/architecture/M15_ARCHIVE_UI.md` | [current file](../../archive/project-history/architecture/archive_ui.md) |
| `docs/architecture/M1_IMPLEMENTATION_PLAN.md` | [current file](../../archive/project-history/architecture/initial_archive_platform_plan.md) |
| `docs/architecture/M1_REHEARSAL.md` | [current file](../../archive/project-history/architecture/development_environment_rehearsal.md) |
| `docs/architecture/M2_REGISTRY.md` | [current file](../../archive/project-history/architecture/registry.md) |
| `docs/architecture/M3_DISCOVERY.md` | [current file](../../archive/project-history/architecture/discovery.md) |
| `docs/architecture/M4_TOPOLOGY.md` | [current file](../../archive/project-history/architecture/topology.md) |
| `docs/architecture/M5_ON_DEMAND.md` | [current file](../../archive/project-history/architecture/on_demand.md) |
| `docs/architecture/M6_PROMPT_PLANNING.md` | [current file](../../archive/project-history/architecture/prompt_planning.md) |
| `docs/architecture/M7_ARCHIVE_SEARCH.md` | [current file](../../archive/project-history/architecture/archive_search_foundation.md) |
| `docs/architecture/M8_TOPOLOGY_ASSOCIATION.md` | [current file](../../archive/project-history/architecture/topology_association.md) |
| `docs/architecture/M9_EXTENDED_PROMPTS.md` | [current file](../../archive/project-history/architecture/extended_prompts.md) |
| `docs/architecture/V2_R0_BASELINE.md` | [current file](../../archive/project-history/architecture/revision_baseline.md) |
| `docs/architecture/V2_R10_IMPLEMENTATION_PLAN.md` | [current file](../../archive/project-history/architecture/operator_experience_revision_plan.md) |
| `docs/architecture/V2_R10_LOCAL.md` | [current file](../../docs/architecture/LOCAL_RELEASE_ACCEPTANCE.md) |
| `docs/architecture/V2_R11_IMPLEMENTATION_PLAN.md` | [current file](../../archive/project-history/architecture/search_and_workflow_revision_plan.md) |
| `docs/architecture/V2_R1_ARCHIVE_SETUP.md` | [current file](../../archive/project-history/architecture/archive_setup.md) |
| `docs/architecture/V2_R2_CAMERA_WALL.md` | [current file](../../archive/project-history/architecture/camera_wall.md) |
| `docs/architecture/V2_R3B_INDEXING_FOUNDATION.md` | [current file](../../archive/project-history/architecture/indexing_foundation.md) |
| `docs/architecture/V2_R3C_INDEXED_SEARCH.md` | [current file](../../archive/project-history/architecture/indexed_search.md) |
| `docs/architecture/V2_R4_CAMERA_MAP.md` | [current file](../../archive/project-history/architecture/camera_map.md) |
| `docs/architecture/V2_R5_PERSON_INVESTIGATION.md` | [current file](../../archive/project-history/architecture/person_investigation.md) |
| `docs/architecture/V2_R6A_INDEXING_OPERATIONS.md` | [current file](../../archive/project-history/architecture/indexing_operations.md) |
| `docs/architecture/V2_R6B_MAP_SUGGESTIONS.md` | [current file](../../archive/project-history/architecture/map_suggestions.md) |
| `docs/architecture/V2_R6C_AUTOMATIC_MAP_UPDATES.md` | [current file](../../archive/project-history/architecture/automatic_map_updates.md) |
| `docs/architecture/V2_R7C_CAPACITY.md` | [current file](../../archive/project-history/architecture/scout_indexing_capacity.md) |
| `docs/architecture/V2_R7E_REHEARSAL.md` | [current file](../../archive/project-history/architecture/scout_showcase_rehearsal.md) |
| `docs/architecture/V2_R8H_LOCAL.md` | [current file](../../archive/project-history/architecture/operator_rehearsal.md) |
| `docs/architecture/V2_R9_IMPLEMENTATION_PLAN.md` | [current file](../../archive/project-history/architecture/operator_ui_revision_plan.md) |
| `docs/decisions/R6_capacity_decision.md` | [current file](../../archive/project-history/reports/single_server_capacity_decision.md) |
| `docs/decisions/R6_capacity_kit/README.md` | [current file](../../archive/project-history/decisions/capacity-study-kit/README.md) |
| `docs/decisions/R6_capacity_kit/audit.py` | [current file](../../archive/project-history/decisions/capacity-study-kit/audit.py) |
| `docs/decisions/R6_capacity_kit/capacity.py` | [current file](../../archive/project-history/decisions/capacity-study-kit/capacity.py) |
| `docs/decisions/R6_capacity_kit/compare_batches.py` | [current file](../../archive/project-history/decisions/capacity-study-kit/compare_batches.py) |
| `docs/decisions/R6_capacity_kit/test_kit.py` | [current file](../../archive/project-history/decisions/capacity-study-kit/test_kit.py) |
| `docs/decisions/R6_capacity_kit/worker.patch` | [current file](../../archive/project-history/decisions/capacity-study-kit/worker.patch) |
| `docs/design/camera-review.html` | [current file](../../archive/project-history/design/camera-review.html) |
| `docs/design/step_01_review.md` | [current file](../../archive/project-history/design/baseline_screen_review.md) |
| `docs/guides/R10D_INDEPENDENT_BROWSER_QA.md` | [current file](../../archive/project-history/reports/independent_browser_qa.md) |
| `docs/guides/R11E_RETRIEVAL_CHECK.md` | [current file](../../archive/project-history/reports/clothing_retrieval_check.md) |
| `docs/guides/R11G_SEARCH_CHECKS.md` | [current file](../../archive/project-history/reports/search_ordering_and_conversation_checks.md) |
| `docs/guides/R11H_REGRESSION_REPORT.md` | [current file](../../archive/project-history/reports/search_and_operator_regression_report.md) |
| `docs/guides/SEARCH_PROMPT_AUDIT.md` | [current file](../../archive/project-history/reports/SEARCH_PROMPT_AUDIT.md) |
| `docs/guides/step12_metrics.json` | [current file](../../archive/project-history/reports/scout_product_review_metrics.json) |
| `docs/planning/01_scope_and_v1_definition.md` | [current file](../../archive/project-history/planning/scope_and_definition.md) |
| `docs/planning/03_technology_stack_and_architecture.md` | [current file](../../archive/project-history/planning/technology_stack_and_architecture.md) |
| `docs/planning/04_repository_and_environment_setup.md` | [current file](../../archive/project-history/planning/repository_and_environment_setup.md) |
| `docs/planning/05_evaluation_and_definition_of_done.md` | [current file](../../archive/project-history/planning/evaluation_and_definition_of_done.md) |
| `docs/planning/06_repository_skeleton_implementation_plan.md` | [current file](../../archive/project-history/planning/repository_skeleton_implementation_plan.md) |
| `docs/planning/07_v1_incremental_implementation_plan.md` | [current file](../../archive/project-history/planning/incremental_implementation_plan.md) |
| `docs/planning/08_scout_clipreid.md` | [current file](../../archive/project-history/planning/scout_clipreid.md) |
| `docs/planning/09_two_member_parallel_implementation.md` | [current file](../../archive/project-history/planning/two_member_parallel_implementation.md) |
| `docs/planning/10_parallel_ui_and_clipreid.md` | [current file](../../archive/project-history/planning/parallel_ui_and_clipreid.md) |
| `docs/planning/11_incremental_camera_application.md` | [current file](../../archive/project-history/planning/incremental_camera_application.md) |
| `docs/planning/appearance_baseline.md` | [current file](../../archive/project-history/planning/appearance_baseline.md) |
| `docs/planning/college_stage1.md` | [current file](../../archive/project-history/planning/college_gpu_prompt_training.md) |
| `docs/planning/phase_0.md` | [current file](../../archive/project-history/planning/scout_foundation_and_evaluation.md) |
| `docs/planning/phase_4_topology.md` | [current file](../../archive/project-history/planning/camera_geometry_and_timing.md) |
| `docs/planning/phase_5_1_results.md` | [current file](../../archive/project-history/planning/detector_selection_results.md) |
| `docs/planning/phase_5_2_results.md` | [current file](../../archive/project-history/planning/full_tracking_validation.md) |
| `docs/planning/phase_5_results.md` | [current file](../../archive/project-history/planning/automatic_tracking_results.md) |
| `docs/planning/phase_6_1_results.md` | [current file](../../archive/project-history/planning/identity_accuracy_analysis.md) |
| `docs/planning/phase_6_results.md` | [current file](../../archive/project-history/planning/global_identity_resolution.md) |
| `docs/planning/phase_7_results.md` | [current file](../../archive/project-history/planning/storage_and_api_results.md) |
| `docs/planning/phase_8_results.md` | [current file](../../archive/project-history/planning/scout_demo_review.md) |
| `docs/planning/scout_pilot.md` | [current file](../../archive/project-history/planning/scout_pilot.md) |
| `scripts/processing/h4h5_22_25_cam_ui_browser.py` | [current file](../../scripts/processing/large_camera_site_browser.py) |
| `scripts/processing/h4h5_wall_sync_browser.py` | [current file](../../scripts/processing/camera_playback_sync_browser.py) |
| `scripts/processing/h4h5_workflow_acceptance.py` | [current file](../../scripts/processing/operator_workflow_acceptance.py) |
| `scripts/processing/r10b_browser.py` | [current file](../../scripts/processing/search_scope_browser.py) |
| `scripts/processing/r10b_modes.py` | [current file](../../scripts/processing/search_input_modes.py) |
| `scripts/processing/r10c_browser.py` | [current file](../../scripts/processing/playback_photo_handoff_browser.py) |
| `scripts/processing/r10e_browser.py` | [current file](../../scripts/processing/search_history_browser.py) |
| `scripts/processing/r11a_access_browser.py` | [current file](../../scripts/processing/site_access_browser.py) |
| `scripts/processing/r11a_storage_browser.py` | [current file](../../scripts/processing/browser_storage_reliability.py) |
| `scripts/processing/r11a_storage_recovery_browser.py` | [current file](../../scripts/processing/browser_storage_recovery.py) |
| `scripts/processing/r11b_evidence_ui_browser.py` | [current file](../../scripts/processing/evidence_review_browser.py) |
| `scripts/processing/r11b_playback_browser.py` | [current file](../../scripts/processing/playback_performance_browser.py) |
| `scripts/processing/r11h_d01_browser.py` | [current file](../../scripts/processing/photo_search_regression.py) |
| `scripts/processing/r11h_search_browser.py` | [current file](../../scripts/processing/search_prompt_regression.py) |
| `scripts/processing/r11h_summary.py` | [current file](../../scripts/processing/search_regression_summary.py) |
| `scripts/processing/r11h_ui_regression.py` | [current file](../../scripts/processing/operator_ui_regression.py) |
| `scripts/processing/r7c_capacity.sql` | [current file](../../scripts/processing/indexing_capacity.sql) |
| `scripts/processing/r7c_schedule.py` | [current file](../../scripts/processing/bounded_indexing_schedule.py) |
| `scripts/processing/r7d_browser.py` | [current file](../../scripts/processing/indexed_archive_browser.py) |
| `scripts/processing/r7d_search.py` | [current file](../../scripts/processing/indexed_search_benchmark.py) |
| `scripts/processing/r7e_rehearsal.py` | [current file](../../scripts/processing/archive_showcase_rehearsal.py) |
| `scripts/processing/r8a_browser.py` | [current file](../../scripts/processing/workspace_navigation_browser.py) |
| `scripts/processing/r8b_browser.py` | [current file](../../scripts/processing/archive_registration_browser.py) |
| `scripts/processing/r8c_browser.py` | [current file](../../scripts/processing/indexing_recovery_browser.py) |
| `scripts/processing/r8d_browser.py` | [current file](../../scripts/processing/storage_cleanup_browser.py) |
| `scripts/processing/r8g_browser.py` | [current file](../../scripts/processing/journey_review_browser.py) |
| `scripts/processing/r8h_rehearsal.py` | [current file](../../archive/project-history/scripts/operator_workflow_rehearsal.py) |
| `scripts/processing/r8h_wall.py` | [current file](../../scripts/processing/camera_wall_layout_browser.py) |
| `scripts/processing/r9c_browser.py` | [current file](../../scripts/processing/photo_search_browser.py) |
| `scripts/processing/r9d_browser.py` | [current file](../../scripts/processing/archive_setup_browser.py) |
| `scripts/processing/r9e_browser.py` | [current file](../../scripts/processing/map_suggestions_browser.py) |
| `scripts/processing/r9g_browser.py` | [current file](../../archive/project-history/scripts/coverage_journey_handoff_browser.py) |
| `scripts/processing/r9h_r10k_perf_benchmark.py` | [current file](../../scripts/processing/archive_search_latency_benchmark.py) |
| `scripts/processing/review_status_browser.py` | [current file](../../archive/project-history/scripts/legacy_search_review_browser.py) |
| `tests/fixtures/r11h_fresh_prompts.json` | [current file](../../tests/fixtures/search_fresh_prompts.json) |
| `tests/fixtures/r11h_photo_modes.json` | [current file](../../tests/fixtures/search_photo_modes.json) |
| `tests/fixtures/r11h_search_matrix.json` | [current file](../../tests/fixtures/search_prompt_matrix.json) |
| `tests/integration/test_phase5_worker.py` | [current file](../../tests/integration/test_tracking_worker.py) |
| `tests/integration/test_phase7_database.py` | [current file](../../tests/integration/test_descriptor_database.py) |
| `tests/unit/test_phase5.py` | [current file](../../tests/unit/test_tracking_pipeline.py) |
| `tests/unit/test_phase51.py` | [current file](../../tests/unit/test_tracking_evaluation_protocol.py) |
| `tests/unit/test_phase5_metrics.py` | [current file](../../tests/unit/test_tracking_metrics.py) |
| `tests/unit/test_phase6.py` | [current file](../../tests/unit/test_topology_replay.py) |
| `tests/unit/test_phase7.py` | [current file](../../tests/unit/test_reid_api.py) |
| `tests/unit/test_phase71.py` | [current file](../../tests/unit/test_encoder_selection.py) |
| `tests/unit/test_phase8.py` | [current file](../../tests/unit/test_recorded_preview.py) |
| `tests/unit/test_r11h_matrix.py` | [current file](../../tests/unit/test_search_matrix.py) |
| `tests/unit/test_r11h_summary.py` | [current file](../../tests/unit/test_search_regression_summary.py) |

## Local container names

| Previous name | Current name |
| --- | --- |
| `h4h5-isolated-backend` | `personreid-acceptance-backend` |
| `h4h5-isolated-web` | `personreid-acceptance-web` |
| `milestone-e-check-backend-1` | `personreid-legacy-match-review-backend-1` |
| `milestone-e-check-postgres-1` | `personreid-legacy-match-review-postgres-1` |
| `milestone-e-check-ui-1` | `personreid-legacy-match-review-ui-1` |
| `milestone-e-check-web-1` | `personreid-legacy-match-review-web-1` |
| `personreid-r0-backend-1` | `personreid-local-backend-1` |
| `personreid-r0-postgres-1` | `personreid-local-postgres-1` |
| `personreid-r0-web-1` | `personreid-local-web-1` |
| `r11a-isolated-backend` | `personreid-regression-backend` |
| `r11a-isolated-web` | `personreid-regression-web` |
| `r8c-isolated-backend-1` | `personreid-legacy-indexing-backend-1` |
| `r8c-isolated-postgres-1` | `personreid-legacy-indexing-postgres-1` |
| `r8c-isolated-web-1` | `personreid-legacy-indexing-web-1` |
| `r9a-check-backend-1` | `personreid-legacy-photo-search-backend-1` |
| `r9a-check-postgres-1` | `personreid-legacy-photo-search-postgres-1` |
| `r9a-check-web-1` | `personreid-legacy-photo-search-web-1` |
| `r9d-check-backend-1` | `personreid-legacy-archive-setup-backend-1` |
| `r9d-check-postgres-1` | `personreid-legacy-archive-setup-postgres-1` |
| `r9d-check-web-1` | `personreid-legacy-archive-setup-web-1` |
| `scout-m11-backend-1` | `personreid-legacy-performance-backend-1` |
| `scout-m11-postgres-1` | `personreid-legacy-performance-postgres-1` |
| `scout-m12-backend-1` | `personreid-legacy-scheduler-backend-1` |
| `scout-m12-postgres-1` | `personreid-legacy-scheduler-postgres-1` |
| `scout-m3-preview-backend-1` | `personreid-legacy-discovery-backend-1` |
| `scout-m3-preview-postgres-1` | `personreid-legacy-discovery-postgres-1` |
| `scout-m3-preview-ui-1` | `personreid-legacy-discovery-ui-1` |
| `scout-m3-preview-web-1` | `personreid-legacy-discovery-web-1` |
| `scout-m4-preview-backend-1` | `personreid-legacy-topology-backend-1` |
| `scout-m4-preview-postgres-1` | `personreid-legacy-topology-postgres-1` |
| `scout-m4-preview-ui-1` | `personreid-legacy-topology-ui-1` |
| `scout-m4-preview-web-1` | `personreid-legacy-topology-web-1` |
| `scout-m5-preview-backend-1` | `personreid-legacy-on-demand-backend-1` |
| `scout-m5-preview-postgres-1` | `personreid-legacy-on-demand-postgres-1` |
| `scout-m5-preview-ui-1` | `personreid-legacy-on-demand-ui-1` |
| `scout-m5-preview-web-1` | `personreid-legacy-on-demand-web-1` |
| `scout05check-backend-1` | `personreid-legacy-tracking-backend-1` |
| `scout05check-postgres-1` | `personreid-legacy-tracking-postgres-1` |
| `scout05check-ui-1` | `personreid-legacy-tracking-ui-1` |
| `scout05check-web-1` | `personreid-legacy-tracking-web-1` |
| `scout7-backend-1` | `personreid-legacy-reidentification-backend-1` |
| `scout7-postgres-1` | `personreid-legacy-reidentification-postgres-1` |
| `scout7-ui-1` | `personreid-legacy-reidentification-ui-1` |
| `scout7-web-1` | `personreid-legacy-reidentification-web-1` |
| `scout7-web-review-1` | `personreid-legacy-reidentification-web-review-1` |

## Verification

The frontend build, four UI formatting tests, 333 unit tests, Compose validation and the documentation link audit passed. Three unit tests were skipped because optional model weights or packages were unavailable. Edge opened Setup and reviewed an indexed search at port 5183. All four preview ports and their site APIs responded after the Docker renames. Container IDs, mounts and the PostgreSQL database list matched the pre-change inventory.

## Final filename review

The file names below describe purpose. The numeric migration sequence and existing Alembic revision IDs remain stable. Training commands, checkpoints and stored artifact names retain their existing identifiers where required for compatibility.

| Previous path | Current path |
| --- | --- |
| `alembic/versions/0002_phase7.py` | [current file](../../alembic/versions/0002_run_and_descriptor_storage.py) |
| `app/storage/schema_v1.py` | [current file](../../app/storage/legacy_run_schema.py) |
| `archive/project-history/architecture/M0_AUDIT.md` | [current file](../../archive/project-history/architecture/initial_repository_audit.md) |
| `archive/project-history/architecture/M10_CONVERSATIONAL_PROMPTS.md` | [current file](../../archive/project-history/architecture/conversational_prompts.md) |
| `archive/project-history/architecture/M11_PERFORMANCE.md` | [current file](../../archive/project-history/architecture/performance.md) |
| `archive/project-history/architecture/M12_INDEXING.md` | [current file](../../archive/project-history/architecture/continuous_archive_indexing.md) |
| `archive/project-history/architecture/M13_CACHE_LIFECYCLE.md` | [current file](../../archive/project-history/architecture/cache_lifecycle.md) |
| `archive/project-history/architecture/M14_SOURCE_SIMULATOR.md` | [current file](../../archive/project-history/architecture/source_simulator.md) |
| `archive/project-history/architecture/M15_ARCHIVE_UI.md` | [current file](../../archive/project-history/architecture/archive_ui.md) |
| `archive/project-history/architecture/M1_IMPLEMENTATION_PLAN.md` | [current file](../../archive/project-history/architecture/initial_archive_platform_plan.md) |
| `archive/project-history/architecture/M1_REHEARSAL.md` | [current file](../../archive/project-history/architecture/development_environment_rehearsal.md) |
| `archive/project-history/architecture/M2_REGISTRY.md` | [current file](../../archive/project-history/architecture/registry.md) |
| `archive/project-history/architecture/M3_DISCOVERY.md` | [current file](../../archive/project-history/architecture/discovery.md) |
| `archive/project-history/architecture/M4_TOPOLOGY.md` | [current file](../../archive/project-history/architecture/topology.md) |
| `archive/project-history/architecture/M5_ON_DEMAND.md` | [current file](../../archive/project-history/architecture/on_demand.md) |
| `archive/project-history/architecture/M6_PROMPT_PLANNING.md` | [current file](../../archive/project-history/architecture/prompt_planning.md) |
| `archive/project-history/architecture/M7_ARCHIVE_SEARCH.md` | [current file](../../archive/project-history/architecture/archive_search_foundation.md) |
| `archive/project-history/architecture/M8_TOPOLOGY_ASSOCIATION.md` | [current file](../../archive/project-history/architecture/topology_association.md) |
| `archive/project-history/architecture/M9_EXTENDED_PROMPTS.md` | [current file](../../archive/project-history/architecture/extended_prompts.md) |
| `archive/project-history/architecture/V2_R0_BASELINE.md` | [current file](../../archive/project-history/architecture/revision_baseline.md) |
| `archive/project-history/architecture/V2_R10_IMPLEMENTATION_PLAN.md` | [current file](../../archive/project-history/architecture/operator_experience_revision_plan.md) |
| `archive/project-history/architecture/V2_R11_IMPLEMENTATION_PLAN.md` | [current file](../../archive/project-history/architecture/search_and_workflow_revision_plan.md) |
| `archive/project-history/architecture/V2_R1_ARCHIVE_SETUP.md` | [current file](../../archive/project-history/architecture/archive_setup.md) |
| `archive/project-history/architecture/V2_R2_CAMERA_WALL.md` | [current file](../../archive/project-history/architecture/camera_wall.md) |
| `archive/project-history/architecture/V2_R3B_INDEXING_FOUNDATION.md` | [current file](../../archive/project-history/architecture/indexing_foundation.md) |
| `archive/project-history/architecture/V2_R3C_INDEXED_SEARCH.md` | [current file](../../archive/project-history/architecture/indexed_search.md) |
| `archive/project-history/architecture/V2_R4_CAMERA_MAP.md` | [current file](../../archive/project-history/architecture/camera_map.md) |
| `archive/project-history/architecture/V2_R5_PERSON_INVESTIGATION.md` | [current file](../../archive/project-history/architecture/person_investigation.md) |
| `archive/project-history/architecture/V2_R6A_INDEXING_OPERATIONS.md` | [current file](../../archive/project-history/architecture/indexing_operations.md) |
| `archive/project-history/architecture/V2_R6B_MAP_SUGGESTIONS.md` | [current file](../../archive/project-history/architecture/map_suggestions.md) |
| `archive/project-history/architecture/V2_R6C_AUTOMATIC_MAP_UPDATES.md` | [current file](../../archive/project-history/architecture/automatic_map_updates.md) |
| `archive/project-history/architecture/V2_R7C_CAPACITY.md` | [current file](../../archive/project-history/architecture/scout_indexing_capacity.md) |
| `archive/project-history/architecture/V2_R7E_REHEARSAL.md` | [current file](../../archive/project-history/architecture/scout_showcase_rehearsal.md) |
| `archive/project-history/architecture/V2_R8H_LOCAL.md` | [current file](../../archive/project-history/architecture/operator_rehearsal.md) |
| `archive/project-history/architecture/V2_R9_IMPLEMENTATION_PLAN.md` | [current file](../../archive/project-history/architecture/operator_ui_revision_plan.md) |
| `archive/project-history/design/step_01_review.md` | [current file](../../archive/project-history/design/baseline_screen_review.md) |
| `archive/project-history/planning/01_scope_and_v1_definition.md` | [current file](../../archive/project-history/planning/scope_and_definition.md) |
| `archive/project-history/planning/03_technology_stack_and_architecture.md` | [current file](../../archive/project-history/planning/technology_stack_and_architecture.md) |
| `archive/project-history/planning/04_repository_and_environment_setup.md` | [current file](../../archive/project-history/planning/repository_and_environment_setup.md) |
| `archive/project-history/planning/05_evaluation_and_definition_of_done.md` | [current file](../../archive/project-history/planning/evaluation_and_definition_of_done.md) |
| `archive/project-history/planning/06_repository_skeleton_implementation_plan.md` | [current file](../../archive/project-history/planning/repository_skeleton_implementation_plan.md) |
| `archive/project-history/planning/07_v1_incremental_implementation_plan.md` | [current file](../../archive/project-history/planning/incremental_implementation_plan.md) |
| `archive/project-history/planning/08_scout_clipreid.md` | [current file](../../archive/project-history/planning/scout_clipreid.md) |
| `archive/project-history/planning/09_two_member_parallel_implementation.md` | [current file](../../archive/project-history/planning/two_member_parallel_implementation.md) |
| `archive/project-history/planning/10_parallel_ui_and_clipreid.md` | [current file](../../archive/project-history/planning/parallel_ui_and_clipreid.md) |
| `archive/project-history/planning/11_incremental_camera_application.md` | [current file](../../archive/project-history/planning/incremental_camera_application.md) |
| `archive/project-history/planning/college_stage1.md` | [current file](../../archive/project-history/planning/college_gpu_prompt_training.md) |
| `archive/project-history/planning/phase_0.md` | [current file](../../archive/project-history/planning/scout_foundation_and_evaluation.md) |
| `archive/project-history/planning/phase_4_topology.md` | [current file](../../archive/project-history/planning/camera_geometry_and_timing.md) |
| `archive/project-history/planning/phase_5_1_results.md` | [current file](../../archive/project-history/planning/detector_selection_results.md) |
| `archive/project-history/planning/phase_5_2_results.md` | [current file](../../archive/project-history/planning/full_tracking_validation.md) |
| `archive/project-history/planning/phase_5_results.md` | [current file](../../archive/project-history/planning/automatic_tracking_results.md) |
| `archive/project-history/planning/phase_6_1_results.md` | [current file](../../archive/project-history/planning/identity_accuracy_analysis.md) |
| `archive/project-history/planning/phase_6_results.md` | [current file](../../archive/project-history/planning/global_identity_resolution.md) |
| `archive/project-history/planning/phase_7_results.md` | [current file](../../archive/project-history/planning/storage_and_api_results.md) |
| `archive/project-history/planning/phase_8_results.md` | [current file](../../archive/project-history/planning/scout_demo_review.md) |
| `archive/project-history/reports/R10D_INDEPENDENT_BROWSER_QA.md` | [current file](../../archive/project-history/reports/independent_browser_qa.md) |
| `archive/project-history/reports/R11E_RETRIEVAL_CHECK.md` | [current file](../../archive/project-history/reports/clothing_retrieval_check.md) |
| `archive/project-history/reports/R11G_SEARCH_CHECKS.md` | [current file](../../archive/project-history/reports/search_ordering_and_conversation_checks.md) |
| `archive/project-history/reports/R11H_REGRESSION_REPORT.md` | [current file](../../archive/project-history/reports/search_and_operator_regression_report.md) |
| `archive/project-history/reports/R6_capacity_decision.md` | [current file](../../archive/project-history/reports/single_server_capacity_decision.md) |
| `archive/project-history/reports/step12_metrics.json` | [current file](../../archive/project-history/reports/scout_product_review_metrics.json) |
| `docs/architecture/V2_MILESTONES.md` | [current file](../../docs/architecture/archive_platform_delivery_guide.md) |
| `docs/architecture/V2_PROJECT_BLUEPRINT.md` | [current file](../../docs/architecture/archive_platform_blueprint.md) |
| `docs/architecture/V2_REVISED_IMPLEMENTATION_PLAN.md` | [current file](../../docs/architecture/archive_platform_implementation_plan.md) |
| `docs/guides/V2_CLIP_REID_FINETUNING.md` | [current file](../../docs/guides/scout_clipreid_training_plan.md) |
| `docs/guides/V2_SCOUT_DATA_PLAN.md` | [current file](../../docs/guides/scout_dataset_split.md) |
| `docs/guides/V2_SCOUT_VIDEO_CONVERSION.md` | [current file](../../docs/guides/scout_frames_to_video.md) |
| `docs/guides/milestone_e.md` | [current file](../../archive/project-history/reports/product_review_release_record.md) |
| `docs/guides/phase_5_processing.md` | [current file](../../docs/guides/automatic_camera_processing.md) |
| `docs/guides/phase_7_1_encoder_handoff.md` | [current file](../../docs/guides/clipreid_checkpoint_handoff.md) |
| `docs/guides/phase_7_api.md` | [current file](../../docs/guides/local_execution_and_api.md) |
| `docs/guides/phase_8.md` | [current file](../../docs/guides/scout_demo_walkthrough.md) |
| `notebooks/01_detection/.gitkeep` | [current file](../../notebooks/detection/.gitkeep) |
| `notebooks/02_tracking/.gitkeep` | [current file](../../notebooks/tracking/.gitkeep) |
| `notebooks/03_reid/.gitkeep` | [current file](../../notebooks/reid/.gitkeep) |
| `notebooks/04_association/.gitkeep` | [current file](../../notebooks/association/.gitkeep) |
| `scripts/training/stage1.py` | [current file](../../scripts/training/learn_prompts.py) |
| `scripts/training/stage2.py` | [current file](../../scripts/training/finetune_image_encoder.py) |
| `docs/decisions/ADRs/0004-osnet-v1-baseline.md` | [current file](../../docs/decisions/ADRs/0004-osnet-baseline.md) |

The final filename review passed the unit suite (333 passed, three optional skips), frontend build, four formatting tests, Compose configuration and Alembic history checks. The link audit found no new unresolved local references.
