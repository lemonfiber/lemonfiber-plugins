#!/usr/bin/env bash
# The catalogue's signature over an index: how a release makes it, and the check
# lemonfiber makes on an operator's machine (F5-R3, ADR-0034). The release workflow
# and the pull-request proof of it run these same commands.
#
#   registry/sign.sh sign <index> <directory>
#       Signs <index> with the cosign key in CATALOGUE_SIGNING_KEY, its password in
#       COSIGN_PASSWORD, and writes <index>.sig beside it: the plain ECDSA signature
#       over its bytes, in base64. The bundle cosign writes and the public half,
#       catalogue.pub, go into <directory>. The signature is verified against the
#       public half before this exits. Refuses where no key is set, and where the
#       bundle records a transparency-log entry.
#
#   registry/sign.sh verify <index> <signature> <public key>
#       Whether <signature> is a signature over exactly the bytes of <index> by
#       <public key>.
#
# Signing names no transparency log: registry/signing-config.json lists none, so a
# signature is published nowhere but on the release that carries it.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)

verify() {
  local index=$1 signature=$2 key=$3 der status=0
  der=$(mktemp)
  base64 -d <"$signature" >"$der"
  openssl dgst -sha256 -verify "$key" -signature "$der" "$index" || status=$?
  rm -f "$der"
  if [[ "$status" -ne 0 ]]; then
    echo "::error::${signature} is not a signature over ${index} by ${key}." >&2
  fi
  return "$status"
}

sign() {
  local index=$1 directory=$2 bundle
  if [[ -z "${CATALOGUE_SIGNING_KEY:-}" ]]; then
    echo "::error::CATALOGUE_SIGNING_KEY is not set, and an index is never published unsigned." >&2
    return 1
  fi
  mkdir -p "$directory"
  bundle="$directory/$(basename "$index").bundle"
  cosign sign-blob --yes --key env://CATALOGUE_SIGNING_KEY \
    --signing-config "$here/signing-config.json" \
    --bundle "$bundle" "$index"
  if ! jq -e '(.verificationMaterial.tlogEntries // []) == []' \
    "$bundle" >/dev/null; then
    echo "::error::the bundle records a transparency-log entry, and a release names none." >&2
    return 1
  fi
  jq -r '.messageSignature.signature' "$bundle" >"$index.sig"
  cosign public-key --key env://CATALOGUE_SIGNING_KEY >"$directory/catalogue.pub"
  verify "$index" "$index.sig" "$directory/catalogue.pub"
}

usage() {
  echo "usage: registry/sign.sh sign <index> <directory> | verify <index> <signature> <public key>" >&2
  exit 2
}

case "${1:-}" in
  sign) [[ $# -eq 3 ]] || usage; sign "$2" "$3" ;;
  verify) [[ $# -eq 4 ]] || usage; verify "$2" "$3" "$4" ;;
  *) usage ;;
esac
