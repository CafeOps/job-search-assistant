#!/usr/bin/env bash
# The files of a release, from the last commit: the ZIP, its checksum, and the text for the release page. .github/workflows/release.yml runs this.
# Usage: bash tools/make_release.sh <folder for the three files>
set -euo pipefail
OUT="${1:?Which folder?}"
cd "$(dirname "$0")/.."
VERSION="$(cat VERSION)"
PAGE="https://github.com/CafeOps/job-search-assistant"
ZIP="job-search-assistant.zip"          # always this name: the links on the front page lead to it
mkdir -p "$OUT"
TZ=UTC git archive --format=zip --prefix=job-search-assistant-main/ -o "$OUT/$ZIP" HEAD
SUM="$(sha256sum "$OUT/$ZIP" | cut -c1-64)"
printf '%s  %s\n' "$SUM" "$ZIP" > "$OUT/$ZIP.sha256"

# what the changelog says about this version, with links that also work on the release page
NEWS="$(awk -v start="## $VERSION " 'index($0, "## ") == 1 { on = index($0, start) == 1; next } on' CHANGELOG.md | sed -E "s#\]\(([A-Za-z0-9_./-]+)\)#](${PAGE}/blob/v${VERSION}/\1)#g")"
[ -n "$(printf '%s' "$NEWS" | tr -d '[:space:]')" ] || { echo "CHANGELOG.md says nothing about $VERSION." >&2; exit 1; }
cat > "$OUT/notes.md" <<TEXT
$NEWS

**New here?** Download \`$ZIP\` below and follow the [front page]($PAGE#readme) from "unzip it" on.

**You have an older version?** Your answers and lists are in their own folder and stay. Only a very old copy has them inside, in a folder called \`profile\`: copy that one into the new version before you delete the old one.

**Is your download the real one?** GitHub built this ZIP from the code of the tag \`v$VERSION\` and signed it. [How to check that]($PAGE/blob/v$VERSION/SECURITY.md#is-your-download-the-real-one). Its SHA-256 is

\`\`\`
$SUM
\`\`\`
TEXT
echo "$OUT: $ZIP ($SUM), $ZIP.sha256 and notes.md for $VERSION"
