#!/usr/bin/env bash
set -euo pipefail

echo "Building and installing ycf..."
cargo install --path crates/ycf
echo "Done. ycf installed to $(which ycf)"
