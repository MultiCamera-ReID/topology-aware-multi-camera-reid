# R11e clothing retrieval check

On Sequence 1 the colour swaps first diverged at rank **2**. The old queries gave identical rankings. The two new query vectors had cosine **0.974094**. Their top 1/5/10 lists shared **1/3/5** tracks respectively. Both still lead with the same track. This demonstrates a change in retrieval order. It does not establish which outfit is present.

## Method

Used the isolated eight-camera index for 25 December 2026 in Asia/Kolkata. Within each row both queries used the same submitted request and the same set of track IDs. Called the worker's SemanticEncoder.text and the API's relevance _rank_slice directly with the 512-dimensional CLIP vectors, retaining each track's best observation. No query-vector cache exists on this path. Worker model reuse, gallery fingerprint e1665ced2b955eb4e9f42435b1e2c55cf3d226560981051d06bcc730f31a380f, cosine scoring and photo inference are unchanged. Future query caches must key on model, interpretation version and exact normalized query.

SEARCH-030/031 use 12:45 to 12:56, 035 ends at 12:50 and 036 at 12:55. The 036 alternative is an offline diagnostic only. The UI asks for clarification. OBS-01 through 11 use representative positive clothing descriptions from the [audit](SEARCH_PROMPT_AUDIT.md) over 12:40:04 to 12:59:50. This isolates appearance from camera parsing, actions and unsupported bag conditions. OBS-12 uses 12:45:00 to 12:45:10 across all cameras with C5 as a negative control. The parser retained vest and omitted safety. These are controlled comparisons, not reproductions of every original UI filter.

## Before and after

Cosine compares the old and new text vectors. Shared counts are the intersection sizes of the old and new top 1/5/10 track sets. Times identify ranked observations. All descriptions are exact encoder inputs.

| Case | Old | New | Cosine | Tracks | Shared 1/5/10 | Old first | New first |
|---|---|---|---:|---:|---|---|---|
| 030 | a person wearing blue red jacket jeans | a person wearing a red jacket and blue jeans | 0.953443 | 3349 | 0/2/2 | C4 12:47:23 | C5 12:55:34 |
| 031 | a person wearing blue red jacket jeans | a person wearing a blue jacket and red jeans | 0.949590 | 3349 | 0/2/3 | C4 12:47:23 | C5 12:55:34 |
| 035 | a person wearing blue | a person wearing glasses and a blue hat | 0.753187 | 1532 | 0/2/3 | C0 12:49:54 | C0 12:49:16 |
| 036 | a person wearing blue red shirt | a person wearing a red shirt or a blue shirt | 0.960432 | 2939 | 1/3/7 | C6 12:48:52 | C6 12:48:52 |
| OBS-01 | a person wearing black jacket | a person wearing a black jacket | 0.995396 | 6017 | 1/4/7 | C2 12:55:23 | C2 12:55:23 |
| OBS-02 | a person wearing black white jacket trousers | a person wearing a black jacket and white trousers | 0.968910 | 6017 | 1/3/7 | C5 12:50:33 | C5 12:50:33 |
| OBS-03 | a person wearing orange hoodie pants | a person wearing an orange hoodie and dark pants | 0.955449 | 6017 | 1/4/8 | C0 12:58:46 | C0 12:58:46 |
| OBS-04 | a person wearing black white coat top | a person wearing a black coat and a white top | 0.936075 | 6017 | 0/1/3 | C1 12:45:51 | C7 12:41:39 |
| OBS-05 | a person wearing blue red hoodie jeans | a person wearing a bright red hoodie and blue jeans | 0.935443 | 6017 | 1/2/4 | C7 12:58:57 | C7 12:58:57 |
| OBS-06 | a person wearing blue white jeans shirt | a person wearing a white t-shirt and blue jeans | 0.914128 | 6017 | 1/2/5 | C4 12:47:23 | C4 12:47:23 |
| OBS-07 | a person wearing blue jacket jeans | a person wearing a dark jacket and blue jeans | 0.949385 | 6017 | 0/0/3 | C5 12:41:59 | C0 12:40:04 |
| OBS-08 | a person wearing black blue jacket trousers | a person wearing a blue denim jacket and black trousers | 0.894327 | 6017 | 0/0/0 | C0 12:59:25 | C7 12:58:55 |
| OBS-09 | a person wearing red sweater trousers | a person wearing a bright red sweater and khaki trousers | 0.923617 | 6017 | 0/1/6 | C5 12:55:34 | C0 12:56:11 |
| OBS-10 | a person wearing white yellow hoodie pants | a person wearing a yellow hoodie and white pants | 0.965151 | 6017 | 1/3/8 | C7 12:42:18 | C7 12:42:18 |
| OBS-11 | a person wearing blue red jeans sweater | a person wearing a red sweater and blue jeans | 0.950603 | 6017 | 0/4/6 | C7 12:42:33 | C2 12:56:05 |
| OBS-12 | a person | a person wearing a vest | 0.742938 | 46 | 0/2/6 | C1 12:45:00 | C7 12:45:08 |

## Observation proximity

Rank of the first returned observation within five seconds of the audit time on the indicated camera. A dash means no such observation. Smaller rank is better for this proxy. Hits at 1/5/10 are binary. A matching time may show someone else. Identity and clothing accuracy, including any true regressions, need reviewed crops or labels.

| Probe | Camera and time | Old rank | New rank | Old hits | New hits | Proxy change |
|---|---|---:|---:|---|---|---|
| OBS-01 | C0 12:42:04 | 325 | 412 | 0/0/0 | 0/0/0 | regression |
| OBS-02 | C0 12:45:04 | 635 | 742 | 0/0/0 | 0/0/0 | regression |
| OBS-03 | C1 12:45:04 | 347 | 81 | 0/0/0 | 0/0/0 | improved |
| OBS-04 | C2 12:42:04 | 295 | 195 | 0/0/0 | 0/0/0 | improved |
| OBS-05 | C2 12:45:15 | 799 | 972 | 0/0/0 | 0/0/0 | regression |
| OBS-06 | C2 12:50:04 | 905 | 127 | 0/0/0 | 0/0/0 | improved |
| OBS-07 | C4 12:42:04 | 430 | 170 | 0/0/0 | 0/0/0 | improved |
| OBS-08 | C4 12:50:04 | 267 | 30 | 0/0/0 | 0/0/0 | improved |
| OBS-09 | C5 12:55:04 | 23 | 4 | 0/0/0 | 0/1/1 | improved |
| OBS-10 | C6/C7 12:45:04 | 81 | 45 | 0/0/0 | 0/0/0 | improved |
| OBS-11 | C7 12:55:04 | 15 | 10 | 0/0/0 | 0/0/1 | improved |
| OBS-12 | C5 12:45:04 | - | - | 0/0/0 | 0/0/0 | negative control |

## Swap fixture

| Rank | Baseline both | Red jacket and blue jeans | Blue jacket and red jeans |
|---:|---|---|---|
| 1 | C4 12:47:23 | C5 12:55:34 | C5 12:55:34 |
| 2 | C3 12:53:46 | C5 12:48:11 | C7 12:55:04 |
| 3 | C5 12:55:34 | C7 12:55:04 | C7 12:55:02 |
| 4 | C7 12:55:41 | C7 12:45:08 | C5 12:48:11 |
| 5 | C5 12:48:11 | C0 12:53:17 | C5 12:55:20 |
| 6 | C0 12:49:54 | C7 12:45:00 | C0 12:52:00 |
| 7 | C0 12:54:35 | C7 12:55:02 | C7 12:45:00 |
| 8 | C7 12:54:31 | C5 12:52:57 | C1 12:55:47 |
| 9 | C5 12:47:22 | C6 12:45:03 | C5 12:55:26 |
| 10 | C3 12:50:20 | C0 12:51:49 | C0 12:54:34 |
