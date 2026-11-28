include { GUNZIP } from '../modules/nf-core/gunzip/main'
include { SAMTOOLS_FAIDX } from '../modules/nf-core/samtools/faidx/main'
include { BOWTIE2_BUILD } from '../modules/nf-core/bowtie2/build/main'
include { BWA_INDEX } from '../modules/nf-core/bwa/index/main'
include { STAGE_FASTA } from '../modules/local/stage_fasta/main'
include { INDEX_MANIFEST } from '../modules/local/index_manifest/main'

workflow TTF_INDEX {
    take:
    ch_input
    aligners

    main:
    ch_versions = Channel.empty()
    def want_bowtie2 = aligners.contains('bowtie2')
    def want_bwa     = aligners.contains('bwa')

    ch_split = ch_input.branch { _meta, fasta ->
        gz: fasta.name.endsWith('.gz')
        plain: true
    }

    GUNZIP(ch_split.gz)
    ch_versions = ch_versions.mix(GUNZIP.out.versions)

    ch_uncompressed = GUNZIP.out.gunzip.mix(ch_split.plain)

    STAGE_FASTA(ch_uncompressed)

    SAMTOOLS_FAIDX(
        STAGE_FASTA.out.fasta,
        [[:], []],
        false
    )
    ch_versions = ch_versions.mix(SAMTOOLS_FAIDX.out.versions)

    if (want_bowtie2) {
        BOWTIE2_BUILD(STAGE_FASTA.out.fasta)
        ch_versions = ch_versions.mix(BOWTIE2_BUILD.out.versions)
        ch_bowtie2 = BOWTIE2_BUILD.out.index
    } else {
        ch_bowtie2 = STAGE_FASTA.out.fasta.map { meta, _fasta ->
            [meta, file("${projectDir}/assets/NO_BT2")]
        }
    }

    if (want_bwa) {
        BWA_INDEX(STAGE_FASTA.out.fasta)
        ch_versions = ch_versions.mix(BWA_INDEX.out.versions)
        ch_bwa = BWA_INDEX.out.index
    } else {
        ch_bwa = STAGE_FASTA.out.fasta.map { meta, _fasta ->
            [meta, file("${projectDir}/assets/NO_BWA")]
        }
    }

    ch_tool_versions = ch_versions
        .map { path -> path.text }
        .unique()
        .collectFile(name: 'tool_versions.yml', newLine: true)
        .ifEmpty(file("${projectDir}/assets/EMPTY_VERSIONS.yml"))

    ch_manifest_input = STAGE_FASTA.out.fasta
        .join(SAMTOOLS_FAIDX.out.fai)
        .join(ch_bowtie2)
        .join(ch_bwa)

    INDEX_MANIFEST(
        ch_manifest_input,
        ch_tool_versions,
        aligners
    )
    ch_versions = ch_versions.mix(INDEX_MANIFEST.out.versions)

    ch_versions
        .map { path -> path.text }
        .unique()
        .mix(
            Channel.of(
                """
                Workflow:
                    ttf-index: ${workflow.manifest.version}
                    nextflow: ${workflow.nextflow.version}
                """.stripIndent()
            )
        )
        .collectFile(
            name: 'software_versions.yml',
            storeDir: "${params.outdir}/pipeline_info",
            sort: true,
            newLine: true
        )

    emit:
    versions = ch_versions
}
