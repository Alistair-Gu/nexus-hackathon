#!/usr/bin/env bash
set -euo pipefail

# Opt-in setup script to fetch Mathlib and its precompiled `.olean` cache
# without adding Mathlib to the default `lean_extractor/` build.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if ! command -v lake >/dev/null 2>&1; then
  echo "Error: `lake` not found on PATH. Install Lean via elan first." >&2
  exit 1
fi

echo "Configuring opt-in Mathlib project in: $SCRIPT_DIR"
lake update mathlib
lake exe cache get

echo "Done! Lean files importing Mathlib.* will now auto-detect:"
echo "  $SCRIPT_DIR"
echo "You can also point to a different Mathlib Lake project using:"
echo "  export MATHLIB_PROJECT_DIR=/path/to/your/mathlib_project"
