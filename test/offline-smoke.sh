#!/bin/sh
# Run original-source acceptance using a fresh network namespace per command.
set -eu
cd "$(dirname "$0")/.."
umask 077
mkdir -p evidence
offline() {
  bwrap --unshare-net --ro-bind / / --dev /dev --proc /proc \
    strace -f -qq -e trace=network -o /dev/stderr env LAL2_MODEL=/nonexistent/model.gguf "$@"
}
offline ./lal2 research --sources --title 'Rain gauge' > evidence/title-warm.json 2> evidence/title-warm-network.log
offline ./lal2 research --sources 'instrument measures precipitation rainfall' > evidence/fulltext-warm.json 2> evidence/fulltext-warm-network.log
offline env LAL2_ARCHIVE=/nonexistent/lal2.zim LAL2_MODEL=/nonexistent/model.gguf \
  ./lal2 research --sources 'recover damaged files' > evidence/missing-archive.json 2> evidence/missing-archive-network.log
wiki=$(node -e 'const x=require("./evidence/title-warm.json");const r=x.wikipedia.find(x=>x.title==="Rain gauge");if(!r)process.exit(1);console.log(r.locator)')
manual=$(node -e 'const x=require("./evidence/missing-archive.json");const r=x.manuals.find(x=>x.title==="bzip2 and libbzip2");if(!r||!x.warnings.length)process.exit(1);console.log(r.locator)')
other=$(node -e 'const x=require("./evidence/fulltext-warm.json");const r=x.wikipedia.find(x=>x.title!=="Rain gauge");if(!r)process.exit(1);console.log(r.locator)')
offline ./lal2 open "$other" > evidence/fulltext-open.txt 2> evidence/fulltext-open-network.log
offline ./lal2 open "$wiki" > evidence/wiki-open.txt 2> evidence/wiki-open-network.log
offline ./lal2 open "$manual" > evidence/manual-open.txt 2> evidence/manual-open-network.log
node -e 'const x=require("./evidence/fulltext-warm.json");if(!x.wikipedia.some(x=>x.title==="Rain gauge"))process.exit(1)'
grep -q 'measure the amount of liquid precipitation' evidence/wiki-open.txt
grep -q 'bzip2recover' evidence/manual-open.txt
if grep -E 'connect\(.*AF_INET|sendto\(.*AF_INET' evidence/*-network.log; then
  echo "Unexpected IP network activity" >&2
  exit 1
fi
echo 'Offline title search, full-text search, fresh citation opens, and missing archive fallback passed.'
