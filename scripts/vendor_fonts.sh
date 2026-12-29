#!/usr/bin/env bash
# Vendor DejaVuSans.ttf + DejaVuSans-Bold.ttf (+ licence) from the official DejaVu 2.37 release.
# Run from the repo root:  bash scripts/vendor_fonts.sh
set -euo pipefail
URL="https://github.com/dejavu-fonts/dejavu-fonts/releases/download/version_2_37/dejavu-fonts-ttf-2.37.zip"
TMP="$(mktemp -d)"
mkdir -p assets/fonts
curl -fsSL -o "$TMP/dejavu.zip" "$URL"
unzip -qo "$TMP/dejavu.zip" -d "$TMP"
cp "$TMP/dejavu-fonts-ttf-2.37/ttf/DejaVuSans.ttf" assets/fonts/
cp "$TMP/dejavu-fonts-ttf-2.37/ttf/DejaVuSans-Bold.ttf" assets/fonts/
cp "$TMP/dejavu-fonts-ttf-2.37/ttf/DejaVuSerif-Bold.ttf" assets/fonts/
cp "$TMP/dejavu-fonts-ttf-2.37/ttf/DejaVuSansCondensed-Bold.ttf" assets/fonts/
cp "$TMP/dejavu-fonts-ttf-2.37/LICENSE" assets/fonts/DEJAVU-LICENSE.txt
rm -rf "$TMP"
ls -l assets/fonts
