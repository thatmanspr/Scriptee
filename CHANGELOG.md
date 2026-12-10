# Scriptee 3.0.1 — Maintenance and distribution

- Own and validate mutable annotation lists, including in-place updates; reject invalid or duplicate identities at restoration boundaries without changing valid identities.
- Stage only declared runtime modules and resources during installation; add prerequisite and missing-dependency diagnostics without modifying system Python.
- Refresh user documentation, command cheat sheet, contribution guidance and curated release packaging.
- Preserve approved 3.0.0 PDF layout and Linux-first scope. Native macOS and Windows validation remains deferred.

# Scriptee 3.0.0 — Stable

- Promote RC4 after the release owner approved the professional PDF formatting. All 42 Linux acceptance gates are complete.
- Preserve native macOS and Windows validation in the deferred register.

# Scriptee 3.0.0 RC4

- Release one scene label with `:sceneunlock` or `:sceneid N off`. Continue numbering the released scene provisionally in the editor and exports, including scoped sides. Preserve the rest of the issue record.

# Scriptee 3.0.0 RC3

- Issue page and scene labels together with an optional revision baseline and one undo step.
- Capture locked starts inside long paragraphs, continuing speeches and dual dialogue. Freeze overflow pages and browse printed labels from the editor.
- Assign provisional lettered-scene labels during editing, support omission by issued label, and protect issued numbers at save and export.
- Compare printed rows by issued page label when exporting a revision. Preserve issued omissions and ignore previously empty pages whose contents have not changed.

# Scriptee 3.0.0 RC2

- Default fresh PDF configurations to the numbered production profile. Bold Courier Prime scene headings, numbers and transitions have separate settings.
- Add `:sceneinsert [#LABEL] HEADING` for undoable lettered inserts in locked scene sequences, including the last scene in a draft. Keep issued Fountain tags and the next scene's page anchor.
- Add three transitions to The Second Signal and regenerate both professional profiles and the independent comparisons.

# Scriptee 3.0.0 RC1

- Bundle all four Courier Prime TrueType faces and the SIL Open Font License. Use 12 pt embedded typography in clean submission and production configurations, with independent heading bold and underline options.
- Improve the professional cover, dialogue and parenthetical flow, brief action paragraphs, opening fades and continuation placement while retaining the legacy custom export baseline.
- Create an original nine-body-page approval screenplay and render it alongside native outputs from Afterwriting, Trelby and Screenplain. Preserve the synthetic regression fixtures.
- Defer native macOS and Windows validation. Complete the Linux documentation and release audit for the candidate. Active Linux acceptance is 41/42 pending professional PDF sign-off.

# 3.0.0 Linux delivery checkpoint

- Set the packaged version and terminal version to 3.0.0 for the Linux-first release. Build a local GPLv3 wheel with a SHA-256 checksum.
- Add an original screenplay reading sample that flows across pages without manual breaks or production locks. Verify its body text and glyph bounds and review the rendered pages.
- Verify all 765 tests on Arch Linux with Python 3.11–3.14. Verify the upgrade from dev41 and the online and offline shell installations in Kitty.
- Finish the Linux release audit. The project-wide tracker remains at 40/44 while native macOS and Windows verification, professional PDF reference sign-off and the cross-platform release audit remain open.

# Scriptee 2.3.0.dev41

- Add persistent independent revision sets and numbered branches with lineage recorded in Fountain title metadata. Extend validated private revision state, journaling, recovery and optional history to preserve named sets.
- Add persisted Fountain page anchors, A/B overflow pages and omitted-page placeholders. Export changed pages at their original labels. Keep headings and the start of dialogue together when they fit on one page.
- Keep late journal cleanup failure from misreporting a committed save. Reject duplicate or aliasing private JSON keys, bound numeric editor commands and keep oversized scene ranges lazy. Attribute deletions immediately before a locked boundary to the preceding page.
- Verify the Linux fault/read-only audit, branch and set workflows, locked and changed pages, the shooting fixture, continuation boundaries and the Poppler visual regression suite. 40/44 gates.

# Scriptee 2.3.0.dev40

- Preserve imported Fountain scene labels. Assign A/B labels without renumbering scenes and mark omitted scenes without deleting their writing. Full and scoped PDFs print stable labels and omitted placeholders.
- Add offline FDX import and export with supported title fields, numbered scenes, paired dialogue, emphasis and page breaks. Conversions report unsupported content and require explicit permission to proceed with a loss.
- 749 Linux tests, installed Kitty and an independent FDX fixture passed. Scene locking, A/B and omitted scenes, and FDX interchange tests accepted. 33/44 gates.

# Scriptee 2.3.0.dev39

- Add visual element-range selection with configured movement, yank and delete bindings, undo and fresh IDs on paste. Add word motions and scene, speech and action text objects.
- Add regular-expression navigation, fuzzy scene lookup and reports from a local UTF-8 dictionary.
- Add named registers, in-session key macros and configurable clipboard providers. Clipboard paste and edit keys honor read-only mode.
- The isolated Linux suite passed 739 tests. The installed Kitty lifecycle passed with a remapped selection command and yank binding, visual read-only protection, regex search and macro recording. Five editing gates accepted. 30/44 gates.

# Scriptee 2.3.0.dev38

- Replace parallel PDF page-break engines with a shared physical-row layout. Assign dual-dialogue entries and revision marks to their first actual page. Avoid numbered blank pages after a full final row.
- Measure PDF text against printable columns and wrap overwide rows, including cues and transitions. Add submission and production export profiles.
- Preserve repeated imported BOM characters through localized edits. Keep the original malformed fixture while extending source span indexing to the parser's full BOM run.
- The complete Linux suite passed 724 tests. The dev37 and dev38 renders matched for all 93 pages of two fixtures. Typography/profiles and unified layout accepted. 25/44 gates.

# Scriptee 2.3.0.dev37

- Record raw title spans from parser boundaries. Update the active duplicate title value while retaining earlier occurrences. Keep the imported title block when the body needs canonical serialization.
- Patch localized visible-text changes beside inline notes without rewriting their original placement, indentation or line endings. Check all candidates by reparsing.
- Validate staged save destinations immediately before publication, preserve external metadata changes, and use bounded sibling temp filenames. Exclusive publication treats a dangling destination symlink as an existing entry.
- Accept the independent Fountain fixture gate. The full Linux fault and read-only audit remains open. 23/44 gates.

# Scriptee 2.3.0.dev36

- Verify native Linux on Arch Linux x86-64 with Python 3.14.10, Kitty 0.51.1 and ext4. Test wheel installation and upgrades plus online and offline shell installation.
- Run an installed Kitty lifecycle covering read-only open, Unicode input, resize, undo/redo, flags, revision locks, permission failures, PDF export and killed-process recovery to a new file. The full suite passed 698 tests on ext4.
- Native Linux release validation accepted for the tested environment. 22/44 gates. This is a local development checkpoint.

# Scriptee 2.3.0.dev35

- Add per-scene production breakdown reports in the editor and headless JSON. Report scene settings, locations, times, cast cues and explicit Fountain production tags. Keep opening tags at script level and omit unrelated notes and boneyards.
- 698 tests and installed breakdown command passed. Breakdown reports accepted. 21/44 gates.

# Scriptee 2.3.0.dev34

- Restore one or more numbered comparison groups as a single reversible edit. Keeps unaffected lines and their IDs. Checks freshness of both the comparison and reference, validates the staged Fountain result, and leaves the comparison file alone.
- 694 tests and a Linux PTY comparison/restore/undo/redo/save workflow passed. Selective restoration accepted. 20/44 gates.

# Scriptee 2.3.0.dev33

- Compare the live screenplay with a file or numbered draft. Report title and body changes in the terminal, and offer the same comparison as JSON for saved files.
- Compare semantic Fountain values so differences in forcing and spacing alone do not create content changes. Retain meaningful annotations and element attributes in reports.
- 688 tests, installed CLI and read-only PTY comparison passed. Draft comparison accepted. 19/44 gates.

# Scriptee 2.3.0.dev32

- Route colon commands through their registered handlers. Startup validation, in-editor help and the CLI inventory share the action names and binding definitions.
- Add validated `[command_aliases]` and two-key delete/yank sequences, retaining single-letter settings as repeat chords. Reject reserved prefixes, control conflicts and bindings that hide another action. Keep unrelated overrides.
- 683 tests and an actual Linux PTY workflow using a configured alias and chord passed. Command registry and configuration migration accepted. 18/44 gates.

# Scriptee 2.3.0.dev31

- Add reversible scene flag and revision-state changes to the document undo tree. Branch switches stage body, title and production changes before updating the editor.
- Validate schema-4 saved history with the active document's metadata and stable IDs. Existing schema-1, schema-2 and schema-3 histories remain readable. Undoing previously published flag state keeps the edit private until explicit save.
- 680 tests, including stale and corrupt branch checks and private metadata recovery. Feature-length workload passed. Reversible transactions accepted. 17/44 gates.

# Scriptee 2.3.0.dev30

- Fix missing PDF continuation markers when an uninterrupted speech crosses a page break between physical Fountain dialogue lines. Keep estimate positions and rendered pages in agreement for the regression fixture.
- Record a feature-length Linux terminal and history baseline, rendered 89-page and four-page exports, a visual reference comparison and the measured 100 MB budget. 674 tests passed. Performance/PDF baseline and measured performance budgets accepted. 16/44 gates.

# Scriptee 2.3.0.dev29

- Add noninteractive JSON statistics and whole-screenplay PDF export through the existing parser, analytics and layout engines. Headless commands accept redirected streams and use the loaded export configuration.
- Verify malformed input, existing PDF preservation on failure, source/destination conflicts, Unicode and config overrides. 673 tests and wheel entry-point checks passed. Analytics/headless CLI accepted. 14/44 gates.

# Scriptee 2.3.0.dev28

- Introduce a curses-independent live screenplay model with one element kind enum and owned buffer. The editor, undo and recovery share field validation, while existing mapping consumers and stored kind strings remain compatible.
- Reject missing required fields and malformed element writes before changing the live buffer. Keep unknown text-keyed fields available to existing format adapters.
- 668 tests passed, including invalid mapping and rollback checks, JSON serialization and real editor retyping with undo. Typed document model accepted. 13/44 gates.

# Scriptee 2.3.0.dev27

- Bind scene flags to the UUID of the live heading. Reorder, insert, delete and rename no longer send a flag to a different heading. Missing targets retain their comments and are reachable again through matching undo.
- Publish new flag anchors with the screenplay fingerprint and verified position in schema-2 private metadata. Read legacy schema 1 conservatively, including ambiguity checks for duplicate headings. Defer new shared flag publication when the named screenplay has unsaved changes.
- 661 tests passed, including duplicate recovery, stale external edits, journal replay and invalid anchor inputs. A Linux PTY flag workflow confirmed a surviving duplicate receives the right flag. Stable identities accepted. 12/44 gates.

# Scriptee 2.3.0.dev26

- Preserve UUIDs in atomic session recovery. Exact Fountain snapshots carry a positional ID list. Raw snapshots also retain source IDs when available and preserve live details that a normalized Fountain snapshot would lose.
- Retain compatibility with older schema-1 and schema-2 recovery bundles. Corrupt or inconsistent identity data is refused while older usable snapshots remain discoverable.
- Added recovery/reopen tests for duplicate reorders, emergency and normalized models, malformed IDs and process termination during publication. 651 tests and the Linux PTY workflow passed. No gate advanced.

# Scriptee 2.3.0.dev25

- Record title-field edits from `:cover` and the full PDF export prompt as reversible history steps. Undo branch switching stages title and buffer changes and refuses a conflict before updating the live document.
- Write schema-3 optional undo history when retained nodes include title edits. Continue reading schema-1 and schema-2 history and writing schema 2 for buffer-only trees.
- Verify combined exact-source title/body saves, branch switching, pruning, read-only and no-op cases, saved reopen and corrupt inactive branches. 646 Linux tests and the PTY workflow passed. No gate advanced.

# Scriptee 2.3.0.dev24

- Bound imported Fountain spans to live element IDs on editor open and after matching saved-history restoration. Deleting, reordering or editing equal headings now uses the surviving element's raw source rather than whichever equal heading a text match selects.
- Reused safe localized text patches for moved elements and carried ID correspondence through supported title edits. Retained reparsing before publication and the existing fallback for mapping-only callers.
- Added exact-byte save, undo, reopen and failure/retry fixtures, plus 60 deterministic duplicate permutations across LF, CRLF and CR with a BOM. Passed 638 tests, wheel installation and the Linux PTY workflow. No acceptance gate advanced.

# Scriptee 2.3.0.dev23

- Live elements now retain UUIDs through rename, reorder, and branching undo and redo. Splits retain the left element, merges retain the earlier element, and pasted copies get a fresh UUID.
- Optional undo sidecars write schema 2 and load schema 1 with fresh IDs for historical splice insertions. Validation rejects duplicate IDs in any materialized branch and refuses to publish inconsistent live identities.
- Added identity and history tests covering exact duplicate reorders, split and merge, paste, reopen, legacy migration and malformed inactive branches. Passed 630 tests and the Linux PTY workflow. No acceptance gate advanced.

# Scriptee 2.3.0.dev22

- Fresh local continuation of the supplied dev21 archive. Preserved all archive files and recorded the imported snapshot as a local Git baseline.
- Introduced owned, mapping-compatible live buffer elements with typed text and kind properties. Assigning, inserting and pasting elements copies their nested fields. Open, recovery, rename and history replay adopt the same buffer boundary.
- Reproduced the duplicate-element aliasing defect before fixing it. Updated two pagination regression fixtures to mutate the editor-owned buffer and strengthened the length-change case at a fixed cursor index. Added ownership, failure-atomic batch mutation and save/reopen checks.
- Passed 624 tests on Arch Linux and verified the installed and offline launcher workflows in a Linux PTY. Recorded initial process RSS, editing latency and rendered PDF comparison evidence. No acceptance gate advanced. See [VALIDATION](VALIDATION.txt) and [BENCHMARKS](BENCHMARKS.md).

# Scriptee 2.3.0.dev21

- Independent dev20 review: reproduced 608 passing tests from release archive.
- Extracted terminal renderer and in-memory history controller from Editor, retaining its public methods and existing tests.
- Added immutable source-span index shared by both source-preserving serialization paths. Maps only needed endpoints instead of allocating an offset per character.
- Fixed first autosave and initial page estimate at low monotonic uptime; deterministic clock regression tests.
- Consolidated README and progress tracker; historical detail remains in changelog/reference. 621 passing Linux tests; native CI unverified. No gate advanced or runtime dependency added.

# Scriptee 2.3.0.dev20

- Dev19: optional persisted incremental branching buffer history, fingerprint-bound restore, bounded JSON storage, branch and redo validation.
- Dev20: real editor save/reopen tests, history-write failure isolation, invalid history rejection and immutable materialization boundary.
- Configuration, README and reference updated. No new runtime dependency. Metadata transactions and stable element identities remain open.

# Scriptee 2.3.0.dev2

- Standard pip package and console entry point; Windows-only curses dependency.
- Native configuration defaults, legacy path preservation, UTF-8 configuration I/O.
- Portable file-mode preservation and normalized recovery paths; optional terminal typeahead support.
- Restored remaining start-screen branding.
- Nine new regression tests; CI matrix defined for three platforms and three Python versions.
- Windows symlink security test skips only when the OS denies symlink privilege.
- Linux tested; macOS/Windows CI not run here.

# Scriptee 2.3.0.dev1

- Restored original product name and executable.
- Added validated TOML settings, duplicate-binding detection and `--check-config`.
- Preserved recovery data on failed metadata publication and prevented a clean exit until retry or explicit discard.
- Fixed flat-layout bundled font discovery and optional installation of font assets.
- Added 14 tests; prior 356 remain intact.

## Prior development snapshot (historical name)

# Scripty 2 — 0.1.0-alpha.1

Modified 2026-12-06. Source: Scriptee upstream snapshot `868f8c96122826989e926f486fb02b7612f734d2`. GPLv3 license retained. No remote repository created.

## Audit findings and fixes

| Original audit issue | Implementation |
|---|---|
| Missing scene flags | `:flag`, `:flags`, `:unflag`, comments, jump, popup, local persistence and version inheritance; warn if heading no longer matches |
| Lost Fountain notes/outline/boneyard/page breaks | Retain standalone nonprinting elements and inline annotations; forced page breaks honored in PDF and estimates |
| Shot round-trip | Reserved nonprinting Fountain marker preserves shot type within this editor |
| Reserved action/dialogue/character text | Improved forcing and contextual parser; tests cover reported examples |
| Deletion marks | Mark nearest surviving line for pure deletion |
| Dual dialogue changes | Include dual flag in revision comparisons |
| Recovery path collisions | SHA-256 of resolved path |
| Continuous typing bypassed autosave | Check elapsed time on every editor-loop input |
| Opening with unsaved changes | Refuse `:o`; explicit `:o!` discard |
| Read-only saves | Guard command and save method; prohibit cover editing |
| Version glob metacharacters | Enumerate exact stem/suffix siblings |
| Bad UTF-8 version label | Handle decode failure |
| Broken installer layout | Stage flat source layout; isolated environment or existing interpreter offline |

## Additional changes

- Unique temporary files, flush/fsync, best-effort directory sync; exclusive creation for new versions and save-as paths.
- Detect changes made outside editor before overwriting the same file; refuse to overwrite another existing screenplay. `:wq` won't exit on save failure.
- PDF generated in memory and published atomically; enforce `.pdf` destination, reject symlinks resolving to a non-PDF file. No accidental PDF export over a screenplay.
- Save/cursor/recent file operations use UTF-8; autosave errors surface in status.
- Persistent revision history and baselines in local state; preserve unrelated title metadata in cover editor.
- Preserve centered Fountain syntax and center in PDF. Correct Unicode key-code collisions with curses function keys.
- Scroll scene/version/undo pickers; compare undo nodes by identity; omit transient wrapping caches from undo snapshots.
- Local config isolated from upstream; new command-line launcher with version/help.

## Verification

- 356 passing pytest cases, including 35 added cases. Six original tests changed to assert intentional corrected behavior, rather than deleting tests.
- Real PDF generation and extracted-text checks include notes excluded and forced page breaks honored.
- Python compilation, launcher version/help, and shell syntax checks.
- Linux offline installation and interactive terminal smoke test are documented separately in VALIDATION.txt.

## Remaining risks and roadmap

- Alpha, not a formal verification. Full Fountain conformance is not guaranteed: whitespace is normalized; unusual markup, custom title layouts and external app semantics may differ; inline annotations can move to the end of their owning line when edited. Shot/dialogue markers are fork-specific. Notes are not a full outline UI. Back up original files before conversion.
- Revision deletion marks approximate a location, not a printed omitted-line placeholder. A local sidecar holds flags and baselines; moving/renaming files externally or changing machines does not automatically migrate it. Sidecar and screenplay writes are separately atomic, not one transaction. No automatic migration of original Scriptee recovery files.
- Scene flags are positional with heading drift detection, not stable scene IDs. Identical repeated headings can remain ambiguous.
- Conflict detection is best effort and not a cross-process lock; simultaneous writes can race. Recovery checks during long modal prompts remain limited. Undo history remains session-only and uses document snapshots (no full diff-based redesign). Branches can still exceed the configured cap. The large Editor class and global config remain candidates for refactoring.
- Full Unicode grapheme/display width and font coverage, complete Fountain emphasis handling, exhaustive PDF visual fidelity and locked scene/page numbering remain unresolved. No FDX support, live collaboration or plugin API.
- macOS compatibility is intended but unverified. The normal online installer dependency download has not been exercised in the offline environment. No bundled font files were present in the supplied archive; PDF uses the existing fallback or user-specified fonts.
- Further work: stronger document model, comprehensive parse/serialize property tests, real-world screenplay corpus testing, cross-platform CI, integration tests for all terminal dialogs and process-level crash/concurrent-save simulation.

## 2.3.0.dev3 — Pre-save protection

- Add configurable exact-byte pre-save snapshots, retaining 20 by default (0–1000 supported).
- Skip snapshots for first saves and byte-identical saves; do not overwrite if snapshot creation fails.
- Detect external modifications during snapshot creation; derive the saved-file signature from published content rather than a later filesystem read.
- Add 11 regression cases for backup behavior, retention, failure handling and configuration validation. All 390 tests passed on Linux.
- Remaining: recoverable multi-file transactions, backup browser, metadata snapshots, cross-process locking and native macOS/Windows testing.

## 2.3.0.dev4 — Recoverable save intents

- Add schema-1 validation for flags, revision colours, baseline types and marker types; refuse to replace corrupt or unsupported metadata.
- Add exclusive pending metadata journals for explicit saves and version creation, fingerprint-based reconciliation on open, and conflict preservation.
- Preserve previous regression suite; add 16 cases covering malformed state, publication interruptions, conflicting changes, new draft creation, journal cleanup and overwrite prevention.
- 406 tests pass on Linux. No new runtime dependencies.
- Remaining: cross-process isolation, actual process interruption testing, full recovery migration and Fountain fidelity.

## 2.3.0.dev5 — Transaction contention protection

- Added per-recovery-slot OS advisory locks (`flock` / `msvcrt`), held over explicit save, version publication, and startup reconciliation.
- Recheck destination and content fingerprint under lock; guard autosave and independent metadata updates against active transactions and stale content.
- Fingerprint exact opened bytes; reject boolean journal schema values.
- Eight additional regression cases, including two real subprocess termination scenarios. 414 tests passed on Linux.
- Full session isolation and native platform verification remain open. No new runtime dependencies.

## 2.3.0.dev6 — Independent recovery ownership

- Session-private autosave snapshots and sidecars; no shared metadata writes from named-document autosave.
- Recovery candidates include older divergent copies and legacy hashed slots; recovered source is retained.
- Shared metadata fingerprints checked for stale edits even when screenplay content is unchanged.
- Failed metadata updates mark the session dirty for private recovery.
- Eight new regression tests; 422 passing on Linux.
- Snapshot sidecars are not yet an atomic bundle; old recovery migration and native macOS/Windows validation remain pending.

## 2.3.0.dev7 — Atomic recovery bundles

- Publish private autosave text, cursor, flags, revisions and base fingerprint in one atomic JSON replacement.
- Discover legacy split and pre-hash snapshots without deleting them; iterate untitled candidates.
- Require a new destination for recovered named copies and prohibit immediate shared state publication until then.
- Validate bundle schemas and fields; retain corrupt snapshots and continue to older valid candidates.
- Test failed replacement, actual child-process termination before publication, legacy recovery, metadata isolation and untitled recovery.
- No new runtime dependencies. Native macOS/Windows, full migration across configuration directories and complete Fountain fidelity remain pending.

- 439 tests pass on Linux (17 added); two earlier session tests adapted to the new storage representation while preserving the behavioral checks.

## 2.3.0.dev8 — Source-preserving Fountain saves

- Retain original UTF-8 text and element source spans on editor open and recovery.
- Preserve exact source for unchanged documents; verified localized patches for eligible text edits.
- Preserve uniform imported newline convention and BOM on ordinary canonical fallback.
- Fix stale centered-format reuse on annotated elements.
- Add 20 independent regression cases, including actual editor save, autosave, undo, duplicate source lines, BOM and line-ending fixtures.
- 459 tests pass on Linux. Structural source fidelity, full Fountain spec compatibility and native OS verification remain open. No new runtime dependencies.

## 2.3.0.dev9 — Structural source preservation

- Verified source reuse for eligible insertions, deletions, unique element moves and single-line title changes.
- Track source spans for single-line notes and page breaks; retain ordinary dialogue syntax for eligible inserted dialogue.
- Added ten regression cases. No new runtime dependencies.

## 2.3.0.dev10 — Combined Fountain preservation

- Track physical source spans for standalone multiline annotations and extra blank elements.
- Compose eligible existing-title edits with source-aware body serialization.
- Preserve case of eligible inserted headings and character cues.
- Add 12 regression cases, including 100 seeded edit combinations in one test.
- Keep full Fountain fidelity acceptance gate open.

## 2.3.0.dev11 — Verified Fountain publication

- Added a checked serializer for save, autosave and draft publication; refuses detectable semantic mismatches before writing.
- Preserved source metadata when branching and editing cover metadata; added verified single-line title additions.
- Avoided a second serialization when fingerprinting a newly published draft.
- Added read-only guards for insert handling, flag mutations and metadata publication.
- Added 11 regression cases. All 492 Linux tests passed. No new dependencies.
- Known limitation: unrepresentable in-progress content may also prevent autosave; raw-model recovery and full source fidelity remain open.


## 2.3.0.dev15 — Combined reliability sprint

- Dev12: emergency model recovery (schema 2) and restoration; 497 passing tests.
- Dev13: non-destructive alternate recovery discovery, read-only entry-point guards and invalid revision-color rejection; 513 passing tests.
- Dev14: inline annotation source-cache validation and imported case-preserving canonical rendering; 516 passing tests.
- Dev15: reserved key validation, direct command/normal-mode mutation matrix, emergency snapshot fault/schema tests, source-preserving multiline title editing; 565 passing tests.
- Existing 492 regression cases retained; 73 new cases. No new runtime dependencies. Intermediates were tested in one working tree; only the consolidated checkpoint is packaged.
- Recovery compatibility gate accepted for known local historical directories on the tested Linux implementation. Complete Fountain fidelity and full fault/read-only audit remain open; native platforms are not certified.

## 2.3.0.dev16–18 — Architecture sprint

- dev16: Introduced independent reversible buffer splices; migrated branching undo nodes to deltas, added root checkpoint promotion and retained grouped typing. 576 tests passed.
- dev17: Central command inventory and read-only policy, conditional version permissions, `--list-commands`, dispatcher inventory consistency check and direct undo-tree read-only guard. 588 tests passed.
- dev18: Fixed no-op delete/backspace dirty state, added configured normal-mode inventory and synthetic before/after history benchmark. 590 tests passed.
- No existing tests removed; no new runtime dependency. GPLv3 retained pending copyright/licence review. Stable element identity, complete typed document model, persistent history, full transaction coverage, PDF redesign and native OS checks remain open.
