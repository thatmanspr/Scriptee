# Scriptee v3 — milestone acceptance tracker

This tracker measures completed acceptance gates, not estimated effort or schedule. Gates are intentionally binary. A partially implemented gate counts as incomplete. The scope may evolve, but changes to the denominator should be documented.

| Milestone | Completed | Total | Gates |
|---|---:|---:|---|
| 0 Baseline | 5 | 5 | [x] Original identity/licence and packaging; [x] Regression baseline; [x] CI configuration; [x] Command inventory (registered colon commands and editing bindings); [x] Performance/PDF baseline |
| 1 Reliability | 8 | 8 | [x] Pre-save backup creation/retention; [x] Continuous autosave regression; [x] External-edit checks including backup race detection (best effort); [x] Multi-file recoverable transaction; [x] State schema validation; [x] Recovery migration (non-destructive known-directory discovery); [x] Lossless Fountain fixtures (defined supported corpus); [x] Fault/read-only audit (Linux and injected faults) |
| 2 Core architecture | 5 | 5 | [x] Typed document model; [x] Stable identities; [x] Reversible transactions; [x] Persistent incremental history (optional saved buffer history); [x] Command registry and configuration migration |
| 3 Professional PDF | 5 | 5 | [x] Approved reference exports; [x] Typography and profiles; [x] Unified layout; [x] Pagination/continuation correctness; [x] Visual regression suite |
| 4 Editing | 5 | 5 | [x] Visual selection; [x] Motions/text objects; [x] Registers/macros/clipboard (configured provider); [x] Regex/fuzzy navigation/spellcheck; [x] Custom keymaps and real terminal tests |
| 5 Revisions and exchange | 5 | 5 | [x] Draft comparison; [x] Selective restoration; [x] Branches/revision sets; [x] Scene locking; [x] FDX interchange tests |
| 6 Production | 5 | 5 | [x] Page locking; [x] A/B and omitted scenes; [x] Changed-pages exports; [x] Breakdown reports; [x] Shooting script acceptance fixtures |
| 7 Stabilization | 4 | 4 | [x] Analytics/headless CLI; [x] Measured performance budgets; [x] Native Linux release validation; [x] Final Linux documentation/release audit |

**3.0.0 stable Linux acceptance is 42/42.** The owner approved the professional PDF formatting on 2026-12-10. All Linux milestones are complete. Native macOS and Windows remain in the deferred cross-platform validation register.

## Deferred cross-platform validation register

| Validation | Status |
|---|---|
| Native macOS installation, filesystem and terminal lifecycle | Deferred, unverified |
| Native Windows installation, filesystem and terminal lifecycle | Deferred, unverified |

The platform-neutral code, package metadata and CI matrix remain in scope. The two deferred gates were removed from the active denominator on 2026-12-10 and remain part of the historical 44-gate program.

## Earlier Linux delivery checkpoint

**5/5 Linux release checks passed.** This is a Linux delivery checklist. This earlier delivery checklist predates the current 42-gate Linux acceptance target.

- [x] Build the GPLv3 wheel, verify its checksum and upgrade a disposable dev41 install to 3.0.0.
- [x] Pass the Linux test suite on Python 3.11–3.14 and the actual Kitty lifecycle through pip and both shell installers.
- [x] Review a normal-flow screenplay export and verify the existing PDF raster baseline.
- [x] Rerun feature editing, history and PDF measurements within the ordinary editing RSS target.
- [x] Finish Linux documentation and record the verified environment, installation and remaining project gates.

Native macOS and Windows verification was deferred.

## Previous checkpoint — dev41

**40/44 gates complete.** Verified independent revision sets, draft branches, locked and omitted pages, changed-page exports, keep-with-next and continuation layout, the Linux fault/read-only audit, and a 101-page render comparison across feature, formatting and production fixtures. Open gates are professional reference approval, native macOS and Windows installation and terminal validation, and the final release audit.

## Previous checkpoint — dev40

**33/44 gates complete.** Scene labels, A/B inserts, omitted scenes and FDX interchange fixtures passed. An independent FDX sample converted with its unsupported scene-properties data reported. 749 tests and the native Kitty lifecycle passed on Linux.

## Previous checkpoint — dev39

**30/44 gates complete.** The five editing gates passed with whole-element selection, screenplay text objects, named registers, in-session macros, a configured clipboard provider, regular expressions, fuzzy scenes, offline dictionary checking and an installed Kitty lifecycle with remapped actions. Native platform acceptance remains separate.

## Previous checkpoint — dev38

**25/44 gates complete.** One physical-row layout drives PDF export and editor pagination. Tested letter and A4, split dialogue and physical cursor/revision placement. Submission and production profiles were tested with actual rendered output. All 93 default fixture rasters matched dev37. Stable production numbering, professional reference approval and native macOS and Windows remain open.

## Previous checkpoint — dev37

**23/44 gates complete.** Accepted the independent Fountain fixture corpus across exact unchanged bytes, mixed newlines, BOM, Unicode, combined title/body changes, inline and standalone annotations, duplicate and moved elements, reopen and undo/redo. Staged saves now detect later external changes and preserve dangling destination symlinks. The full fault/read-only audit and native macOS and Windows gates remain open.

## Previous checkpoint — dev36

**22/44 gates complete.** Native Linux installation and terminal workflows passed on Arch Linux x86-64 with Kitty and ext4. The upgraded pip entry point and both shell-installed entry points passed the real-terminal lifecycle, including a permission failure, PDF export, process termination and recovery to a separate path. 698 tests passed using an ext4 temporary directory. Native macOS and Windows remain open. See [portability](PORTABILITY.md) and [verification](docs/development/VERIFICATION.md).

## Previous checkpoint — dev35

**21/44 gates complete.** Verified per-scene production reports for tagged items, cast, location and time of day. Editor reports work in read-only mode and the installed headless command emits JSON. 698 Linux tests passed.

## Previous checkpoint — dev34

**20/44 gates complete.** Selective draft restoration passed mixed title/body, stale reference and live content, read-only, atomic validation, undo/redo and exact-byte save/reopen checks. 694 Linux tests and the real terminal restore workflow passed.

## Previous checkpoint — dev33

**19/44 gates complete.** Draft comparison verified for numbered drafts, explicit paths, live edits, duplicates, title and body fields, read-only access and the installed JSON command. Both files remain intact. 688 Linux tests passed.

## Previous checkpoint — dev32

**18/44 gates complete.** Registered command handlers, aliases, configurable delete/yank chords, collision validation and generated help share one inventory. Verified old configuration compatibility, read-only aliases and an actual Linux terminal workflow. 683 tests passed. Core architecture milestone complete.

## Previous checkpoint — dev31

**17/44 gates complete.** Verified reversible document transactions across body, title, scene flags and revision state. Verified branch conflicts, saved reopen, history schema checks and private autosave recovery after undo. Filesystem publication and version creation remain explicit boundaries. 680 Linux tests and the feature-length benchmark passed.

## Previous checkpoint — dev30

**16/44 gates complete.** Accepted the initial performance/PDF baseline and measured budget using the feature-length Linux workload and the separate formatting fixture. Both exports matched estimated page counts and Poppler found their text inside the media boxes. The representative editing and history workloads stayed below 100 MB RSS. Compared rendered pages with an external format example and recorded differences. The professional reference approval, native releases and full pagination suite remain open. See [benchmarks](BENCHMARKS.md) and [PDF baseline](docs/development/PDF_BASELINE.md).

## Previous checkpoint — dev29

**14/44 gates complete.** Verified headless analytics and PDF export through redirected subprocesses and an installed wheel. Analytics uses the same reader and counts as the editor. PDF honors profile settings through the established export engine. 673 Linux tests passed.

## Previous checkpoint — dev28

**13/44 gates complete.** The typed document model has one live `ScreenplayDocument` with enum-backed owned elements and shared editor/history/recovery field checks. Validated malformed inputs, atomic collection replacements, mapping/JSON compatibility and normal command/undo paths. 668 Linux tests and the PTY workflow passed. Broader transactions and complete registry migration remain open.

## Previous checkpoint — dev27

**12/44 gates complete.** Verified the stable-identity gate through live edits, undo/redo branches, saved history, normal and raw recovery, exact-byte duplicate source correspondence, and flags attached and restored by identity. Fingerprint-mismatched flag targets are preserved as unverified. 661 Linux tests and a real PTY duplicate scene flag workflow passed. Title changes are reversible. Broader transactions and the full Fountain fixture gate remain open.

## Previous checkpoint — dev26

651 Linux tests passed. Live line identities now survive normal and raw session recovery, including eligible Fountain source associations. Scene flag binding to live identity and remaining document transactions are still open. **11/44 gates complete.**

## Previous checkpoint — dev25

646 Linux tests passed. Cover edits now use reversible title-field deltas in the existing undo tree, including optional saved history. Scene flags, production state and broader recovery verification are open. **11/44 gates complete.**

## Previous checkpoint — dev24

638 tests passed on Arch Linux. Imported source can follow stable live IDs through verified duplicate deletions, reorders, text changes and matching saved history. The full identity gate still needs document transactions and broader recovery verification. The full Fountain corpus and platform gates remain open. **11/44 gates complete.**

## Previous checkpoint — dev23

630 Linux tests passed. Live identities survive duplicate reorders, rename and branching undo. Matching optional saved history preserves them across reopen and the reader migrates schema-1 histories without guessing identities for edited legacy elements. Source correspondence, recovery identity and transactions were pending at that checkpoint. **11/44 gates complete.**

## Previous checkpoint — dev22

Reproduced the 621-test dev21 baseline, then verified 624 tests on Arch Linux. Dev22 establishes an owned, typed live-element boundary with legacy mapping compatibility. Stable identity, document transactions and the full typed model remain open. The Linux PTY smoke test and single rendered PDF comparison provide initial evidence for a broader performance and PDF baseline. Native macOS and Windows still require verification. **11/44 gates complete.** See [verification](docs/development/VERIFICATION.md).

## Previous checkpoint — dev21

621 tests passed on Linux. Independent review reproduced the 608-test dev20 baseline. Fixed first-autosave and initial page-estimate dependence on system uptime; deterministic clock tests added. Extracted curses rendering and in-memory history orchestration from Editor, and introduced a typed immutable source-span index used by both preservation paths. The live document buffer, stable IDs, metadata-aware transactions and configuration migration remain incomplete. Native macOS/Windows CI has not run in this environment. No acceptance gate advanced: **11/44 (25%)**. Historical checkpoint details are in CHANGELOG.md; scope remains unchanged.

## 3.0.1 maintenance snapshot

The original 3.0.0 Linux release acceptance record (42/42) is retained as historical evidence. The maintenance changes repair annotation and identity invariants and improve packaging and diagnostics. See [FINAL_VERIFICATION](FINAL_VERIFICATION.md) for independent results and the remaining validation limits. No v4 gates have been added or opened.
