import Lake
open Lake DSL

package «lean_extractor» where

@[default_target]
lean_exe «extract» where
  root := `Extract
  supportInterpreter := true

lean_exe «env_index» where
  root := `EnvIndex
  supportInterpreter := true
