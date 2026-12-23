#!/usr/bin/env python3
"""Time the four HOMER steps in the current directory: median wall seconds, CPU seconds and
peak RSS over three runs. Runs as-is on the host (bloodhomer symlinks on PATH) and inside
the HOMER container.

usage: bench_steps.py <fasta> <bam> [bam ...]
"""

import os
import statistics
import sys
import time


def run(argv, stdout):
    start = time.monotonic()
    pid = os.fork()
    if pid == 0:
        out = os.open(stdout, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        err = os.open(os.devnull, os.O_WRONLY)
        os.dup2(out, 1)
        os.dup2(err, 2)
        os.execvp(argv[0], argv)
    _, status, usage = os.wait4(pid, 0)
    assert status == 0, (argv, status)
    scale = 1 if sys.platform == "darwin" else 1024
    return time.monotonic() - start, usage.ru_utime + usage.ru_stime, usage.ru_maxrss * scale


genome, bams = sys.argv[1], sys.argv[2:]
for argv, stdout in [
    (["makeTagDirectory", "td", "-genome", genome, "-checkGC", *bams], "mtd.out"),
    (["makeUCSCfile", "td", "-o", "x.bedGraph", "-strand", "separate"], "ucsc.out"),
    (["findPeaks", "td", "-style", "groseq", "-o", "x.peaks.txt"], "fp.out"),
    (["pos2bed.pl", "x.peaks.txt"], "x.bed"),
]:
    runs = [run(argv, stdout) for _ in range(3)]
    wall, cpu, rss = (statistics.median(column) for column in zip(*runs))
    print(f"{argv[0]:18} wall {wall:7.2f} s  cpu {cpu:7.2f} s  rss {rss / 1e6:7.0f} MB", flush=True)
