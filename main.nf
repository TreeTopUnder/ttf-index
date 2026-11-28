#!/usr/bin/env nextflow

nextflow.enable.dsl = 2

include { TTF_INDEX } from './workflows/index'

def helpMessage() {
    log.info(
        """
        ttf-index ${workflow.manifest.version}
        Bowtie2 and BWA reference indexing for TreeTopFlow (admin-only)

        Research use only. Not for clinical or diagnostic use.

        Required:
          --input             Samplesheet CSV with columns sample,fasta
          --outdir            Output directory (pipeline writes only here)

        Local shortcut (when --input is absent):
          --fasta             FASTA URI (s3://, https://, or local path)
          --id                Sample name (used as output prefix)

        Optional:
          --aligners          Comma list from {bowtie2,bwa} (default: bowtie2,bwa)
          --bowtie2_large_index  Force bowtie2-build --large-index (default: false)
        """.stripIndent()
    )
}

def hasValue(raw) {
    if (raw == null) {
        return false
    }
    def value = raw.toString().trim()
    return value && value != 'null' && value.toLowerCase() != 'false'
}

def parseAligners(raw) {
    def allowed = ['bowtie2', 'bwa'] as Set
    def items = raw.toString().split(',').collect { token -> token.trim().toLowerCase() }.findAll { token -> token }
    def invalid = items.findAll { token -> !(token in allowed) }
    if (invalid) {
        error "Invalid --aligners value(s): ${invalid.join(', ')}. Allowed: bowtie2,bwa"
    }
    if (!items) {
        error "Parameter --aligners must list at least one of: bowtie2,bwa"
    }
    return items.unique()
}

def resolveFasta(raw) {
    if (raw == null) {
        return null
    }
    def value = raw.toString().trim()
    if (!value) {
        return null
    }
    if (value.startsWith('s3://') || value.startsWith('http://') || value.startsWith('https://')) {
        return file(value)
    }
    def candidate = file(value)
    if (candidate.exists()) {
        return candidate
    }
    def fromProject = file("${workflow.projectDir}/${value}")
    if (fromProject.exists()) {
        return fromProject
    }
    return candidate
}

def writeShortcutSamplesheet(id, fastaUri) {
    def sheetDir = file("${params.outdir}/pipeline_info")
    sheetDir.mkdirs()
    def sheet = file("${params.outdir}/pipeline_info/input_samplesheet.csv")
    sheet.text = "sample,fasta\n${id},${fastaUri}\n"
    return sheet
}

def createFastaChannel(LinkedHashMap row) {
    def sample = row.sample?.toString()?.trim()
    if (!sample) {
        error "Samplesheet rows must include a non-empty 'sample' value"
    }
    def fastaUri = row.fasta?.toString()?.trim()
    if (!fastaUri) {
        error "Sample ${sample} is missing fasta"
    }
    def fasta = resolveFasta(fastaUri)
    if (!fasta) {
        error "Sample ${sample} has an empty fasta URI"
    }
    def meta = [id: sample, fasta_uri: fastaUri]
    return [meta, fasta]
}

workflow {
    workflow.onComplete = {
        log.info(workflow.success ? "ttf-index completed successfully (research use only)" : "ttf-index failed")
    }

    if (params.help) {
        helpMessage()
        exit 0
    }

    if (!params.outdir) {
        error "Missing required parameter --outdir"
    }

    def aligners = parseAligners(params.aligners)
    if (!(params.bwa_algorithm in ['bwtsw', 'is'])) {
        error "Parameter --bwa_algorithm must be one of: bwtsw, is"
    }

    // Pass the --input URI string to fromPath so an s3 scheme is not dropped
    // (Nextflow 26.04.6 without Fusion rewrites a Path toString to a local path).
    if (hasValue(params.input)) {
        ch_input = Channel
            .fromPath(params.input, checkIfExists: true)
            .splitCsv(header: true)
            .map { row -> createFastaChannel(row) }
    } else if (hasValue(params.fasta) && hasValue(params.id)) {
        def inputSheet = writeShortcutSamplesheet(params.id, params.fasta)
        ch_input = Channel
            .fromPath(inputSheet.toString(), checkIfExists: true)
            .splitCsv(header: true)
            .map { row -> createFastaChannel(row) }
    } else {
        error "Provide --input samplesheet CSV or both --fasta and --id"
    }

    TTF_INDEX(
        ch_input,
        aligners
    )
}
