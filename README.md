# bloodhomer

A [Blood](https://github.com/anomalyco/blood) port of the HOMER 4.11.1 GRO-seq transcript
steps that [nf-core/nascent](https://github.com/nf-core/nascent) runs. One binary, a drop-in
for these command lines:

```
makeTagDirectory <tagdir> -genome <fasta> -checkGC <bam> [<bam> ...]
makeUCSCfile <tagdir> -o <out.bedGraph> -strand separate
findPeaks <tagdir> -style groseq -o <peaks.txt> [-uniqmap <dir>]
pos2bed.pl <peaks.txt>
```

Everything else in HOMER (other styles, `-res`, `-gtf`, input controls, bigWig, ...) is **not
ported**. Unported options and modes exit 1.

## Install

After the first release:

- Bioconda (once the recipe is accepted): `conda install -c conda-forge -c bioconda bloodhomer`
- Release tarballs for linux-x86_64, linux-arm64 and macos-arm64 (macOS 15 or later), with
  `SHA256SUMS`.

The Linux tarballs need glibc 2.34 or later (the bioconda package needs 2.17). The linux-x86_64
builds need an x86-64-v3 CPU (AVX2; Intel Haswell or AMD Excavator and later).

## Usage

The program picks the tool from the name it is run as. Release tarballs and the bioconda
package ship `makeTagDirectory`, `makeUCSCfile`, `findPeaks` and `pos2bed.pl` as symlinks to
`bloodhomer`, so the HOMER command lines work unchanged. These names collide with HOMER's, so
don't install both in one environment. The tool can also be the first argument:

```
bloodhomer findPeaks <tagdir> -style groseq -o out.peaks.txt
```

`bloodhomer --version` prints `bloodhomer <version> (HOMER 4.11.1)`: this project's version,
then the HOMER release it reproduces. The HOMER names have no `--version`, as in HOMER.

## Parity

For the ported command lines, output files, stdout, stderr and exit status match HOMER 4.11.1
byte for byte on the cases in [`golden/`](golden/README.md), recorded from the HOMER container
nf-core/nascent pins. Masked: the random bedGraph track colour, HOMER's usage text and Perl's
`isn't numeric` warnings. Exit statuses differ on purpose where HOMER exits 0 after failing.

```
scripts/fetch-fixtures.sh   # two large inputs from nf-core/test-datasets
scripts/parity.sh           # replay every case; no HOMER or container needed
```

## Limits

Input is BAM and `-genome` is a single FASTA file. See [PORTMAP.md](PORTMAP.md#limits) for the
full list, including every exit status that differs and the HOMER quirks that are kept.

## Development

With Blood 0.0.19 (`scripts/install-blood.sh <dir>`) and clang 16+: `scripts/ci.sh`.
On a Mac, `scripts/build-linux.sh arm64` runs the same for Linux in Apple `container`; `amd64`
compiles and parity-tests the x86-64 build there.

The bioconda recipe ([`recipe/`](recipe/)) builds from `scripts/package-source.sh`'s archive:
the source plus the LLVM IR Blood emits per platform, compiled with conda's clang.

## Credits and license

The behaviour, algorithms and messages are those of [HOMER](http://homer.ucsd.edu/homer/) by
Christopher Benner and colleagues. If you use this in published work, cite HOMER:

> Heinz S, Benner C, Spann N, Bertolino E, Lin YC, Laslo P, Cheng JX, Murre C, Singh H,
> Glass CK. Simple combinations of lineage-determining transcription factors prime
> cis-regulatory elements required for macrophage and B cell identities. *Mol Cell.*
> 2010;38(4):576-589. doi:10.1016/j.molcel.2010.05.004

bloodhomer is an independent port, not affiliated with or endorsed by the HOMER authors. BAM
decoding comes from bloodqc, a Blood port of [RustQC](https://github.com/seqeralabs/RustQC).
Licensed GPL-3.0-or-later, as HOMER is ([LICENSE](LICENSE)). Binaries include the Blood
runtime and standard library (MIT, [licenses/blood-LICENSE](licenses/blood-LICENSE)).
