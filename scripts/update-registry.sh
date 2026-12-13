#!/bin/sh
# Copies mitsuami's registry and its ABI headers from a libmitsuami build or
# install into registry/ and include/mitsuami/, then regenerates the bindings.
#
#   scripts/update-registry.sh ../libmitsuami/target/release/share/mitsuami/registry
#   scripts/update-registry.sh "$(pkg-config --variable=registrydir mitsuami)"
#
# The headers are found beside the registry, in <prefix>/include/mitsuami/
# for <prefix>/share/mitsuami/registry/, which is where both a build and an
# install put them. A second argument names another folder.
set -e
from="${1:?usage: $0 <registry folder> [<header folder>]}"
root="$(cd "$(dirname "$0")/.." && pwd)"
headers="${2:-$from/../../../include/mitsuami}"
[ -f "$from/mimi.xml" ] || { echo "no mimi.xml in $from" >&2; exit 1; }
[ -f "$headers/mitsuami.h" ] || { echo "no mitsuami.h in $headers" >&2; exit 1; }
# Copied aside first: a failed copy, or registry/ given as the source,
# leaves both as they were.
new="$(mktemp -d)"
trap 'rm -rf "$new"' EXIT
mkdir "$new/registry" "$new/include"
cp "$from"/mimi.xml "$from"/mimi_*.xml "$new/registry/"
# Only the ABI's headers: mitsuami.h and one per extension. The helpers and
# mitsuami.hpp are libmitsuami's wrappers, which this binding doesn't use.
for h in "$headers"/mitsuami.h "$headers"/mitsuami_*.h; do
    case "$h" in *_helpers.h) continue ;; esac
    cp "$h" "$new/include/"
done
rm -f "$root"/registry/*.xml "$root"/include/mitsuami/*.h
mkdir -p "$root/include/mitsuami"
cp "$new"/registry/*.xml "$root/registry/"
cp "$new"/include/*.h "$root/include/mitsuami/"
cd "$root"
# The generator alone: the package needs its output to build.
uv run --package mitsuami-gen mitsuami-gen
