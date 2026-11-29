# ttf-index

Reference Indexing (Bowtie2 2.5 and BWA 0.7) — a Nextflow DSL2 pipeline maintained by TreeTopUnder, for TreeTopFlow administrator use.

**Research use only. Not for clinical or diagnostic use.**

Version `0.1.3` builds Bowtie2 and/or BWA indexes for reference genomes and gene catalogues. TreeTopFlow writes a managed `--input` samplesheet and `--outdir`. A later administrator step promotes published outputs to the platform reference store (`s3://codonyat/refdb/`).

This is not a user-facing analysis pipeline. It prepares indexes that other pipelines consume. The first production target documented in the repository is the IGC human gut gene catalogue (about 9.9 million sequences, 7.44 Gb, Bowtie2 only). `bowtie2-build` auto-selects the large index (`*.bt2l`) when the reference is larger than 4 Gb.

## Repository location

The working repository is currently [sjoclaudi/ttf-index](https://github.com/sjoclaudi/ttf-index). A move to the TreeTopUnder GitHub organization is planned. A stub repository already exists at [TreeTopUnder/ttf-index](https://github.com/TreeTopUnder/ttf-index) and contains only a short README, so `nextflow run TreeTopUnder/ttf-index` would not run this pipeline until that move is complete. Use the `sjoclaudi/ttf-index` command below until then.

## What it does

1. Stage each FASTA from the samplesheet (`s3://`, `https://`, or a local path), decompressing `.gz` when needed.
2. Index the FASTA with `samtools faidx`.
3. Build a Bowtie2 index and/or a BWA index, according to `--aligners`.
4. Write per-sample `md5sums.txt` and `manifest.json` (tool versions, index type, file sizes and checksums, sequence count and total length from the `.fai`).

## Inputs

`--input` samplesheet CSV (what TreeTopFlow writes). Header is exactly `sample,fasta`:

```csv
sample,fasta
IGC,s3://bucket/ref/IGC.fa.gz
GRCh38,https://example.com/GRCh38.fna
```

- `sample` matches `^[A-Za-z0-9._-]{1,100}$`.
- `fasta` is a string URI (`s3://` or `https://`) or a local path, ending in `.fa` / `.fasta` / `.fna`, optionally `.gz`. It is not a Nextflow `--fasta` file-path parameter; the platform does not pass fasta/id as pipeline params.
- Multiple rows are supported; the platform sends one.

Local shortcut when `--input` is absent (writes `outdir/pipeline_info/input_samplesheet.csv`):

```bash
nextflow run sjoclaudi/ttf-index -r v0.1.3 \
  --fasta tests/data/tiny.fa.gz \
  --id tiny \
  --outdir results \
  -profile docker
```

(The `--fasta` / `--id` shortcut is intended for a clone or a launch that can see `tests/data/tiny.fa.gz`.)

## Outputs

```
outdir/
  <sample>/fasta/<sample>.fa
  <sample>/fasta/<sample>.fa.fai
  <sample>/bowtie2/<sample>.*.bt2          # or *.bt2l (large index), flat in this folder
  <sample>/bwa/<sample>.{amb,ann,bwt,pac,sa}
  <sample>/md5sums.txt
  <sample>/manifest.json
  pipeline_info/software_versions.yml
  pipeline_info/execution_trace.txt
  pipeline_info/execution_timeline.html
  pipeline_info/execution_report.html
```

## Requirements

- Nextflow 23.10.0 or later (the pipeline manifest requires `>=23.10.0`). TreeTopFlow production has been run with Nextflow 26.04.6.
- Docker, Singularity, or Conda. The documented command-line path uses `-profile docker`.
- Enough scratch disk for the decompressed FASTA plus the index files (several times the FASTA size for a catalogue the size of IGC).

## Quick start

Until the repository lives under TreeTopUnder, run it from the current location:

```bash
nextflow run sjoclaudi/ttf-index -r v0.1.3 \
  --input samplesheet.csv \
  --outdir results \
  -profile docker
```

Once the move is complete, the same command with `TreeTopUnder/ttf-index` is the intended form:

```bash
nextflow run TreeTopUnder/ttf-index -r v0.1.3 \
  --input samplesheet.csv \
  --outdir results \
  -profile docker
```

For IGC, run Bowtie2 only:

```bash
nextflow run sjoclaudi/ttf-index -r v0.1.3 \
  --input samplesheet.csv \
  --outdir s3://bucket/indexes \
  --aligners bowtie2 \
  -profile awsbatch \
  -c /path/to/worker/awsbatch.config \
  -work-dir s3://bucket/work
```

AWS Batch (TreeTopFlow controllers pass the worker config with `-c`; do not require `--aws_queue`):

```bash
nextflow run sjoclaudi/ttf-index -r v0.1.3 \
  -profile awsbatch \
  -c /path/to/worker/awsbatch.config \
  -work-dir s3://bucket/work \
  --input samplesheet.csv \
  --outdir s3://bucket/results
```

Stub-run (DAG compile, no containers required), from a clone:

```bash
nextflow run . -profile test -stub-run --outdir results_both
nextflow run . -profile test -stub-run --aligners bowtie2 --outdir results_bt2
nextflow run . -profile test -stub-run --aligners bwa --outdir results_bwa
nextflow run . -profile test -stub-run --aligners bowtie2 --bowtie2_large_index true --outdir results_large
```

## Parameters

| Parameter | Default | Description |
|---|---|---|
| `--input` | required unless `--fasta`+`--id` | Samplesheet CSV (`sample,fasta`) |
| `--outdir` | required | Output directory (local or `s3://`). The pipeline writes only here |
| `--fasta` | `null` | Optional shortcut FASTA URI |
| `--id` | `null` | Optional shortcut sample name |
| `--aligners` | `bowtie2,bwa` | Comma list from `{bowtie2,bwa}` |
| `--bowtie2_large_index` | `false` | Force `bowtie2-build --large-index` (test the `*.bt2l` path). Production should leave this false |
| `--bwa_algorithm` | `bwtsw` | `bwa index -a` algorithm. Use `bwtsw` for large genomes; the test profile sets `is` |

## Resources

`BOWTIE2_BUILD` and `BWA_INDEX` (`label 'process_index'`) request 16 vCPU / 64 GB / 24 h. TreeTopFlow routes those two processes to a large queue. Everything else stays at `process_high` (8 vCPU / 32 GB / 12 h) or lower. Requests are scaled by `process.resourceLimits` (`--max_cpus` / `--max_memory` / `--max_time`); the test profile caps at 2 vCPU / 4 GB / 1 h.

Bowtie2 uses `--threads ${task.cpus}`. BWA is single-threaded (`-a bwtsw`, `-b` block size derived from `task.memory`).

## Citations

- Langmead B, Salzberg SL. Fast gapped-read alignment with Bowtie 2. *Nature Methods* (2012) 9:357–359. https://doi.org/10.1038/nmeth.1923
- Li H, Durbin R. Fast and accurate short read alignment with Burrows–Wheeler transform. *Bioinformatics* (2009) 25:1754–1760. https://doi.org/10.1093/bioinformatics/btp324
- Danecek P, *et al.* Twelve years of SAMtools and BCFtools. *GigaScience* (2021) 10:giab008. https://doi.org/10.1093/gigascience/giab008
- Di Tommaso P, *et al.* Nextflow enables reproducible computational workflows. *Nature Biotechnology* (2017) 35:316–319. https://doi.org/10.1038/nbt.3820
- Ewels P, *et al.* The nf-core framework for community-curated bioinformatics pipelines. *Nature Biotechnology* (2020) 38:276–278. https://doi.org/10.1038/s41587-020-0439-x

When the indexed reference is the integrated gene catalog, also cite Li J, Jia H, Cai X, *et al.* An integrated catalog of reference genes in the human gut microbiome. *Nature Biotechnology* (2014) 32:834–841. https://doi.org/10.1038/nbt.2942

## Maintained by TreeTopUnder

This pipeline is maintained by TreeTopUnder.

https://treetopunder.com

## Available in TreeTopFlow

ttf-index is an administrator pipeline for TreeTopFlow. It builds reference indexes that other analysis pipelines use. It is not offered as a standard user analysis in the New project list.

TreeTopFlow: https://flow.treetopunder.com

In the platform it may be listed as **Reference Indexing (Bowtie2 2.5 and BWA 0.7)**.

Production TreeTopFlow jobs for this pipeline have been run (the v0.1.2 and v0.1.3 changelog records fixes for those jobs).

## Third-party tools and licences

The MIT licence below covers this pipeline’s Nextflow workflow, configuration, and local helper scripts. It does not cover the aligners or the reference FASTA you pass in. Those keep their own terms. The pipeline invokes the tools as separate programs in containers; it does not bundle their source.

| Component | Version in this pipeline | Licence (software) | Notes |
|---|---|---|---|
| Bowtie2 | 2.5.4 (`biocontainers/bowtie2:2.5.4--he96a11b_5`) | GPL-3.0 | |
| BWA | 0.7.18 (`biocontainers/bwa:0.7.18--he4a0461_1`) | GPL-3.0 | |
| samtools / htslib | 1.21 | MIT | |
| nf-core modules | vendored in `modules/nf-core` | MIT | |
| Nextflow | required `>=23.10.0` | Apache-2.0 | |

If you index the IGC catalogue, cite Li *et al.* 2014 (DOI above). Supporting data are deposited at GigaDB, https://doi.org/10.5524/100064. Confirm the catalogue’s reuse terms before redistributing a production index.

Users are responsible for complying with the licences of the tools and data they run.

## Licence

This pipeline’s code is released under the MIT Licence. Copyright (c) 2026 TreeTopUnder. See [LICENSE](LICENSE).
