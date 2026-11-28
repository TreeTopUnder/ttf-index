#!/usr/bin/env nextflow

nextflow.enable.dsl = 2

// CI check: an s3:// --input URI must stay s3:// for Channel.fromPath.
// file('s3://...').toString() drops the scheme on Nextflow 26.04.6 without Fusion
// (the v0.1.2 production bug). This script does not read from S3.

params.main_nf = "${projectDir}/../main.nf"

workflow {
    def s3uri = 's3://codonyat/results/team/job/_input/samplesheet.csv'
    def rewritten = file(s3uri).toString()
    log.info "file('${s3uri}').toString() => '${rewritten}'"

    if (rewritten.startsWith('/codonyat/') || rewritten == '/codonyat/results/team/job/_input/samplesheet.csv') {
        log.info "Reproduced v0.1.2 rewrite (s3:// dropped to local path)"
    } else if (!rewritten.startsWith('s3://')) {
        log.info "file().toString() dropped the s3:// scheme"
    } else {
        log.info "file().toString() kept s3:// on this Nextflow; source assertion still required"
    }

    def mainFile = file(params.main_nf)
    if (!mainFile.exists()) {
        error "Cannot read ${params.main_nf}"
    }
    def src = mainFile.text
    def workflowIdx = src.indexOf('workflow {')
    if (workflowIdx < 0) {
        error "main.nf has no workflow { block"
    }
    def body = src.substring(workflowIdx)
    def fastaIdx = body.indexOf('hasValue(params.fasta)')
    def inputBranch = fastaIdx < 0 ? body : body.substring(0, fastaIdx)

    if (!inputBranch.contains('fromPath(params.input, checkIfExists: true)')) {
        error "main.nf must pass params.input to Channel.fromPath (keep s3:// scheme), matching ttf-metaphlan"
    }
    if (inputBranch.contains('inputSheet = file(params.input)')) {
        error "main.nf must not wrap params.input in file() before fromPath; Path.toString rewrites ${s3uri} to ${rewritten}"
    }
    if (inputBranch.contains('fromPath(inputSheet.toString()')) {
        error "main.nf must not pass a Path.toString() into fromPath when --input is set"
    }
    if (!body.contains('writeShortcutSamplesheet(params.id, params.fasta)')) {
        error "main.nf must keep the --fasta / --id shortcut when --input is empty"
    }

    log.info "Channel.fromPath(params.input) keeps the s3:// scheme (no local rewrite)"
}
