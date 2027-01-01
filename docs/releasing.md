# Preparing an alpha

## Replay checks on a signed archive

From a trusted installation, run `./bin/tachyon verify-package dist allowed-signers --proofs`. Supply the allowed signers separately. The tool snapshots the package, verifies the signature and both hashes, then uses the system gzip reader with a 15 second deadline. It accepts the current distribution list in the exact order and format produced by this packager. A different file inventory requires a matching trusted installation.

The local [proof checker](proofs.md) reads three source files from the archive. No program from the archive runs. This checks selected rewrite rules. It cannot establish that the packaged compiler was built from that source. Keep the independent rebuild and binary comparison. Without `--proofs`, verification stops after authenticating the signed digests.

## Build and verify a local package

Start in a trusted, clean checkout. The package includes the current source files, the two pinned seeds, the examples, tests and a compiler built for the host. It leaves the existing installation alone. On macOS, run these commands outside Rosetta.

```sh
./bin/tachyon package dist
(cd dist && ../bin/tachyon digest -c SHA256SUMS)
mkdir local-install
tar -xzf dist/tachyon-*.tar.gz -C local-install
cd local-install/tachyon
./bin/tachyon digest -c MANIFEST.sha256
./bin/tachyon bootstrap --verify
./bin/tachyon digest -c MANIFEST.sha256
./bin/tachyon test examples/report
./bin/tachyon run examples/report -- examples/report/orders.csv daily.csv
cmp daily.csv examples/report/expected.csv
```

Use a new output directory each time. Everything after obtaining the checkout works offline. The generated compiler stays in the installation. To uninstall, remove that installation directory after saving any edits or reports. No system files are installed. If you used incremental builds, their optional cache lives under `~/.tachyon-cache`.

Publish the archive digest in `SHA256SUMS` and the compiler and seed digests in `MANIFEST.sha256` through a trusted release channel. Compare the archive digest with the trusted value before extraction. Checksums can detect corruption. Anyone who can replace both an archive and its checksums can create a matching pair. The macOS build uses an ad hoc signature and has no notarisation.

## Rehearse an upgrade and rollback

The candidate must have a local Git tag. Use an earlier trusted commit or tag with a compatible bootstrap driver and launcher as the prior revision. These commands run code from both revisions. Review them first. Replace the example names with the actual tag and revision.

```sh
./bin/tachyon rehearse candidate-tag prior-tag evidence-mac
```

Run the same command with `evidence-linux` on x86-64 Linux. The Mac run requires an Apple M5. The rehearsal builds fresh snapshots of the two revisions, runs the full local suite and [benchmarks](compiler.md#measure-performance), checks the packaged candidate and switches a private test path to the candidate and back. After rollback, the prior compiler and the sample application must match their earlier bytes. Collect the complete evidence directories from both hosts. Treat an interrupted run as incomplete and restart in a new directory.

For a local check with two already built installations, run `./bin/tachyon rollback PRIOR_DIRECTORY CANDIDATE_DIRECTORY`. This checks the switch only. The release rehearsal also needs native test logs and the tagged candidate.

## Record pilot outcomes

Use a tab-separated `pilot.tsv`. Keep personal details out of the file. Each row below lists the fields in order.

| Rows | Fields |
| --- | --- |
| 1 | `revision`, full candidate commit ID |
| 2–6 | `participant`, unique anonymous ID, elapsed seconds, outcome, issue |
| 7 | `retest`, most common issue, `passed`, test record |

Use `unaided`, `assisted` or `failed` for each outcome. Record whole seconds. Use letters, digits, underscores and hyphens for IDs and issues. Give each failed, assisted or late attempt an issue. Use `none` for a run without problems. At least four of the five new users must complete the activity unaided within 900 seconds. Fix the most common problem and record a passing retest. In a tie, record a retest of one of the tied issues. If there were no issues, supply `retest`, `none`, `unneeded`, `none`. Repeat the pilot if the candidate revision changes.

Prepare a separate `signoff.tsv` with three tab-separated fields per row. Each of the 23 tasks A01–A06, B01–B08 and C01–C09 needs one row with the task ID, the full candidate commit ID and a reference to the supporting evidence. Include one further row with `limits`, the commit ID and the HTTPS URL of the [published limits](compiler.md#memory-and-limits).

## Check the candidate

```sh
./bin/tachyon release-check candidate-tag evidence-mac evidence-linux pilot.tsv signoff.tsv
```

The check rejects missing, inconsistent or stale records. The benchmark must contain all eight 30-run summaries. A Linux timer may report memory below its resolution for the small scalar sum. Preserve that label and inspect the other workload measurements.

A maintainer must check the underlying logs, test records and pilot outcomes, review any performance regressions and confirm there are no outstanding safety failures. These checks cannot authenticate a test machine or a participant. No command above creates a tag, publishes a release or sends evidence anywhere.
