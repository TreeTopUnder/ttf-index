# Changelog

All notable changes to this project are documented in this file.

## 0.1.3 - 2026-11-28

- Keep an `s3://` `--input` samplesheet URI as `s3://`. TreeTopFlow on AWS Batch (Nextflow 26.04.6, no Fusion/Wave) passes `--input s3://codonyat/results/<team>/<job>/_input/samplesheet.csv`. v0.1.2 did `file(params.input).toString()` before `Channel.fromPath`, which dropped the scheme to `/codonyat/results/...` and failed with `No such file or directory`. Match ttf-metaphlan / ttf-emu / ttf-humann / ttf-generichness: `Channel.fromPath(params.input, checkIfExists: true).splitCsv(header: true)` when `--input` is set. The `--fasta` / `--id` shortcut still writes a local samplesheet only when `--input` is empty. CI asserts the channel source keeps the `s3://` scheme without a live S3 read.

## 0.1.2 - 2026-11-28

- Remove the nf-schema plugin and `validation {}` block from `nextflow.config`. TreeTopFlow production Nextflow 26.04.6 resolved nf-schema@2.8.0 (overriding the 2.2.1 pin), warned on `validation.helpEnabled` / `validation.failUnrecognisedParams`, then failed at startup with `No such variable: failUnrecognisedParams`. Local/CI stub-runs with the v1 parser only warned. Samplesheet parsing now uses `Channel.fromPath(...).splitCsv(header: true)` with the existing Groovy checks, matching ttf-metaphlan. CI rejects `validation {}` / nf-schema plugins and parses the config with the strict Nextflow syntax parser when available.
- Keep `BOWTIE2_BUILD` / `BWA_INDEX` at 16 vCPU / 64 GB / 24 h with unambiguous selectors: `label 'process_index'` (so they no longer inherit `process_high` 8 / 32 GB / 12 h) plus separate `withName: BOWTIE2_BUILD` and `withName: 'TTF_INDEX:BOWTIE2_BUILD'` (same for BWA) in both `conf/base.config` and last-included `conf/modules.config`. The failed production job still showed the 8 / 32 / 12 cap.

## 0.1.1 - 2026-11-28

Raise `BOWTIE2_BUILD` and `BWA_INDEX` to 16 vCPU / 64 GB / 24 h (`withName` selectors, including `*:BOWTIE2_BUILD` and `*:BWA_INDEX`) so TreeTopFlow can route them to the large queue. Other processes remain `process_high` (8 / 32 GB / 12 h) or lower. `process.resourceLimits` (`--max_cpus` / `--max_memory` / `--max_time`) still scale requests; the test profile caps index builds at 2 vCPU / 4 GB / 1 h. BWA `-b` remains derived from `task.memory`.

## 0.1.0 - 2026-11-28

Initial TreeTopFlow admin pipeline: decompress reference FASTA, `samtools faidx`, Bowtie2 and/or BWA indexes, per-sample `md5sums.txt` and `manifest.json`, and `pipeline_info/` (software versions, Nextflow trace, timeline, report).

- Samplesheet contract: CSV header `sample,fasta` (`fasta` is an `s3://` or `https://` URI string, or a local path). Optional `--fasta` / `--id` shortcut.
- `--aligners` comma list from `{bowtie2,bwa}` (default both).
- Bowtie2 large-index (`*.bt2l`) is auto-selected by `bowtie2-build` for references >4 Gb; `--bowtie2_large_index` forces it for tests.
- BWA index uses `-a bwtsw` in production (test profile uses `-a is` on the tiny fixture).
- CI: helper-script tests and nf-core schema lint (Nextflow on PATH), stub-run, and a real `-profile test,docker` job that inspects Bowtie2 (including `--bowtie2_large_index` / `*.bt2l`) and maps a short read with `bwa mem`.
