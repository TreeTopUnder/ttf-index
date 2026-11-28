process INDEX_MANIFEST {
    tag "$meta.id"
    label 'process_low'

    conda "${moduleDir}/environment.yml"
    container "${workflow.containerEngine == 'singularity' && !task.ext.singularity_pull_docker_container
        ? 'https://depot.galaxyproject.org/singularity/python:3.11'
        : 'docker.io/library/python:3.11-slim'}"

    input:
    tuple val(meta), path(fasta), path(fai), path(bowtie2_index), path(bwa_index)
    path versions
    val aligners

    output:
    tuple val(meta), path("md5sums.txt")  , emit: md5sums
    tuple val(meta), path("manifest.json"), emit: manifest
    path "versions.yml"                   , emit: versions

    when:
    task.ext.when == null || task.ext.when

    script:
    def bt2_arg = bowtie2_index.name.startsWith('NO_BT2') || bowtie2_index.name.startsWith('NO_INDEX') ? '' : "--bowtie2-dir ${bowtie2_index}"
    def bwa_arg = bwa_index.name.startsWith('NO_BWA') || bwa_index.name.startsWith('NO_INDEX') ? '' : "--bwa-dir ${bwa_index}"
    def versions_arg = versions ? "--versions ${versions}" : ''
    """
    build_index_manifest.py \\
        --sample ${meta.id} \\
        --source-fasta '${meta.fasta_uri}' \\
        --aligners '${aligners.join(',')}' \\
        --fasta ${fasta} \\
        --fai ${fai} \\
        ${bt2_arg} \\
        ${bwa_arg} \\
        ${versions_arg} \\
        --pipeline-version ${workflow.manifest.version} \\
        --md5sums md5sums.txt \\
        --manifest manifest.json

    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        python: \$(python3 --version | sed 's/Python //')
    END_VERSIONS
    """

    stub:
    def bt2_arg = bowtie2_index.name.startsWith('NO_BT2') || bowtie2_index.name.startsWith('NO_INDEX') ? '' : "--bowtie2-dir ${bowtie2_index}"
    def bwa_arg = bwa_index.name.startsWith('NO_BWA') || bwa_index.name.startsWith('NO_INDEX') ? '' : "--bwa-dir ${bwa_index}"
    def versions_arg = versions ? "--versions ${versions}" : ''
    """
    build_index_manifest.py \\
        --sample ${meta.id} \\
        --source-fasta '${meta.fasta_uri}' \\
        --aligners '${aligners.join(',')}' \\
        --fasta ${fasta} \\
        --fai ${fai} \\
        ${bt2_arg} \\
        ${bwa_arg} \\
        ${versions_arg} \\
        --pipeline-version ${workflow.manifest.version} \\
        --md5sums md5sums.txt \\
        --manifest manifest.json

    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        python: \$(python3 --version | sed 's/Python //')
    END_VERSIONS
    """
}
