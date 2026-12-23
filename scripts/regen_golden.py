#!/usr/bin/env python3
"""Regenerate golden/ from the HOMER container nf-core/nascent pins (needs Docker and samtools).

usage: regen_golden.py [case ...]     # default: every case

Inputs derived from the d0-data fixtures and the synthetic quirk inputs are written to
golden/inputs/ (deterministic: fixed seeds); larger inputs are referenced by their path under
fetched/ (see fetch-fixtures.sh) and pinned by sha256. parity.sh replays the cases without
Docker. Maintainer script: it reads nf-core/nascent test outputs under DATA.
"""

import gzip
import hashlib
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

IMAGE = (
    "community.wave.seqera.io/library/bioconductor-deseq2_bioconductor-edger_homer_samtools_pruned"
    "@sha256:d5f4ac388db451cbd05d75b81f73771ca89ec174b11ce54142a46ac5962d7851"
)
PACKAGE = Path(__file__).resolve().parent.parent
GOLDEN = PACKAGE / "golden"
INPUTS = GOLDEN / "inputs"
DATA = Path.home() / "data/nascent-blood"
FIXTURES = DATA / "fixtures"
SCRATCH = DATA / "homer-port/golden-scratch"
LIMIT = 5 * 1000 * 1000
# Cases whose files of one kind are listed in `tree` but not stored.
UNRECORDED = {"chrom-count": ".tags.tsv"}
# Steps where bloodhomer deliberately exits differently (PORTMAP.md, Limits).
BLOODHOMER_EXIT = {("uniqmap-mismatch", "3-findPeaks"): 1, ("uniqmap-mismatch", "4-findPeaks-short"): 1}

CHR21 = FIXTURES / "genome/GRCh38_chr21.fa"
UNIQMAP = FIXTURES / "uniqmap/uniqmap.GRCh38_chr21.50nt"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def samtools(*args, **kw):
    subprocess.run(["samtools", *args], check=True, **kw)


def write_bam(path, chroms, records, header_extra=()):
    """records: (name, flag, chrom, pos, mapq, cigar, seq) in the order HOMER will read them."""
    lines = ["@HD\tVN:1.6\tSO:coordinate"]
    lines += [f"@SQ\tSN:{n}\tLN:{length}" for n, length in chroms]
    lines += list(header_extra)
    for name, flag, chrom, pos, mapq, cigar, seq in records:
        qual = "*" if seq == "*" else "I" * len(seq)
        lines.append(f"{name}\t{flag}\t{chrom}\t{pos}\t{mapq}\t{cigar}\t*\t0\t0\t{seq}\t{qual}")
    samtools("view", "-b", "--no-PG", "-o", str(path), "-", input=("\n".join(lines) + "\n").encode())


def query_length(cigar):
    total, n = 0, ""
    for c in cigar:
        if c.isdigit():
            n += c
        else:
            if c in "MIS=X":
                total += int(n)
            n = ""
    return total


def bases(rng, n, gc=0.45):
    return "".join(rng.choices("ACGT", weights=[1 - gc, gc, gc, 1 - gc], k=n))


def write_fasta(path, records, width=60, newline="\n"):
    with open(path, "w", newline="") as f:
        for header, seq in records:
            f.write(f">{header}{newline}")
            for i in range(0, len(seq), width):
                f.write(seq[i : i + width] + newline)


# ---------------------------------------------------------------- synthetic inputs


def build_records():
    """CIGAR, flag, MAPQ and tag-merging rules, one read per rule."""
    rng = random.Random(11)
    chroms = [("chr1", 6000), ("chr2", 3000)]
    write_fasta(INPUTS / "records.fa", [(n, bases(rng, length)) for n, length in chroms])
    recs = []

    def add(name, flag, pos, cigar, mapq=60, chrom="chr1", seq=None):
        seq = bases(rng, query_length(cigar)) if seq is None and cigar != "*" else (seq or "ACGT")
        recs.append((name, flag, chrom, pos, mapq, cigar, seq))

    for strand, base in ((0, 500), (16, 2500)):
        for i, cigar in enumerate(
            ["50M", "5S45M", "45M5S", "3S40M7S", "5H45M", "45M5H", "10M100N40M", "10M2I38M",
             "10M3D40M", "20=1X29=", "10M1X39M", "5M2D5M30N20M3D10M5S", "50S", "10I40M", "25M25X"]
        ):
            add(f"cigar{strand}_{i}", strand, base + i * 100, cigar)
    add("clip_at_start", 0, 3, "10S40M")
    add("rev_clip_at_start", 16, 2, "30S20M")
    add("mapq9", 0, 1800, "50M", mapq=9)
    add("mapq10", 0, 1810, "50M", mapq=10)
    add("mapq255", 0, 1820, "50M", mapq=255)
    add("secondary", 256, 1830, "50M")
    add("supplementary", 2048, 1840, "50M")
    add("duplicate", 1024, 1850, "50M")
    add("qcfail", 512, 1860, "50M")
    add("paired_first", 1 | 64, 1870, "50M")
    add("paired_second", 1 | 128 | 16, 1880, "50M")
    add("unmapped_placed", 4, 1890, "50M")
    add("no_cigar", 0, 1900, "*", seq="ACGT")
    add("no_seq", 0, 1910, "50M", seq="*")
    # Tags sharing a position merge only with equal length, ordered by length as a signed
    # char (150 sorts before 50; 306 and 50 tie).
    for i, length in enumerate([50, 150, 50, 200, 127, 128, 306, 50, 306]):
        add(f"same_pos{i}", 0, 4000, f"{length}M")
        add(f"same_pos_rev{i}", 16, 4400 - length + 1, f"{length}M")
    for i in range(6):
        add(f"merge{i}", 0, 5000, "50M", chrom="chr1")
        add(f"half{i}", 1, 100, "40M", chrom="chr2")
    add("half_more", 1, 100, "40M", chrom="chr2")
    add("near_end", 0, 2990, "10M", chrom="chr2")
    add("near_end_rev", 16, 2960, "41M", chrom="chr2")
    write_bam(INPUTS / "records.bam", chroms, recs)


def build_chrom_order():
    names = ["chr1", "chr10", "chr2", "chr22", "chrX", "chrY", "chrM", "chrMT", "chrUn", "chr1_random",
             "chr2L", "chr2R", "chrIV", "chr101", "chr01", "scaffold_9", "KI270442.1", "genome", "null",
             "GL000220.1", "Zebra", "chr", "chr3_alt"]
    rng = random.Random(12)
    chroms = [(n, 2000) for n in names]
    write_fasta(INPUTS / "chrom-order.fa", [(n, bases(rng, length)) for n, length in chroms])
    recs = []
    for n, _ in chroms:
        for i in range(30):
            strand = 16 if i % 2 else 0
            recs.append((f"{n}_{i}", strand, n, 1 + rng.randrange(1800), 60, "50M", bases(rng, 50)))
    write_bam(INPUTS / "chrom-order.bam", chroms, recs)


def gro_reads(rng, chrom, length, transcripts, background):
    """Reads of transcripts (start, end, strand, depth) plus uniform background."""
    recs = []
    for start, end, strand, depth in transcripts:
        for i in range(int((end - start) * depth)):
            if rng.random() < 0.15:
                p = start + rng.randrange(80) if strand == "+" else end - rng.randrange(80)
            else:
                p = start + rng.randrange(end - start)
            recs.append((strand, p))
    recs += [(rng.choice("+-"), rng.randrange(1, length - 200)) for _ in range(background)]
    out = []
    for i, (strand, p) in enumerate(recs):
        rl = rng.choice([50, 50, 36, 75])
        p = max(1, min(p, length - rl - 1))
        out.append((f"{chrom}_{i}", 16 if strand == "-" else 0, chrom, p, 60, f"{rl}M", "*"))
    return sorted(out, key=lambda r: r[3])


def build_transcripts():
    """Transcripts on both strands, equal-depth ties, short and unmappable chromosomes."""
    rng = random.Random(13)
    chroms = [("chr1", 400000), ("chr2", 250000), ("chr10", 90000), ("chrS", 900), ("chrT", 1500), ("scaffold_9", 30000)]
    seqs = []
    for n, length in chroms:
        seq = []
        while len(seq) < length:
            seq.extend(bases(rng, rng.randrange(200, 2000), rng.choice([0.3, 0.45, 0.6])))
        seqs.append((n, "".join(seq[:length])))
    write_fasta(INPUTS / "transcripts.fa", seqs)
    plan = {
        "chr1": [(5000, 45000, "+", 0.08), (60000, 61000, "+", 0.5), (80000, 140000, "-", 0.03),
                 (150000, 150800, "-", 0.4), (170000, 230000, "+", 0.02), (231000, 250000, "+", 0.3),
                 (260000, 262000, "-", 1.0), (262500, 300000, "-", 0.05), (320000, 399700, "+", 0.1)],
        "chr2": [(100, 20000, "-", 0.1), (100, 20000, "+", 0.1), (50000, 90000, "+", 0.15),
                 (120000, 249800, "-", 0.04)],
        "chr10": [(1200, 30000, "+", 0.06), (40000, 70000, "-", 0.06)],
        "chrS": [(10, 850, "+", 0.6), (10, 850, "-", 0.6)],
        "chrT": [(100, 1400, "-", 0.5), (10, 700, "+", 0.6)],
        "scaffold_9": [(2000, 25000, "-", 0.08)],
    }
    recs = []
    for n, length in chroms:
        recs += gro_reads(rng, n, length, plan[n], length // 700)
    records = [r if r[6] != "*" else r[:6] + ("A" * query_length(r[5]),) for r in recs]
    write_bam(INPUTS / "transcripts.bam", chroms, records)
    # Unique-mappability bitmaps named per chromosome, so HOMER actually reads them.
    (INPUTS / "transcripts-uniqmap").mkdir(exist_ok=True)
    for n, length in chroms:
        if n == "scaffold_9":
            continue
        for strand in "pn":
            bits = bytearray(length // 8 + 1)
            i = 0
            while i < length:
                run = rng.randrange(50, 3000)
                mappable = rng.random() < 0.8
                for j in range(i, min(i + run, length)):
                    if mappable and rng.random() < 0.97:
                        bits[j // 8] |= 1 << (j % 8)
                i += run
            (INPUTS / "transcripts-uniqmap" / f"{n}.{strand}.uniqmap").write_bytes(
                struct.pack("<I", length) + bytes(bits)
            )


def build_ties():
    """Byte-identical transcripts on many chromosomes: equal depth, so print order is chrom then start."""
    rng = random.Random(16)
    names = ["chr1", "chr2", "chr10", "chrX", "scaffold_9", "KI270442.1", "chrM"]
    chroms = [(n, 60000) for n in names]
    write_fasta(INPUTS / "ties.fa", [(n, bases(rng, length)) for n, length in chroms])
    template = gro_reads(random.Random(17), "c", 60000, [(3000, 20000, "+", 0.1), (25000, 50000, "-", 0.1),
                                                           (52000, 55000, "+", 0.1)], 20)
    recs = []
    for n, _ in chroms:
        recs += [(f"{n}_{i}", r[1], n, r[3], r[4], r[5], "A" * query_length(r[5])) for i, r in enumerate(template)]
    write_bam(INPUTS / "ties.bam", chroms, recs)


def build_strand_rna():
    """One-strand reads piled on the same positions: HOMER guesses strand-specific RNA (fragment 75)."""
    rng = random.Random(14)
    chroms = [("chr1", 30000)]
    write_fasta(INPUTS / "strand-rna.fa", [("chr1", bases(rng, 30000))])
    recs = [(f"r{i}", 0, "chr1", 1000 + (i // 20) * 3, 60, "50M", bases(rng, 50)) for i in range(4000)]
    write_bam(INPUTS / "strand-rna.bam", chroms, recs)


def build_pair_cap():
    """Over 1e9 tag pairs within 2 kb: HOMER stops autocorrelating after the tag that passes it."""
    rng = random.Random(18)
    chroms = [("chr1", 8000), ("chr2", 8000)]
    write_fasta(INPUTS / "pair-cap.fa", [(n, bases(rng, length)) for n, length in chroms])
    recs = []
    # Distinct lengths stay distinct tags: 52,000 of them inside one 2 kb window.
    for pos in range(2000):
        for strand in (0, 16):
            for extra in range(13):
                length = 20 + extra
                start = 2000 + pos if strand == 0 else 2000 + pos - length + 1
                recs.append((f"c{pos}_{strand}_{extra}", strand, "chr1", start, 60, f"{length}M", "*"))
    recs += [(f"d{i}", 0, "chr2", 100 + i * 7, 60, "30M", "*") for i in range(500)]
    records = [r[:6] + ("A" * query_length(r[5]),) for r in recs]
    write_bam(INPUTS / "pair-cap.bam", chroms, records)


def build_genome_edges():
    """Lower case, N and IUPAC bases, a header description, a chromosome missing from the FASTA."""
    rng = random.Random(15)
    s1 = list(bases(rng, 4000))
    s1[500:900] = [c.lower() for c in s1[500:900]]
    s1[1000:1100] = "N" * 100
    s1[1200:1230] = "RYSWKMBDHVryswkmbdhvnUuXx-.*"[:28] + "AC"
    s1[1300:1310] = "n" * 10
    s2 = bases(rng, 700)
    write_fasta(INPUTS / "edges.fa", [("chr1 description here", "".join(s1)), ("chr2\ttab", s2),
                                      ("empty", ""), ("chr1", "")], width=50)
    write_fasta(INPUTS / "edges-crlf.fa", [("chr1", "".join(s1)), ("chr2", s2)], width=50, newline="\r\n")
    chroms = [("chr1", 4000), ("chr2", 700), ("chr9", 1000)]
    recs = []
    for n, length in chroms:
        for i in range(400):
            strand = 16 if rng.random() < 0.5 else 0
            recs.append((f"{n}_{i}", strand, n, 1 + rng.randrange(length - 40), 60, "36M", bases(rng, 36)))
    write_bam(INPUTS / "edges.bam", chroms, recs)


def build_pos2bed():
    rows = [
        "# a comment\twith tab",
        "#another\r",
        "id1\tchr1\t100\t200\t+\t5.5\t10.000",
        "id2\tchr1\t100\t200\t-\t5\t10.000",
        "id3\tchr1\t1\t200\t1\t1e5",
        "id4\tchr1\t0\t-5\t0\t+",
        "id5\tchr1\t-10\t-20\t-\t-3",
        "id6\tchr1\tstart\t200\t+\t3",
        "id7\tchr1\t\t200\t+\t3",
        "id8\tchr1\t10\t20",
        "id9\tchr1\t10\t20\t\t\t",
        "id10\tchr1\t10\t20\t+",
        "id11\tchr1\t10\t20\t+\t\t7",
        "id12\tchr1\t2.5\t020\t2\t007",
        "id13\tchr1\t-.5e3\t20\t-1\t1e400",
        "id14\tchr1\t.\t20\t+\tee",
        "id15\tchr1\t1e20\t2e20\t+\t123456789012345678",
        "id16\tchr1\t100.000001\t200abc\t+\t+-",
        "id17\tchr1\t7\t9\t+\t3e-2\r",
        "",
        "id18\tchr1\t12\t30\t+\t25.0\textra\tmore",
    ]
    (INPUTS / "pos2bed.peaks.txt").write_bytes(("\n".join(rows) + "\n").encode())


def build_chrom_count():
    """1,001 chromosomes: one BAM with reads on 1,000 of them, one that adds the last."""
    rng = random.Random(16)
    chroms = [(f"c{i}", 100) for i in range(1001)]
    write_fasta(INPUTS / "chrom-count.fa", [(n, bases(rng, length)) for n, length in chroms])
    reads = [(f"r{i}", 0, n, 10, 60, "30M", "*") for i, (n, _) in enumerate(chroms)]
    write_bam(INPUTS / "chrom-count-1000.bam", chroms, reads[:1000])
    write_bam(INPUTS / "chrom-count-last.bam", chroms, reads[1000:])


def build_uniqmap_mismatch():
    """Strand files that disagree on their bit count, whole and truncated headers."""
    for directory, chrom, plus, minus in (
            ("um", "chr2", struct.pack("<I", 16) + bytes(3), struct.pack("<I", 32) + bytes(5)),
            ("um-short", "chr1", b"\x05\x01", b"")):
        d = INPUTS / "uniqmap-mismatch" / directory
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{chrom}.p.uniqmap").write_bytes(plus)
        (d / f"{chrom}.n.uniqmap").write_bytes(minus)


# Tag files borrowed from another case, with `Unique Positions` raised until the
# bedGraph passes HOMER's size limit: reduction = 1e10 / 2 / 6.1 / positions.
REDUCTION = {"half": ("cd4", "cd4_tagdir", 1_600_000_000), "deep": ("transcripts", "s_tagdir", 40_000_000_000)}


def tag_files(case, tagdir):
    source = GOLDEN / case / "steps/1-makeTagDirectory/files" / tagdir
    return sorted(source.glob("*.tags.tsv"))


def build_reduction():
    for label, (case, tagdir, positions) in REDUCTION.items():
        total = sum(float(line.split("\t")[4]) for p in tag_files(case, tagdir) for line in p.read_text().splitlines())
        (INPUTS / f"reduction-{label}.tagInfo.txt").write_text(
            f"name\tUnique Positions\tTotal Tags\ngenome\t{positions}\t{total:.1f}\nfragmentLengthEstimate=150\t\t\n")


def build_fixture_inputs():
    order = {}
    for group in ("cd4", "jurkat"):
        d = FIXTURES / "bams/homer" / group
        order[group] = d.joinpath("order.txt").read_text().split()
        for name in order[group]:
            shutil.copyfile(d / name, INPUTS / name)
    rep1 = str(FIXTURES / "bams/homer/cd4/cd4_REP1.sorted.bam")
    samtools("view", "-b", "--no-PG", "-s", "42.1", "-o", str(INPUTS / "cd4_REP1.sub10.bam"), rep1)
    samtools("view", "-b", "--no-PG", "-f", "16", "-o", str(INPUTS / "cd4_REP1.reverse.bam"), rep1)
    samtools("view", "-b", "--no-PG", "-q", "61", "-o", str(INPUTS / "cd4_REP1.empty.bam"), rep1)
    return order


# ---------------------------------------------------------------- cases


def pipeline(sample, genome, bams, extra=()):
    steps = [
        ("1-makeTagDirectory", ["makeTagDirectory", f"{sample}_tagdir", "-genome", genome, "-checkGC", *bams]),
        ("2-makeUCSCfile", ["makeUCSCfile", f"{sample}_tagdir", "-o", f"{sample}.bedGraph", "-strand", "separate"]),
        ("3-findPeaks", ["findPeaks", f"{sample}_tagdir", "-style", "groseq", "-o", f"{sample}.peaks.txt"]),
        ("4-pos2bed", ["pos2bed.pl", f"{sample}.peaks.txt"]),
    ]
    return steps + list(extra)


def with_uniqmap(sample, uniqmap, label):
    out = f"{sample}-{label}.peaks.txt"
    return [
        ("5-findPeaks-uniqmap", ["findPeaks", f"{sample}_tagdir", "-style", "groseq", "-o", out, "-uniqmap", uniqmap]),
        ("6-pos2bed-uniqmap", ["pos2bed.pl", out]),
    ]


def tree_inputs(prefix, root):
    return [(f"{prefix}/{p.relative_to(root)}", p) for p in sorted(root.rglob("*")) if p.is_file()]


def cases(order):
    out = {}
    genome = [("GRCh38_chr21.fa", CHR21)]
    uniq = tree_inputs("uniqmap.GRCh38_chr21.50nt", UNIQMAP)
    for group in ("cd4", "jurkat"):
        bams = order[group]
        out[group] = (
            genome + uniq + [(b, INPUTS / b) for b in bams],
            pipeline(group, "GRCh38_chr21.fa", bams,
                     with_uniqmap(group, "uniqmap.GRCh38_chr21.50nt", "uniqmap.GRCh38_chr21")),
        )
    for case, bam in (("subsample10", "cd4_REP1.sub10.bam"), ("reverse-only", "cd4_REP1.reverse.bam"),
                      ("empty-after-filter", "cd4_REP1.empty.bam")):
        out[case] = (genome + [(bam, INPUTS / bam)], pipeline("s", "GRCh38_chr21.fa", [bam]))

    def synth(stem, bam=None, fa=None):
        bam, fa = bam or f"{stem}.bam", fa or f"{stem}.fa"
        return [(fa, INPUTS / fa), (bam, INPUTS / bam)], pipeline("s", fa, [bam])

    for stem in ("records", "chrom-order", "strand-rna", "ties", "pair-cap"):
        out[stem] = synth(stem)
    files, steps = synth("transcripts")
    out["transcripts"] = (
        files + tree_inputs("um", INPUTS / "transcripts-uniqmap"),
        steps + with_uniqmap("s", "um", "um"),
    )
    out["genome-edges"] = synth("edges")
    out["genome-crlf"] = synth("edges", fa="edges-crlf.fa")
    mtd = lambda genome_arg, *more: ["makeTagDirectory", "s_tagdir", "-genome", genome_arg, "-checkGC", "edges.bam", *more]
    edge_files = [("edges.fa", INPUTS / "edges.fa"), ("edges.bam", INPUTS / "edges.bam")]
    out["genome-missing"] = (edge_files, [("1-makeTagDirectory", mtd("nope.fa"))])
    # A genome name ending in `r` loses it: `edges.far` means `edges.fa`.
    out["genome-r-suffix"] = (edge_files, [("1-makeTagDirectory", mtd("edges.far"))])
    out["unknown-option"] = (edge_files, [("1-makeTagDirectory", mtd("edges.fa", "-bogus"))])
    # A rerun removes the old *.tags.tsv and nothing else.
    out["rerun-tagdir"] = (
        edge_files + [("s_tagdir/chrZ.tags.tsv", INPUTS / "pos2bed.peaks.txt"), ("s_tagdir/keep.txt", INPUTS / "pos2bed.peaks.txt")],
        [("1-makeTagDirectory", mtd("edges.fa"))],
    )
    out["pos2bed-quirks"] = ([("p.peaks.txt", INPUTS / "pos2bed.peaks.txt")], [("4-pos2bed", ["pos2bed.pl", "p.peaks.txt"])])
    # What the later steps read: only tagInfo.txt and *.tags.tsv, taken from the transcripts case.
    source = GOLDEN / "transcripts/steps/1-makeTagDirectory/files/s_tagdir"
    out["tagdir-only"] = (
        lambda: [(f"s_tagdir/{p.name}", p) for p in sorted(source.iterdir())
                 if p.name == "tagInfo.txt" or p.name.endswith(".tags.tsv")],
        pipeline("s", "unused.fa", [])[1:],
    )
    # HOMER warns once it passes 1,000 chromosomes, not at 1,000.
    count = lambda tagdir, *bams: ["makeTagDirectory", tagdir, "-genome", "chrom-count.fa", "-checkGC", *bams]
    out["chrom-count"] = (
        [(n, INPUTS / n) for n in ("chrom-count.fa", "chrom-count-1000.bam", "chrom-count-last.bam")],
        [("1-makeTagDirectory", count("a_tagdir", "chrom-count-1000.bam")),
         ("2-makeTagDirectory", count("b_tagdir", "chrom-count-1000.bam", "chrom-count-last.bam"))],
    )
    find = lambda um, peaks: ["findPeaks", "s_tagdir", "-style", "groseq", "-o", peaks, "-uniqmap", um]
    out["uniqmap-mismatch"] = (
        lambda: out["tagdir-only"][0]() + tree_inputs("um", INPUTS / "uniqmap-mismatch/um")
        + tree_inputs("um-short", INPUTS / "uniqmap-mismatch/um-short"),
        [("3-findPeaks", find("um", "p.txt")), ("4-findPeaks-short", find("um-short", "q.txt"))],
    )
    out["bedgraph-reduction"] = (
        lambda: [row for label, (case, tagdir, _) in REDUCTION.items() for row in
                 [(f"{label}_tagdir/tagInfo.txt", INPUTS / f"reduction-{label}.tagInfo.txt")]
                 + [(f"{label}_tagdir/{p.name}", p) for p in tag_files(case, tagdir)]],
        [(f"{n}-makeUCSCfile-{label}",
          ["makeUCSCfile", f"{label}_tagdir", "-o", f"{label}.bedGraph", "-strand", "separate"])
         for n, label in enumerate(REDUCTION, 1)],
    )
    return out


# ---------------------------------------------------------------- oracle


def snapshot(work):
    return {str(p.relative_to(work)): sha256(p) for p in work.rglob("*") if p.is_file()}


def source_name(path):
    if GOLDEN in path.parents:
        return str(path.relative_to(GOLDEN))
    return "fetched/" + str(path.relative_to(FIXTURES))


def run_case(name, inputs, steps):
    inputs = inputs() if callable(inputs) else inputs
    case = GOLDEN / name
    shutil.rmtree(case, ignore_errors=True)
    case.mkdir(parents=True)
    work = SCRATCH / name
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    rows = []
    for target, source in inputs:
        dest = work / target
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        rows.append(f"{target}\t{source_name(source)}\t{sha256(source)}\n")
    (case / "inputs.tsv").write_text("".join(rows))
    before = snapshot(work)
    for step, argv in steps:
        dest = case / "steps" / step
        dest.mkdir(parents=True)
        (dest / "argv").write_text("".join(a + "\n" for a in argv))
        done = subprocess.run(
            ["docker", "run", "--rm", "--platform", "linux/amd64", "-u", f"{os.getuid()}:{os.getgid()}",
             "-v", f"{work}:{work}", "-w", str(work), IMAGE, *argv],
            capture_output=True,
        )
        (dest / "stdout").write_bytes(done.stdout)
        (dest / "stderr").write_bytes(done.stderr)
        (dest / "exit").write_text(f"{done.returncode}\n")
        if (name, step) in BLOODHOMER_EXIT:
            (dest / "exit.bloodhomer").write_text(f"{BLOODHOMER_EXIT[name, step]}\n")
        after = snapshot(work)
        for rel, digest in sorted(after.items()):
            # Rewritten files count too, even when the bytes did not change.
            written = before.get(rel) != digest or rel.startswith(argv[1] + "/") and argv[0] == "makeTagDirectory"
            if rel.endswith(UNRECORDED.get(name, "\0")):
                continue
            if not written or rel in {t for t, _ in inputs} and before.get(rel) == digest:
                continue
            target = dest / "files" / rel
            data = (work / rel).read_bytes()
            if rel.endswith(".gz"):
                data = gzip.decompress(data)
                target = target.with_name(target.name + ".content")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (dest / "tree").write_text("".join(rel + "\n" for rel in sorted(after)))
        before = after
        print(f"{name} {step}: exit {done.returncode}", flush=True)
    shutil.rmtree(work)


def main():
    INPUTS.mkdir(parents=True, exist_ok=True)
    order = build_fixture_inputs()
    build_records()
    build_chrom_order()
    build_transcripts()
    build_ties()
    build_strand_rna()
    build_pair_cap()
    build_genome_edges()
    build_pos2bed()
    build_chrom_count()
    build_uniqmap_mismatch()
    build_reduction()
    for p in INPUTS.rglob("*"):
        assert not p.is_file() or p.stat().st_size < LIMIT, f"{p} is over 5 MB"
    table = cases(order)
    for name in sys.argv[1:] or table:
        run_case(name, *table[name])


if __name__ == "__main__":
    main()
