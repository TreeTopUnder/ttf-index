# Changelog

All notable changes to this project are documented in this file.

## 0.1.0 - 2026-11-28

Initial TreeTopFlow admin pipeline: decompress reference FASTA, `samtools faidx`, Bowtie2 and/or BWA indexes, per-sample `md5sums.txt` and `manifest.json`, and `pipeline_info/` (software versions, Nextflow trace, timeline, report).

- Samplesheet contract: CSV header `sample,fasta` (`fasta` is an `s3://` or `https://` URI string, or a local path). Optional `--fasta` / `--id` shortcut.
- `--aligners` comma list from `{bowtie2,bwa}` (default both).
- Bowtie2 large-index (`*.bt2l`) is auto-selected by `bowtie2-build` for references >4 Gb; `--bowtie2_large_index` forces it for tests.
- BWA index uses `-a bwtsw` in production (test profile uses `-a is` on the tiny fixture).
