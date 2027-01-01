# Opt-In Mathlib Project

This folder provides a separate, opt-in Lake project for elaborating Lean 4 files
that import `Mathlib.*` modules without adding Mathlib as a dependency to the
default `lean_extractor/` build.

## Option 1: Use an existing Mathlib Lake project (recommended if you already have one)

Make sure the project's `lean-toolchain` matches `lean_extractor/lean-toolchain`
(`leanprover/lean4:v4.37.1`), then either:

- Pass `--project-dir /path/to/your/project` to `cli.py`, `formalize_cli.py`, or `server.py`
- Set the environment variable:
  ```bash
  export MATHLIB_PROJECT_DIR=/path/to/your/mathlib_project
  ```
- Or enter the directory path in the workbench's optional **Lake project** field.

## Option 2: Initialize this opt-in Mathlib project

This downloads Mathlib (`mathlib4`) and its prebuilt `.olean` cache (several GB):

```bash
bash lean_extractor/mathlib_project/setup.sh
```

Once `.lake/packages/mathlib` exists here, `cli.py`, `server.py`, and
`ColdLeanBackend` automatically detect and use it for any Lean file whose header
imports `Mathlib` (including Lean 4 `module` files using `public import`,
`meta import`, or `import all`).
