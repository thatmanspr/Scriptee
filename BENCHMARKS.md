# History microbenchmark — dev15 vs dev18

Linux x86-64, Python 3.13.5, same container. Synthetic editor buffer of 3,000 action elements; 100 separately grouped single-line edits, pruning disabled for these edits by setting max_undo_steps=101. tracemalloc starts after editor construction; the numbers are additional traced Python allocations, not process RSS. Timing is a separate loop of 100 grouped touches without tracing. No terminal rendering, PDF, disk or startup included. Single run per revision, not a statistical performance guarantee.

| Metric | dev15 | dev18 |
|---|---:|---:|
| Retained bytes | 57,848,210 | 791,370 |
| Peak traced bytes | 57,848,250 | 1,378,166 |
| Median grouped touch | 1.310 ms | 1.450 ms |
| p95 grouped touch | 2.001 ms | 1.708 ms |

Reproduce from either source checkout with `PYTHONPATH=<checkout> python <dev18-checkout>/benchmarks/history_benchmark.py`, using a temporary SCRIPTEE_CONFIG_HOME. The test helper is used to isolate editor history from curses. The benchmark remains a narrow workload; large multi-region edits and long branch reconstruction require further measurement. Full process memory and PDF baselines are not established.

## Dev20 follow-up

Same workload, single run: retained 791,370 bytes; peak 1,931,966 bytes; median grouped touch 1.398 ms; p95 1.625 ms. Defensive copy at materialization increases transient allocations but protects checkpoints from aliasing. This is not process RSS.

## Dev21 import and dev22 measurements

Arch Linux x86-64, kernel 7.3.7-arch1-1, Intel Core i7-12650H, 16 GB installed RAM, Python 3.14.10, ReportLab 4.5.1 and Poppler 26.11.0. Measurements were taken on the development laptop with its usual desktop workload.

### History microbenchmark

Three runs per checkpoint, alternating cold process launches. Both revisions retained 697,758 traced bytes and reached a peak of 1,838,206 traced bytes in every run. Per-run median grouped-touch latency ranged from 1.373–1.644 ms for dev21 and 1.418–1.746 ms for dev22. Per-run p95 ranged from 1.433–1.755 ms and 1.577–1.800 ms respectively. The timing ranges overlap. This measures allocations after editor construction and grouped touches rather than startup, live-buffer construction or total process memory.

### Linux pseudoterminal

The launcher opened a synthetic 90-scene, 811-element, 31,373-byte screenplay in a 34×110 `xterm-256color` PTY. The harness checked read-only save refusal, unlock, 30 character inputs, undo, redo, save and reopen with exact expected bytes. It measures process start to the read-only status and input injection to PTY output containing the character. These times include local PTY I/O and exclude GUI terminal paint. RSS and its high-water mark come from Linux `/proc/<pid>/status`.

| Run | Startup | Median edit | p95 edit | Open RSS | Editing RSS | Peak RSS |
|---|---:|---:|---:|---:|---:|---:|
| dev21 source launcher | 218.390 ms | 0.922 ms | 1.989 ms | 39,200 KiB | 39,916 KiB | 39,916 KiB |
| dev22 installed console entry | 146.179 ms | 1.032 ms | 2.066 ms | 36,484 KiB | 37,416 KiB | 37,416 KiB |
| dev22 offline launcher | 135.410 ms | 0.913 ms | 2.227 ms | 36,420 KiB | 37,328 KiB | 37,328 KiB |

Another dev22 installed-console run measured 90.909 ms startup, 0.844 ms median, 1.776 ms p95 and 37,380 KiB peak RSS. The sample uses different launch paths and does not establish a speedup or a general RSS budget across long histories and workloads.

```sh
.venv/bin/python benchmarks/terminal_benchmark.py "$PWD/.venv/bin/scriptee"
```

### PDF comparison

The same fixture exported 31 US Letter pages (612×792 pt), including the title page. The estimate also returned 31 pages. One dev22 export took 151.2 ms and wrote 81,067 bytes. All 31 pages produced byte-identical 72 dpi Poppler PNGs compared with dev21 from the archived baseline. The title page and first body page were inspected at 100 dpi. They showed the title and byline, the left-margin scene numbers, action wraps, separate cue, parenthetical and dialogue indents, and the accented cue and curly apostrophe. Poppler text extraction recovered those passages. The initial pypdf substring check did not recover the heading as one contiguous substring. This is a comparison to dev21 on one fixture. Professional reference approval, boundary and continuation cases, dual dialogue, and a visual regression suite remain open. See [verification](docs/development/VERIFICATION.md) for reproduction steps.

## Dev23 history and PTY follow-up

Same environment and workloads. In one history run, 723,134 bytes remained traced and 2,978,582 bytes was the peak. Grouped touch was 0.793 ms median and 0.844 ms p95. Snapshots now carry identity through history and transient allocation increased compared with dev22. A source-launcher PTY run measured 95.331 ms startup, 1.120 ms median edit, 2.725 ms p95 edit and 37,732 KiB peak RSS. These are individual runs.

## Dev24 installed PTY follow-up

Same environment and fixture. One installed-wheel run measured 86.906 ms from launch to read-only status. Edit latency was 0.935 ms median and 2.173 ms p95. Peak RSS was 37,492 KiB. The read-only, save and reopen assertions passed.

The final wheel rerun measured 101.359 ms startup, 1.189 ms median edit, 2.529 ms p95 edit and 37,524 KiB peak RSS.

## Dev25 Linux PTY smoke

Same fixture, environment and PTY measurement method. The source-launcher
workflow passed at 133.517 ms startup, 1.341 ms median edit, 4.623 ms p95 edit
and 40,400 KiB peak RSS in one run.

## Dev26 Linux PTY smoke

Same fixture, environment and PTY method. The source launch passed with
103.727 ms startup, 1.166 ms median edit, 2.614 ms p95 edit and 37,872 KiB
peak RSS. Timings cover the existing terminal workload.

## Dev28 Linux PTY and history smoke

Same environment and fixtures. One source-launch run measured 87.630 ms
startup, 1.003 ms median edit, 2.437 ms p95 edit and 37,804 KiB peak RSS.
The history run measured 723,310 retained and 2,978,646 peak traced bytes,
with 0.615 ms median and 0.644 ms p95 grouped touch.

## Dev30 feature-length baseline

Arch Linux x86-64, kernel 7.3.7-arch1-1, i7-12650H, 16 GB installed RAM,
Python 3.14.10, ReportLab 4.5.1 and Poppler 26.11.0. CPU governor reported
`powersave` during the run. No desktop workload was excluded.

The feature workload had 270 scenes, 2,431 elements and 94,184 source bytes.
The benchmark starts three Linux PTY sessions and exercises unlock, read-only
save refusal, typing, undo and redo, save and reopen. The independent
history workload applies 150 grouped edits, one three-region edit and a
branching cover-field edit, then restores both branch tips. Peak RSS uses
Linux `/proc/<pid>/status` VmHWM. The 100 MB ordinary editing budget is
checked for both workloads. Latencies are measured observations.

| Measurement | Final run |
|---|---:|
| PTY startup | 126.316–126.624 ms |
| PTY median edit | 2.239–2.368 ms |
| PTY p95 edit | 6.460–6.893 ms |
| Highest PTY editing peak | 44,572 KiB |
| 153-node history process peak | 59,084 KiB |
| History grouped edit median / p95 | 5.865 ms / 6.592 ms |
| Three-region edit | 19.340 ms |
| Two branch switches | 25.144 ms |
| 89-page feature CLI export | 465.116 ms, 238,698 bytes |
| Four-page formatting CLI export | 114.202 ms, 7,228 bytes |

```sh
scriptee_baseline_output=$(mktemp -d)
.venv/bin/python -m benchmarks.workloads --pdf-dir "$scriptee_baseline_output" "$PWD/.venv/bin/python" "$PWD/scriptee.py"
```

The benchmark needs Poppler's `pdftotext` and the Python development
dependencies. It checks both page counts against the estimator and checks
the bounding boxes of 16,565 and 440 visible words respectively against
the media boxes. See the [PDF baseline](docs/development/PDF_BASELINE.md).
Native macOS and Windows performance remain unmeasured.

## Dev31 document transaction follow-up

The feature-length workload passed with one history process peak of
58,940 KiB and maximum PTY peak of 44,500 KiB. History median/p95
grouped edits were 6.524/10.378 ms. The three-region edit was 24.193 ms
and the two branch restores took 37.329 ms. The 89-page export was
515.056 ms and the four-page formatting export was 114.523 ms.

## Dev37 Linux checkpoint

Arch Linux x86-64, Linux 7.3.7-arch1-1, Python 3.14.10 and ext4 on an Intel Core i7-12650H. Run `env TMPDIR="$scriptee_release" PYTHONPATH="$PWD" .venv/bin/python benchmarks/workloads.py --pdf-dir "$scriptee_release/pdf" "$PWD/.venv/bin/scriptee"` with an ext4 release directory and installed dev37.

- Three feature PTY runs measured 44,564–44,660 KiB peak editor RSS, 2.122–2.558 ms median edit latency and 6.709–7.788 ms p95.
- The 153-node history workload peaked at 64,608 KiB RSS. Median grouped edit was 5.771 ms, with 6.601 ms p95.
- The 89-page feature export took 515.552 ms and the four-page formatting export 114.063 ms. Poppler found all extracted words inside their media boxes.

## Dev38 Linux checkpoint

Same workload, Arch Linux ext4 host and installed launch method as dev37. Three PTY runs reached 44,152–44,408 KiB peak editor RSS. Median latency was 1.915–2.149 ms and p95 was 6.495–6.880 ms. The history process peaked at 59,412 KiB. Its grouped edit median was 5.369 ms and p95 was 6.428 ms. The 89-page and four-page CLI PDFs took 515.192 ms and 114.278 ms. Every extracted word remained in its media box, and all 93 Poppler rasters matched dev37.

## Dev41 Linux checkpoint

The installed wheel used the same Arch Linux, ext4 and Intel Core i7-12650H setup as dev37. Three feature PTY runs peaked at 44,824–45,132 KiB editor RSS, with 1.981–2.215 ms median edit latency and 6.318–6.903 ms p95. The 153-node history workload peaked at 59,936 KiB. Median grouped edit latency was 6.187 ms and p95 was 7.328 ms.

The installed CLI exported the 91-page feature in 515.056 ms, the four-page formatting fixture in 114.272 ms and the six-page production fixture in 113.903 ms. Poppler found every extracted word inside its media box. The visual regression command matched all 101 page rasters.

## 3.0.0 Linux-first release

Arch Linux x86-64, Linux 7.3.7-arch1-1, ext4, CPython 3.14.10 and Intel Core i7-12650H. Used the same installed-wheel workload and commands as dev41.

- Three feature PTY runs measured 45,060–45,408 KiB peak editor RSS, 1.953–2.172 ms median edit latency and 6.071–6.487 ms p95.
- The 153-node history workload peaked at 59,552 KiB. Grouped edits took 5.405 ms median and 6.372 ms p95.
- The 91-page feature export took 465.782 ms. The four-page formatting export took 114.382 ms. The six-page production export took 113.942 ms. All visible word bounds stayed inside the media boxes, and all 101 rasters matched the dev41 baseline.

## 3.0.0 RC1 on Linux

Ran `benchmarks/workloads.py` with the installed candidate on the same Arch Linux, Intel Core i7-12650H, ext4 and CPython 3.14.10 host. Three feature PTY runs under the professional defaults measured 46,236–46,348 KiB peak RSS and 1.909–2.263 ms median edit latency. The corresponding p95 was 6.817–7.907 ms. Startup took 186.682–230.518 ms with the embedded fonts loaded. The history process peaked at 59,632 KiB, with a 5.470 ms median and 6.420 ms p95 grouped edit.

The separately pinned legacy-profile feature, formatting and production PDFs took 565.557, 114.165 and 114.128 ms respectively. All 101 legacy rasters matched. The installed candidate also matched all ten rendered spec screenplay pages in the new approval package.

## Linux RC2

Arch Linux x86-64, ext4, Intel Core i7-12650H, Python 3.14.10, installed RC2 wheel. Three PTY feature runs started in 221.881–227.324 ms. Edit response medians were 2.011–2.396 ms and p95s were 8.283–8.537 ms. The highest editor RSS was 46,180 KiB. The separate history process peaked at 59,712 KiB. Legacy-profile 91-page, four-page and six-page exports took 615.641 ms, 114.212 ms and 114.325 ms respectively. All 101 legacy rasters matched.

## Linux RC3

Arch Linux x86-64, ext4, Intel Core i7-12650H, Python 3.14.10, installed RC3 wheel. Three feature PTY runs started in 223.578–232.719 ms. Median edit response was 2.217–2.271 ms and p95 was 8.158–8.781 ms. Peak editor RSS was 46,484 KiB. The separate history process peaked at 59,684 KiB. The 91-page, four-page and six-page legacy PDFs exported in 615.340 ms, 114.487 ms and 114.199 ms. All 101 rasters matched.

## Linux RC4

Arch Linux x86-64, ext4, Intel Core i7-12650H, Python 3.14.10, installed RC4 wheel. Three feature PTY runs started in 196.321–235.867 ms. Edit medians were 2.135–2.614 ms and p95s were 6.709–10.032 ms. Peak editor RSS was 46,420 KiB. The separate history process peaked at 59,728 KiB.

## Scriptee v3 Stable

Arch Linux x86-64, ext4, Intel Core i7-12650H, Python 3.14.10, installed 3.0.0 wheel. Three feature PTY runs started in 197.168–211.756 ms. Edit medians were 2.102–2.509 ms and p95s were 6.811–6.957 ms. Highest editor RSS was 46,284 KiB. The separate history process peaked at 59,760 KiB. All 101 legacy PDF rasters matched.
