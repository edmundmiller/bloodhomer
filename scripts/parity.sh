#!/bin/bash
# parity.sh [case ...]: replay golden/ with bloodhomer and compare every stdout, stderr,
# exit status, output file and file list with HOMER's. No Docker needed.
# Env: BLOODHOMER  binary to test (default: build one into a temp dir)
#      FIXTURES    what scripts/fetch-fixtures.sh downloaded (default .fixtures/)
# Masks (golden/README.md): random track `color=R,G,B`; HOMER's usage and genome-list
# text; Perl's "isn't numeric" warnings. Under an emulator that rewrites argv[0] to the full
# path (Rosetta's binfmt_misc), also the temp directory HOMER's `cmd=` lines then carry.
set -uo pipefail
pkg=$(cd "$(dirname "$0")/.." && pwd)
golden=$pkg/golden
fixtures=${FIXTURES:-$pkg/.fixtures}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bloodhomer-parity.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
bin=${BLOODHOMER:-}
if [ -z "$bin" ]; then
  bin=$tmp/bloodhomer
  (cd "$pkg" && blood build bloodhomer.main -o "$bin" >&2) || exit 2
fi
bin=$(cd "$(dirname "$bin")" && pwd)/$(basename "$bin")
mkdir "$tmp/tools"
for t in makeTagDirectory makeUCSCfile findPeaks pos2bed.pl; do ln -s "$bin" "$tmp/tools/$t"; done

if command -v sha256sum >/dev/null; then sha() { sha256sum < "$1" | cut -d' ' -f1; }
else sha() { shasum -a 256 < "$1" | cut -d' ' -f1; }; fi

fail=0
report() { # report <ok:0|1> <label>
  if [ "$1" -eq 0 ]; then echo "PASS $2"; else echo "FAIL $2"; fail=$((fail + 1)); fi
}
# Probe with `cat`, not the binary under test, so this can never hide a bloodhomer bug.
ln -s "$(command -v cat)" "$tmp/tools/argv0probe"
argv0=$(PATH="$tmp/tools:$PATH" argv0probe /proc/self/cmdline 2>/dev/null | tr '\0' '\n' | head -1)
rm "$tmp/tools/argv0probe"
if [ "$argv0" = "$tmp/tools/argv0probe" ]; then
  echo "NOTE emulator rewrites argv[0]; masking $tmp/tools/ in outputs"
  plain() { sed "s|$tmp/tools/||g"; }
else
  plain() { cat; }
fi
mask_color() { sed -E 's/color=[0-9]+,[0-9]+,[0-9]+/color=X/'; }
mask_usage() { awk '/^\tUsage:|Available Genomes:/ { exit } /^Argument .* isn.t numeric/ { next } { print }'; }

cases=("$@")
if [ ${#cases[@]} -eq 0 ]; then
  for d in "$golden"/*/; do d=$(basename "$d"); [ "$d" = inputs ] || cases+=("$d"); done
fi

for c in "${cases[@]}"; do
  work=$tmp/work/$c
  mkdir -p "$work"
  missing=0
  while IFS=$'\t' read -r target source sum; do
    mkdir -p "$(dirname "$work/$target")"
    case $source in
      fetched/*) src=$fixtures/${source#fetched/}; how="ln -s" ;;
      *) src=$golden/$source; how=cp ;;
    esac
    if [ ! -f "$src" ] || [ "$(sha "$src")" != "$sum" ]; then
      echo "FAIL $c input $source is missing or changed (run scripts/fetch-fixtures.sh)"
      missing=1
      continue
    fi
    $how "$src" "$work/$target"
  done < "$golden/$c/inputs.tsv"
  if [ $missing -ne 0 ]; then fail=$((fail + 1)); continue; fi

  for step in "$golden/$c"/steps/*/; do
    step=${step%/}
    s=$c/$(basename "$step")
    argv=()
    while IFS= read -r a; do argv+=("$a"); done < "$step/argv"
    (cd "$work" && PATH="$tmp/tools:/usr/bin:/bin" "${argv[@]}") > "$tmp/stdout" 2> "$tmp/stderr"
    status=$?
    # exit.bloodhomer: a deliberate divergence from HOMER's status (PORTMAP.md, Limits).
    want=$step/exit
    [ -f "$step/exit.bloodhomer" ] && want=$step/exit.bloodhomer
    [ "$status" = "$(cat "$want")" ]; report $? "$s exit=$status"
    cmp -s <(plain < "$tmp/stdout") "$step/stdout"; report $? "$s stdout"
    cmp -s <(plain < "$tmp/stderr" | mask_usage) <(mask_usage < "$step/stderr"); report $? "$s stderr"
    if [ -d "$step/files" ]; then
      while IFS= read -r f; do
        rel=${f#"$step/files/"}
        case $rel in
          *.gz.content)
            out=${rel%.content}
            cmp -s <(gzip -dc "$work/$out" 2>/dev/null | plain | mask_color) <(mask_color < "$f"); report $? "$s $out" ;;
          *) cmp -s <(plain < "$work/$rel") "$f"; report $? "$s $rel" ;;
        esac
      done < <(find "$step/files" -type f | LC_ALL=C sort)
    fi
    cmp -s <(cd "$work" && find . \( -type f -o -type l \) | sed 's|^\./||' | LC_ALL=C sort) "$step/tree"
    report $? "$s file-list"
  done
done
echo "$fail failure(s)"
[ $fail -eq 0 ]
