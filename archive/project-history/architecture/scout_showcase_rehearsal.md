# R7e showcase rehearsal

## Local run on 27 December 2026

Use the Sequence 1 eight-camera site and the indexed window on 25 December 2026 from 12:55 to 12:57 Asia/Kolkata. Select Search, set the time range, and plan "a person wearing a red shirt". Review all eight cameras and run the search. Open the evidence, lock a result, review indexed coverage, and find further sightings. Compare suggestions with their source footage before making real review decisions.

The scripted run saved one trial acceptance and one rejection, downloaded PNG and PDF reports, and reopened the investigation through Search History. The reopened decisions and timeline matched. Trial decisions are workflow evidence and should be excluded from identity evaluation.

| Check | Evidence |
|---|---|
| Coverage | Eight cameras, 120 seconds each, zero missing in the selected interval |
| Search to first image | 1.491 seconds, 20 results |
| R7d warm browser baseline | 30 searches, 2.112 s median, 4.699 s p95 |
| Video processing | 96 feature jobs and 61 attempts before and after |
| Worker recovery | R7c worker restart preserved 24 cached jobs and 3,971 JPEGs |
| Model and map | Base appearance fingerprint and published revision 0 recorded in the run JSON |
| Browser evidence | PNG, PDF and JSON under artifacts/r7e/20261227T090651Z |

Run the rehearsal again from the repository root with the local preview and text worker active. Install Playwright in the Python environment used for the command and use Edge.

~~~powershell
python -m scripts.processing.archive_showcase_rehearsal
~~~

Each run creates a new search history entry, a reviewed journey and a dated evidence folder. The repository commit in the report identifies HEAD at run time. The preview may include local changes.

## Full Sequence 2 acceptance

1. Audit the full 22-camera roster and report any missing recordings and source timing gaps. For cameras 0 and 2, the local audit found nine of 1,200 shared frames above 250 ms, with a peak of 451 ms. Review shared visual events where available before treating camera clocks as aligned.
2. Register the verified archive and run scheduled pre-indexing. Record elapsed time, database and media growth, failures and the model fingerprint. Restart the worker and confirm cached work and media persist.
3. Rehearse at least 30 warm prompts with varied time windows and camera scopes. Record first image latency and compare video jobs and attempts before and after. The proposed p95 target is below five seconds.
4. Include an independently reviewed investigation with a verified camera map. Save the map revision and representative footage, review the candidate visits, export the result, and reopen it from History.
5. Record accuracy limitations and unavailable functions. Local R7d found colour and garment confusion. Backpack queries require object detection and are outside the validated search capability. Formal accuracy evaluation follows in M17.

Local R7e is complete. Full R7 acceptance requires the complete Sequence 2 archive and the checks above.
