# ttf-index

Lean Bowtie2 and BWA reference indexing — a Nextflow DSL2 pipeline for TreeTopFlow **admin** use.

**Research use only. Not for clinical or diagnostic use.**

Version `0.1.3` builds Bowtie2 and/or BWA indexes for reference genomes and gene catalogues. TreeTopFlow writes a managed `--input` samplesheet and `--outdir`. A later admin step promotes published outputs to `s3://codonyat/refdb/`.

The first production target is the IGC human gut gene catalogue (~9.9 million sequences, 7.44 Gb, Bowtie2 only). `bowtie2-build` auto-selects the large index (`*.bt2l`) when the reference is >4 Gb.

## Inputs

`--input` samplesheet CSV (what TreeTopFlow writes). Header is exactly `sample,fasta`:

```csv
sample,fasta
IGC,s3://bucket/ref/IGC.fa.gz
GRCh38,https://example.com/GRCh38.fna
```

- `sample` matches `^[A-Za-z0-9._-]{1,100}$`
- `fasta` is a **string URI** (`s3://` or `https://`) or a local path, ending in `.fa` / `.fasta` / `.fna`, optionally `.gz`. It is **not** a Nextflow `--fasta` file-path param; the platform does not pass fasta/id as pipeline params.
- Multiple rows are supported; the platform sends one.

Local shortcut when `--input` is absent (writes `outdir/pipeline_info/input_samplesheet.csv`):

```bash
nextflow run . --fasta tests/data/tiny.fa.gz --id tiny --outdir results -profile docker
```

## Parameters

| Parameter | Default | Description |
|---|---|---|
| `--input` | required unless `--fasta`+`--id` | Samplesheet CSV (`sample,fasta`) |
| `--outdir` | required | Output directory (local or `s3://`). The pipeline writes **only** here |
| `--fasta` | `null` | Optional shortcut FASTA URI |
| `--id` | `null` | Optional shortcut sample name |
| `--aligners` | `bowtie2,bwa` | Comma list from `{bowtie2,bwa}` |
| `--bowtie2_large_index` | `false` | Force `bowtie2-build --large-index` (test the `*.bt2l` path). Production should leave this false |
| `--bwa_algorithm` | `bwtsw` | `bwa index -a` algorithm. Use `bwtsw` for large genomes; the test profile sets `is` |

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

`manifest.json` records the sample id, source FASTA URI, aligners, tool versions, Bowtie2 index type (`small` or `large`), per-file size and md5, and sequence count / total length from the `.fai` (the FASTA is never loaded into Groovy).

## Resources

`BOWTIE2_BUILD` and `BWA_INDEX` (`label 'process_index'`, plus `withName` for both the short name and `TTF_INDEX:BOWTIE2_BUILD` / `TTF_INDEX:BWA_INDEX`) request **16 vCPU / 64 GB / 24 h**. TreeTopFlow routes those two processes to a large queue. Everything else stays at `process_high` (**8 vCPU / 32 GB / 12 h**) or lower. Requests are scaled by `process.resourceLimits` (`--max_cpus` / `--max_memory` / `--max_time`); the test profile caps at 2 vCPU / 4 GB / 1 h.

| Process | Selector | CPUs | Memory | Time |
|---|---|---|---|---|
| `BOWTIE2_BUILD`, `BWA_INDEX` | `process_index` + `withName` | 16 | 64 GB | 24 h |
| Other `process_high` | `withLabel: process_high` | 8 | 32 GB | 12 h |
| gunzip, faidx, staging, manifest | `withLabel: process_low` | 2 | 4 GB | 4 h |

Bowtie2 uses `--threads ${task.cpus}`. BWA is single-threaded (`-a bwtsw`, `-b` block size derived from `task.memory`).

A ~7.4 Gb reference (IGC) needs **ample scratch disk** on the worker: decompressed FASTA plus Bowtie2 (or BWA) index files are several times the FASTA size. Size the AWS Batch work disk accordingly.

## Large Bowtie2 indexes

`bowtie2-build` writes `*.bt2` for references ≤4 Gb and `*.bt2l` above that (or when `--large-index` is passed). Publish patterns, md5sums, the manifest, and tests accept both.

For IGC, run Bowtie2 only:

```bash
nextflow run . \
  --input samplesheet.csv \
  --outdir s3://bucket/indexes \
  --aligners bowtie2 \
  -profile awsbatch \
  -c /path/to/worker/awsbatch.config \
  -work-dir s3://bucket/work
```

## Run

```bash
nextflow run . \
  --input samplesheet.csv \
  --outdir results \
  -profile docker
```

AWS Batch (TreeTopFlow controllers pass the worker config with `-c`; do not require `--aws_queue`):

```bash
nextflow run . \
  -profile awsbatch \
  -c /path/to/worker/awsbatch.config \
  -work-dir s3://bucket/work \
  --input samplesheet.csv \
  --outdir s3://bucket/results
```

Stub-run (DAG compile, no containers required):

```bash
nextflow run . -profile test -stub-run --outdir results_both
nextflow run . -profile test -stub-run --aligners bowtie2 --outdir results_bt2
nextflow run . -profile test -stub-run --aligners bwa --outdir results_bwa
nextflow run . -profile test -stub-run --aligners bowtie2 --bowtie2_large_index true --outdir results_large
nextflow run . -profile test -stub-run --input false --fasta tests/data/tiny.fa.gz --id tiny --outdir results_shortcut
```

Helper-script tests:

```bash
python tests/test_scripts.py
```

If Docker is available, a real run (CI also runs this on GitHub Actions, plus `--bowtie2_large_index true` to load `*.bt2l`):

```bash
nextflow run . -profile test,docker --outdir results_docker
bowtie2-inspect -s results_docker/tiny/bowtie2/tiny
bwa mem results_docker/tiny/bwa/tiny tests/data/tiny_read.fq
```

## Modules

Standard `nf-core/modules` (see `modules.json`):

- `nf-core/gunzip`
- `nf-core/samtools/faidx`
- `nf-core/bowtie2/build` (`--threads ${task.cpus}`; `*.bt2` and `*.bt2l`)
- `nf-core/bwa/index` (`ext.prefix` / `ext.args` for `-a` and `-b`)

Local modules: `STAGE_FASTA` (symlink to `<sample>.fa` without copying), `INDEX_MANIFEST` (md5 + manifest).

## License

MIT. nf-core modules retain their upstream MIT license. Bowtie2, BWA, and samtools retain their respective licenses.
