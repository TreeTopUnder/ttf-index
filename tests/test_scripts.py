#!/usr/bin/env python3
"""Unit tests for ttf-index helper scripts and JSON schemas."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin"


class ManifestBuilderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = Path(tempfile.mkdtemp(prefix="ttf-index-manifest-"))
        self.addCleanup(shutil.rmtree, self.tmpdir, True)
        fasta = self.tmpdir / "tiny.fa"
        fasta.write_text(">seq1\nACGTACGT\n>seq2\nGATTACA\n")
        fai = self.tmpdir / "tiny.fa.fai"
        fai.write_text("seq1\t8\t6\t8\t9\nseq2\t7\t21\t7\t8\n")
        bt2 = self.tmpdir / "bowtie2"
        bt2.mkdir()
        (bt2 / "tiny.1.bt2").write_bytes(b"bt2")
        (bt2 / "tiny.rev.1.bt2").write_bytes(b"rev")
        bwa = self.tmpdir / "bwa"
        bwa.mkdir()
        for suffix in (".amb", ".ann", ".bwt", ".pac", ".sa"):
            (bwa / f"tiny{suffix}").write_bytes(b"bwa")
        versions = self.tmpdir / "versions.yml"
        versions.write_text(
            "BOWTIE2_BUILD:\n    bowtie2: 2.5.4\nBWA_INDEX:\n    bwa: 0.7.18\n"
            "SAMTOOLS_FAIDX:\n    samtools: 1.21\n"
        )
        self.fasta = fasta
        self.fai = fai
        self.bt2 = bt2
        self.bwa = bwa
        self.versions = versions

    def _run(self, extra: list[str]) -> tuple[Path, Path]:
        md5sums = self.tmpdir / "md5sums.txt"
        manifest = self.tmpdir / "manifest.json"
        cmd = [
            sys.executable,
            str(BIN / "build_index_manifest.py"),
            "--sample",
            "tiny",
            "--source-fasta",
            "s3://bucket/tiny.fa.gz",
            "--aligners",
            "bowtie2,bwa",
            "--fasta",
            str(self.fasta),
            "--fai",
            str(self.fai),
            "--versions",
            str(self.versions),
            "--pipeline-version",
            "0.1.0",
            "--md5sums",
            str(md5sums),
            "--manifest",
            str(manifest),
            *extra,
        ]
        subprocess.check_call(cmd)
        return md5sums, manifest

    def test_small_bowtie2_and_bwa(self) -> None:
        md5sums, manifest_path = self._run(
            ["--bowtie2-dir", str(self.bt2), "--bwa-dir", str(self.bwa)]
        )
        text = md5sums.read_text()
        self.assertIn("fasta/tiny.fa", text)
        self.assertIn("fasta/tiny.fa.fai", text)
        self.assertIn("bowtie2/tiny.1.bt2", text)
        self.assertIn("bwa/tiny.bwt", text)
        self.assertNotIn(".bt2l", text)
        manifest = json.loads(manifest_path.read_text())
        self.assertEqual(manifest["sample"], "tiny")
        self.assertEqual(manifest["source_fasta"], "s3://bucket/tiny.fa.gz")
        self.assertEqual(manifest["aligners"], ["bowtie2", "bwa"])
        self.assertEqual(manifest["bowtie2_index_type"], "small")
        self.assertEqual(manifest["sequence_count"], 2)
        self.assertEqual(manifest["total_length"], 15)
        self.assertEqual(manifest["tool_versions"]["bowtie2"], "2.5.4")
        self.assertEqual(manifest["tool_versions"]["ttf-index"], "0.1.0")
        paths = {entry["path"] for entry in manifest["files"]}
        self.assertIn("bowtie2/tiny.1.bt2", paths)
        self.assertIn("bwa/tiny.sa", paths)

    def test_large_bowtie2_index(self) -> None:
        for child in self.bt2.iterdir():
            child.unlink()
        (self.bt2 / "tiny.1.bt2l").write_bytes(b"bt2l")
        (self.bt2 / "tiny.rev.1.bt2l").write_bytes(b"revl")
        md5sums, manifest_path = self._run(["--bowtie2-dir", str(self.bt2)])
        self.assertIn("bowtie2/tiny.1.bt2l", md5sums.read_text())
        self.assertNotIn(".bt2\n", md5sums.read_text().replace(".bt2l", ""))
        manifest = json.loads(manifest_path.read_text())
        self.assertEqual(manifest["bowtie2_index_type"], "large")

    def test_empty_fai(self) -> None:
        self.fai.write_text("")
        _, manifest_path = self._run([])
        manifest = json.loads(manifest_path.read_text())
        self.assertEqual(manifest["sequence_count"], 0)
        self.assertEqual(manifest["total_length"], 0)
        self.assertIsNone(manifest["bowtie2_index_type"])


class SchemaTests(unittest.TestCase):
    def test_schemas_are_valid_json_schema(self) -> None:
        try:
            from jsonschema.validators import validator_for
        except ImportError as exc:  # pragma: no cover
            self.skipTest(f"jsonschema is not installed: {exc}")

        for rel in ("nextflow_schema.json", "assets/schema_input.json"):
            path = ROOT / rel
            with path.open() as handle:
                schema = json.load(handle)
            validator_for(schema).check_schema(schema)
            self.assertIn("$schema", schema)
            self.assertEqual(schema["type"] in {"object", "array"}, True)

    def test_input_schema_is_reference_format(self) -> None:
        schema = json.loads((ROOT / "assets" / "schema_input.json").read_text())
        props = schema["items"]["properties"]
        self.assertEqual(set(props), {"sample", "fasta"})
        self.assertNotIn("fastq_1", props)
        self.assertNotIn("fastq_2", props)
        self.assertEqual(props["sample"]["pattern"], "^[A-Za-z0-9._-]{1,100}$")
        self.assertEqual(props["fasta"]["type"], "string")
        self.assertNotEqual(props["fasta"].get("format"), "file-path")
        self.assertIn("s3://", props["fasta"]["pattern"])
        self.assertIn("fa|fasta|fna", props["fasta"]["pattern"])

    def test_nextflow_schema_exposes_required_params(self) -> None:
        schema = json.loads((ROOT / "nextflow_schema.json").read_text())
        defs = schema.get("$defs") or schema.get("definitions")
        self.assertIsNotNone(defs)
        props = {}
        for group in defs.values():
            props.update(group.get("properties", {}))
        for key in [
            "input",
            "outdir",
            "fasta",
            "id",
            "aligners",
            "bowtie2_large_index",
            "bwa_algorithm",
        ]:
            self.assertIn(key, props)
        self.assertEqual(props["aligners"]["default"], "bowtie2,bwa")
        self.assertFalse(props["bowtie2_large_index"]["default"])
        self.assertEqual(props["bwa_algorithm"]["default"], "bwtsw")
        self.assertEqual(props["input"].get("schema"), "assets/schema_input.json")
        self.assertIn("outdir", defs["input_output_options"]["required"])
        self.assertNotIn("input", defs["input_output_options"]["required"])
        self.assertIn("TreeTopUnder/ttf-index", schema["$id"])

    def test_nextflow_config_manifest_and_test_profile(self) -> None:
        config = (ROOT / "nextflow.config").read_text()
        self.assertIn("name            = 'ttf-index'", config)
        self.assertIn("version         = '0.1.3'", config)
        self.assertIn("https://github.com/TreeTopUnder/ttf-index", config)
        self.assertNotIn("nf-schema", config)
        self.assertNotIn("nf-validation", config)
        self.assertNotRegex(config, r"validation\s*\{")
        self.assertNotIn("failUnrecognisedParams", config)
        self.assertNotIn("plugins {", config)
        main_nf = (ROOT / "main.nf").read_text()
        self.assertNotIn("plugin/nf-schema", main_nf)
        self.assertNotIn("samplesheetToList", main_nf)
        self.assertNotIn("validateParameters", main_nf)
        self.assertNotIn("paramsSummaryLog", main_nf)
        self.assertNotIn("paramsHelp", main_nf)
        self.assertIn("splitCsv(header: true)", main_nf)
        self.assertIn("fromPath(params.input, checkIfExists: true)", main_nf)
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
        self.assertIn("validation[[:space:]]*\\{", ci)
        self.assertIn("nf-(schema|validation)", ci)
        self.assertIn("check_s3_input_scheme.nf", ci)
        self.assertIn("NXF_SYNTAX_PARSER=v2", ci)
        self.assertIn("nextflow config -flat", ci)
        self.assertIn("max_cpus              = 16", config)
        self.assertIn("max_memory            = '64.GB'", config)
        self.assertIn("max_time              = '24.h'", config)
        self.assertIn("resourceLimits", config)
        self.assertIn("process.beforeScript = ''", config)
        test_config = (ROOT / "conf" / "test.config").read_text()
        self.assertIn("tests/fixtures/samplesheet.csv", test_config)
        self.assertIn("bwa_algorithm       = 'is'", test_config)
        self.assertNotIn("s3://codonyat", test_config)
        self.assertIn("workflow.stubRun", test_config)
        process_block = test_config.split("process {", 1)[1]
        self.assertNotIn("docker.enabled", process_block)
        self.assertIn("withLabel: process_index", test_config)
        self.assertIn("withName: BOWTIE2_BUILD", test_config)
        self.assertIn("withName: 'TTF_INDEX:BOWTIE2_BUILD'", test_config)
        self.assertIn("withName: BWA_INDEX", test_config)
        self.assertIn("withName: 'TTF_INDEX:BWA_INDEX'", test_config)
        self.assertIn("max_cpus            = 2", test_config)
        self.assertIn("max_memory          = '4.GB'", test_config)

    def test_s3_input_is_not_rewritten_to_local_path(self) -> None:
        main = (ROOT / "main.nf").read_text()
        workflow = main.split("workflow {", 1)[1]
        input_branch = workflow.split("hasValue(params.fasta)", 1)[0]
        self.assertIn("fromPath(params.input, checkIfExists: true)", input_branch)
        self.assertIn("splitCsv(header: true)", input_branch)
        self.assertNotIn("inputSheet = file(params.input)", input_branch)
        self.assertNotIn("fromPath(inputSheet.toString()", input_branch)
        self.assertIn("writeShortcutSamplesheet(params.id, params.fasta)", workflow)
        self.assertIn("Provide --input samplesheet CSV or both --fasta and --id", workflow)
        check = (ROOT / "tests" / "check_s3_input_scheme.nf").read_text()
        self.assertIn("s3://codonyat/results/team/job/_input/samplesheet.csv", check)
        self.assertIn("fromPath(params.input, checkIfExists: true)", check)
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
        self.assertIn("check_s3_input_scheme.nf", ci)
        self.assertIn("s3:// --input must not be rewritten to a local path", ci)

    def test_modules_handle_bt2_and_bt2l(self) -> None:
        bowtie2 = (ROOT / "modules" / "nf-core" / "bowtie2" / "build" / "main.nf").read_text()
        self.assertIn("--threads $task.cpus", bowtie2)
        self.assertIn("bt2l", bowtie2)
        self.assertIn("large-index", bowtie2)
        self.assertIn("label 'process_index'", bowtie2)
        self.assertNotIn("label 'process_high'", bowtie2)
        manifest = (ROOT / "modules" / "local" / "index_manifest" / "main.nf").read_text()
        self.assertIn("biocontainers/python:3.9--1", manifest)
        self.assertNotIn("python:3.11-slim", manifest)
        bwa = (ROOT / "modules" / "nf-core" / "bwa" / "index" / "main.nf").read_text()
        self.assertIn("label 'process_index'", bwa)
        self.assertNotIn("label 'process_high'", bwa)
        self.assertIn("biocontainers/bwa:0.7.18--he4a0461_1", bwa)
        self.assertNotIn("he4a10cd", bwa)
        modules_config = (ROOT / "conf" / "modules.config").read_text()
        self.assertIn("params.bowtie2_large_index", modules_config)
        self.assertIn("-a ${params.bwa_algorithm}", modules_config)
        self.assertIn("-b ${block}", modules_config)
        base = (ROOT / "conf" / "base.config").read_text()
        high = base.split("withLabel: process_high")[1].split("withLabel: process_index")[0]
        self.assertIn("cpus   = 8", high)
        self.assertIn("32.GB", high)
        self.assertIn("12.h", high)
        index_label = base.split("withLabel: process_index")[1].split("withName:")[0]
        self.assertIn("cpus   = 16", index_label)
        self.assertIn("64.GB", index_label)
        self.assertIn("24.h", index_label)
        self.assertIn("withName: BOWTIE2_BUILD", base)
        self.assertIn("withName: 'TTF_INDEX:BOWTIE2_BUILD'", base)
        self.assertIn("withName: BWA_INDEX", base)
        self.assertIn("withName: 'TTF_INDEX:BWA_INDEX'", base)
        self.assertNotIn("BOWTIE2_BUILD|", base)
        self.assertNotIn("BWA_INDEX|", base)
        bowtie2_block = modules_config.split("withName: BOWTIE2_BUILD")[1].split("withName:")[0]
        self.assertIn("cpus   = 16", bowtie2_block)
        self.assertIn("64.GB", bowtie2_block)
        self.assertIn("24.h", bowtie2_block)
        bwa_block = modules_config.split("withName: BWA_INDEX")[1].split("withName:")[0]
        self.assertIn("cpus   = 16", bwa_block)
        self.assertIn("64.GB", bwa_block)
        self.assertIn("24.h", bwa_block)
        self.assertIn("task.memory", modules_config)
        self.assertIn("task.memory.toGiga()", modules_config)


if __name__ == "__main__":
    os.chdir(ROOT)
    unittest.main(verbosity=2)
