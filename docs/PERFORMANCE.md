# Library performance

Results of `python tools/bench_library.py <new-folder>`, the performance run of §15 in
[CHAT_EXCHANGE.md](CHAT_EXCHANGE.md). The run builds synthetic data, drives the same handlers as both
clients and prints JSON. It never reads real histories.

## Data and machine

- 10 Tablerond projects with 10,000 conversations and 1,000,000 messages (860 MiB of text). The text
  is a 20,000-word pseudo-language with a Zipf distribution and log-normal message lengths. An
  identifier appears in every 25th message.
- Two Codex transcripts of 350 MiB each, one plain and one zstd-compressed, imported as copies.
- A folder tree 1,000 levels deep.
- Sources in total: 1,225 MiB.
- Reference machine: a 4-core laptop CPU (Intel Core i7-1165G7, 8 threads), 16 GB of memory and an
  NVMe SSD. Windows 10, Python 3.14.7, SQLite 3.50.4. Times are wall-clock times on that machine.

"Warm" means the same process right after the build. "New process" means a fresh process on the same
catalogue, with the operating system's file cache warm. Each timing is 30 runs unless noted.

## Results (0.11.0)

| Measure | Target (§15) | Warm | New process |
| --- | --- | --- | --- |
| Tree, first page, p95 | < 1 s | 0.40 s | 0.40 s |
| Tree, page far down a 1,000-level tree, p95 | — | 0.17 s | 0.29 s |
| Search for an identifier, p95 | < 2 s | 0.07 s | 0.06 s |
| Search for two common words, median / p95 | < 2 s | 0.69 / 2.41 s | 0.36 / 0.65 s |
| Open a conversation, median | — | 2 ms | 2 ms |
| Open a 350 MiB transcript, first page (3 runs) | — | 0.24 s | 0.22 s |
| Open a late page of it (3 runs) | — | 0.18 s | 0.13 s |
| Peak memory of the process | — | 97 MiB | 57 MiB |

The warm search for common words ran just after a 700 MiB index pass. It is the only measure above its
target. A new process on the same catalogue stays at 0.65 s.

| Build step | Result |
| --- | --- |
| First progress of an import | 0.06 s (target < 2 s) |
| Stop of a running sync | 0.22 s; the tree answered in 97 ms meanwhile |
| Import of 1,000,000 messages | 408 s, about 2,450 messages per second, measured with an owner's write every 0.1 s |
| Text index of them | 618 s in the background |
| Import of both 350 MiB transcripts | 50 s |
| Text index of both transcripts | 313 s in the background |
| Peak memory of the whole build | 97 MiB |
| Catalogue on disk | 2,319 MiB for 1,225 MiB of sources (1.89×), WAL 8 KiB at the end |

The catalogue holds a full copy of every message and both search indexes. With **Index only** retention
there is no copy and the catalogue is much smaller.

### Owner's writes during background work

An owner's change, such as a rename or a move, waits for the write in progress. The run makes a
high-priority write every 0.1 s during each job and records its wait.

| During | Median | p95 | Longest |
| --- | --- | --- | --- |
| Import of 1,000,000 messages | 10 ms | 93 ms | 1.7 s |
| Their text index | 31 ms | 156 ms | 0.6 s |
| Import of a 350 MiB transcript | 0.4 ms | 0.8 ms | 10.2 s, the single write that stores the transcript |
| Its text index (in slices of about 0.25 s) | 285 ms | 733 ms | 1.6 s |

Reading is never blocked: the tree and search read from WAL snapshots during every job.

## Before and after the storage redesign

| Same data: 100,000 messages and 2 × 20 MiB transcripts (107 MiB) | Before | After |
| --- | --- | --- |
| Catalogue and WAL | 957 MiB + 231 MiB (11×) | 198 MiB (1.85×), no WAL left |
| Common-word search | about 24 s already at 4,000 messages | well under 1 s |

| Same data: 100,000 messages, 1,000 conversations | Before | After |
| --- | --- | --- |
| Import | 24.5 s | 20.4 s |
| Text index | 119.3 s | 42.3 s |

| One 350 MiB transcript | Before | After |
| --- | --- | --- |
| Peak memory, import | 913 MiB (both transcripts) | 61 MiB |
| Peak memory, index | about 2.2 GB | 72 MiB |
| Stop of a job | ignored; the job ran to its end (24 s) | 0.2–0.4 s |
| Replacing its index again | 699 s; one batch waited 118 s | 67 s; at most 1 s per batch |

On the full data set, an earlier run of the old layout passed 8 GB, including a 3.9 GB WAL, before the
large transcripts had finished. Text was stored three times: in the copy, in the passage and normalized.
The trigram index kept positions.

What changed:

- The text of a copy is stored once. A search passage is a range of its stored message.
- Messages of 512 bytes or more are compressed with zlib when that saves at least a tenth.
- The full-text tables are contentless. The trigram table keeps no positions, and candidates are
  confirmed on the passage itself.
- The WAL is limited to 64 MiB after a checkpoint.
- Common words are scored in a bounded window of the newest matches.
- Transcripts are decoded, prepared and indexed as streams through a spool on disk.
- A large index is replaced in short transactions.
- FTS5 no longer rewrites segments on deletes (`deletemerge` 0).
- Every job has its own Stop.

## Known limits

- Storing one very large transcript is one transaction, so a copy is never half-written. While a
  350 MiB transcript is written, an owner's change waits up to about 10 s. Reading is not affected.
- Words found in most of the library are ranked among their 20,000 newest matches. The result says so
  and suggests a narrower query.
- Only Windows was measured here. CI runs the test suite on macOS and Linux, but not this benchmark.

## Running it

```
python tools/bench_library.py C:\path\to\an\empty\folder
python tools/bench_library.py <folder> --conversations 1000 --messages 100000 --transcript-mib 20 --runs 10
```

The full run needs about 6 GB of free disk space and about an hour on the reference machine.
