# golden: what HOMER 4.11.1 does

Every expected file here was produced by the HOMER container nf-core/nascent pins
(`…bioconductor-deseq2_bioconductor-edger_homer_samtools_pruned@sha256:d5f4ac38…`, conda
homer 4.11-9, code v4.11.1). `scripts/regen_golden.py` rewrites it (Docker);
`scripts/parity.sh` replays it with bloodhomer (no Docker).

## Layout

- `inputs/`: inputs under 5 MB, shared between cases. Larger ones (chr21 FASTA, nascent's
  uniqmap) are listed as `fetched/...`: `scripts/fetch-fixtures.sh` downloads them from
  nf-core/test-datasets and checks their sha256.
- `<case>/inputs.tsv`: path in the work directory, source, sha256.
- `<case>/steps/<n>-<tool>/`: `argv` (one argument per line), `stdout`, `stderr`, `exit`,
  `files/` (every file the step wrote; `x.gz.content` is the decompressed `x.gz`) and `tree`
  (every file in the work directory after the step). Steps run in order in one directory.
  `exit.bloodhomer`, where present, is the status bloodhomer returns instead of HOMER's
  (PORTMAP.md, Limits).

## What each step reads

- `makeTagDirectory`: the BAMs (through `samtools view -h`) and the FASTA.
- `makeUCSCfile`, `findPeaks`: only `<tagdir>/tagInfo.txt` (totals, name, fragment length)
  and `<tagdir>/*.tags.tsv`, plus `<uniqmap>/<chrom>.{p,n}.uniqmap`. Case `tagdir-only`
  runs them with every other tag directory file absent and gets the same transcripts.
- `pos2bed.pl`: the peak file.

## Masks

- bedGraph track lines: `color=R,G,B` is random per run.
- stderr: HOMER's usage and genome listings (from `Usage:` / `Available Genomes:` on) and
  Perl's `Argument ... isn't numeric` warnings.

## Cases

| case | what it pins down |
|---|---|
| `cd4`, `jurkat` | the nascent test profile: all four steps, BAMs in Nextflow's order, then findPeaks with nascent's uniqmap directory (its files are one level down, so none are read) |
| `subsample10` | 10% of one replicate |
| `reverse-only` | only reverse-strand reads |
| `empty-after-filter` | no reads: tag files left behind, later steps quit, pos2bed exits 2 |
| `records` | CIGAR ops, clipping, MAPQ 9/10, flags, `*` sequence, paired weight 0.5, merging by length |
| `chrom-order` | HOMER's `chrcmp` order in tagInfo against byte order in the bedGraph |
| `ties` | identical transcripts on seven chromosomes: equal depth sorts by `chrcmp` |
| `pair-cap` | autocorrelation stops after 1e9 tag pairs, skipping later chromosomes |
| `strand-rna` | the strand-specific RNA-seq guess (fragment length 75) |
| `transcripts` | many transcripts, short chromosomes, and uniqmap files HOMER does read |
| `tagdir-only` | later steps need only tagInfo and tag files |
| `genome-edges` | lower case, N and IUPAC bases, header descriptions, empty records, a chromosome absent from the FASTA |
| `genome-crlf` | a CRLF FASTA keeps `\r` as a base |
| `genome-missing` | a nonexistent `-genome` path is "a directory": zero GC tables, exit 0 |
| `genome-r-suffix` | `edges.far` means `edges.fa` |
| `unknown-option` | exit 0 and nothing written |
| `rerun-tagdir` | a rerun removes stale `*.tags.tsv` only |
| `chrom-count` | the warning past 1,000 chromosomes (not at 1,000). `*.tags.tsv` are listed in `tree` but not stored |
| `uniqmap-mismatch` | strand files that disagree on size, including truncated headers; bloodhomer exits 1 |
| `bedgraph-reduction` | bedGraph thinning past the size limit, triggered by a large `Unique Positions` |
| `pos2bed-quirks` | Perl number formatting, skipped rows, CRLF, strand spellings |
