# Scriptee 3.0.1 — Verification record

## Scope

Maintenance of the owner-supplied 3.0.0 stable Linux source snapshot. The prior 42/42 Linux acceptance record and the two deferred native-platform gates are preserved. No v4 functionality is introduced. The original source archive is unchanged. The supplied archive has no Git metadata, so no commit, tag or remote publication is represented as performed by this maintenance pass.

## Verified changes

- Validated annotation-list ownership and mutation at construction, assignment, mapping update, `setdefault`, and in-place mapping/list update. Valid edits and JSON serialization remain supported.
- Validated identity syntax at construction and unique identities and recognized fields at restoration; valid restoration preserves IDs and independent ownership.
- Staged Linux installer copies the explicit package module manifest, bundled fonts and user documentation instead of every Python file. Missing Python, curses, venv/ensurepip and offline dependencies produce actionable guidance. System package installation remains a manual step.
- Direct-launch help and version do not require full runtime imports. Known missing runtime dependencies produce actionable diagnostics.
- Updated public documentation, cheat sheet, configuration guidance and changelog; separated private development metadata from the public tree.

## Test evidence

- Linux container, Python 3.13.5, ReportLab 4.4.9, pypdf 5.9.0. Full regression suite: 807 passed in 35.52 seconds on the final code and documentation tree after adding 20 tests (18 model-invariant and two packaging tests). The original 3.0.0 record reported 787 tests across Python 3.11–3.14; the other Python versions have not been rerun for this patch.
- Curated ZIP extraction and offline installation using an interpreter with preinstalled dependencies passed. Installed version, config checks, headless statistics, PDF export and supported FDX export/import passed. Reinstallation passed. A missing-interpreter preflight failure left the prior launcher unchanged. The installed application did not contain test modules.
- Real Linux pseudo-terminal workload passed on the installed application: existing-file read-only protection, unlock, typing, undo, redo, explicit save, quit, reopen and byte comparison. Kitty GUI verification was not available here.
- PDF raster parity: 333 rendered pages exactly matched the unmodified supplied 3.0.0 source when both were rendered using the same Poppler 25.06.0 environment at 72 dpi. Compared feature-length, formatting, production and original approval fixtures in custom, production and submission profiles (111 pages/profile). This is a same-environment comparison, not a rerun against the historical Poppler 26.11.0 hash baseline. The approved PDF rendering implementation was not changed.
- Comparative Linux PTY benchmark, 90-scene fixture: original 3.0.0 startup 804.034 ms, median edit 1.034 ms, p95 4.523 ms, peak RSS 104956 KiB; patched 3.0.1 startup 756.656 ms, median edit 1.078 ms, p95 4.429 ms, peak RSS 104924 KiB. Single comparative runs are not general performance guarantees. Both exceed the historical 100 MB editing budget in this container; no material increase was observed in this workload. The earlier Arch/Kitty benchmarks remain historical evidence only.

## Remaining validation limits

- Fresh online dependency installation from PyPI, native Arch/Kitty testing of this maintenance patch and native macOS/Windows execution are not independently verified here. The runtime ZIP uses the established installer design; distribution-specific prerequisite commands are guidance, not a tested matrix.
- Full adversarial audit of every execution path and cross-application FDX interoperability remain outside this targeted patch. Existing document-format and filesystem limitations are recorded in the user reference and public known-issues document.
- No release tag or remote changes were made in this environment. The release owner should test installation on their Arch machine, then review and commit the snapshot in the real Git repository before tagging/publishing.
