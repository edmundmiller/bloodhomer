# PORTMAP: HOMER 4.11.1 GRO-seq path → bloodhomer

Source of truth: the container nf-core/nascent pins (`golden/README.md`). Its `cpp/` equals this
repo's except `HomerConfig::homeDirectory` and `Motif2.cpp`, neither reached here.

Status: **done** = ported and covered by `scripts/parity.sh`; **untested** = ported, no golden case
reaches it; **not ported** = unreachable with the arguments nascent passes.

## makeTagDirectory (`cpp/makeTagDirectory.cpp`)

| HOMER | bloodhomer | status |
|---|---|---|
| `main` argument loop, messages | `make_tag_directory.blood` `parse_tag_directory_args` | done: `-genome`, `-checkGC`, BAM files; other HOMER options fail with status 1 |
| `HomerConfig::getGenomeDirectory` | same (FASTA file; trailing `r` dropped; missing path read as an empty directory) | done; a real genome directory is rejected |
| `TagLibrary::makeDirectory` | `remove_tag_files` | done |
| `unzipFileIfNeeded` (`samtools view -h`) | `bam_adapter.blood` `read_bam_tags` over `bloodqc_bam/` | done |
| `TagLibrary::readAlignment` (FORMAT_SAM, MODE_UNIQUE, mapq 10) | `homer_record_tag` | done |
| `getRightCoordFromCIGAR` | `HomerCigar` | done |
| `addAlignedTag`, `ChrTags::printAlignedTag` (only visible when no tag survives) | `add_record`, `TagParse.raw` | done |
| `optimizeTagFiles`, `ChrTags::optimizeTags`, `cmpTags`, `Tag::print` | `tags.blood` `optimize_chrom`, `merge_tags`, `push_tag_line` | done |
| `getTagLengthDistribution` | `tag_length_distribution` | done |
| `getTagCountDistribution` | `tag_count_distribution` | done |
| `autoCorrelateTags` (and QC guess) | `tag_autocorrelation.blood` | done, including the 1e9 pair cap |
| `checkTagSeqBias`, `loadSequence`, `getSequence`, `revopp` | `gc_bias.blood`, `genome_fasta.blood` | done; `revopp` of numeric tracks not ported |
| `NucleotideFreq::{addSequence,addChr,print,printGC}` | `gc_bias.blood` `NucleotideFreq` | done |
| `printTagInfo`, `chrcmp` | `tag_info_text`, `chrom_order.blood` | done |
| PE joining, `-tbp`, GC/length/oligo normalisation, spikes, restriction sites, other formats | — | not ported |

## makeUCSCfile (`cpp/makeUCSCfile.cpp`)

| HOMER | bloodhomer | status |
|---|---|---|
| `readTagDirectory`, `readTagInfo`, `ChrTags::readTagFile` | `tag_directory.blood`, `tags.blood` `read_tag_file` | done |
| `makeName` | `homer_directory_name` | done |
| `printBedGraph` (track lines, `strcmp` chromosome order) | `make_ucsc_file` | done |
| `getCoverageTags` | `coverage_steps` | done |
| `ChrTags::printBedGraph`, resolution 1 | `print_chrom_bedgraph` | done; the `reductionRatio < 1` branch (> 8e8 positions) is untested |
| input control, uniqmap, bigWig, circos, `-res`, other styles | — | not ported |

## findPeaks `-style groseq` (`cpp/findPeaks.cpp`)

| HOMER | bloodhomer | status |
|---|---|---|
| `main` groseq defaults, `-o`, `-uniqmap` | `find_peaks` | done; `-o auto` not ported |
| `findGroSeqTranscripts` (PeakFinder, TagLibrary) | `find_peaks` | done |
| `getGroSeqThreshold` | — | not reached (threshold is 25) |
| `ChrTags::findGroSeqTranscripts` | `chrom_transcripts` | done |
| `trimGroSeqTranscript` | `trim_transcript` | done |
| `buildProfile` | `strand_profile` | done |
| `UniqMapChrs::{loadData,getChr,buildUniqMapProfile,adjustProfile}` | `uniqmap.blood` | done |
| `checkForOutOfBoundsCoordinates` | end of `find_peaks` | done |
| `PeakLibrary::addPeak` (hash order), `sortPeakNames`, `Peak::print` | `transcript_print_order`, `push_transcript_row`, `homer_hash` | done |
| `printGroSeq` | `push_groseq_header` | done |
| input control, `-gtf`, other styles | — | not ported |

## pos2bed.pl

`pos2bed.blood`, including Perl's string-to-number and `%.15g` rules: done. Options not ported.

## Kept HOMER behavior that looks wrong

- Soft and hard clips move the recorded 5' end; `X` splits an alignment where `=` does not.
- Tags merge only at equal length, ordered by the length as a signed 8-bit value.
- A genome name ending in `r` loses it; a missing genome path yields all-zero GC tables, exit 0.
- No reads after filtering: exit 0, leaving unsorted `*.tags.tsv` and no `tagInfo.txt`.
- nf-core/nascent's `-uniqmap` directory holds its files one level down, so HOMER finds none,
  treats every base as unmappable and reports no transcripts.
- The bedGraph track colour is random (`srand(time)`).

## Deliberate differences

- Options HOMER accepts that are not ported exit 1 (HOMER-unknown options exit 0, as HOMER does).
- Usage text is abbreviated; Perl's `isn't numeric` warnings are not printed.
- BAM only; SAM lines over 100,000 bytes (HOMER splits them) are not emulated.
- One-past-the-end profile reads are zero (HOMER reads the allocator's padding there).
- `bloodqc_bam/` is copied verbatim from `~/src/seqera/bloodqc` (Blood path dependencies must be
  workspace members); `bam_adapter.blood` is its only user.
