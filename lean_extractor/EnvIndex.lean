import Lean

open Lean Elab Command Meta

namespace EnvIndexer

/-- Return true for compiler-generated or private declarations we should omit. -/
def isInternalDecl (name : Name) : Bool :=
  if name.isInternal then true
  else
    let s := name.toString
    s.startsWith "_" ||
    s.endsWith ".rec" ||
    s.endsWith ".recOn" ||
    s.endsWith ".casesOn" ||
    s.endsWith ".brecOn" ||
    s.endsWith ".below" ||
    s.endsWith ".ibelow" ||
    s.endsWith ".noConfusion" ||
    s.endsWith ".noConfusionType" ||
    s.endsWith ".sizeOf_spec" ||
    s.contains "._proof_" ||
    s.contains "._match_" ||
    s.contains "._eq_"

/-- Map ConstantInfo constructor to a stable kind string. -/
def constantKind : ConstantInfo → String
  | .thmInfo _    => "theorem"
  | .defnInfo _   => "def"
  | .axiomInfo _  => "axiom"
  | .inductInfo _ => "inductive"
  | .ctorInfo _   => "ctor"
  | .recInfo _    => "recursor"
  | .opaqueInfo _ => "opaque"
  | .quotInfo _   => "quot"

/-- Resolve the owning module name for a constant in `env`. -/
def moduleOf (env : Environment) (name : Name) : String :=
  match env.getModuleIdxFor? name with
  | some idx =>
      match env.allImportedModuleNames[idx.toNat]? with
      | some modName => modName.toString
      | none         => ""
  | none => "<local>"

/-- Emit one JSONL line per public declaration in `env.constants`. -/
def dumpConstants (env : Environment) (localOnly : Bool) : IO UInt32 := do
  let entries :=
    if localOnly then env.constants.map₂.toList
    else env.constants.map₁.toArray.toList ++ env.constants.map₂.toList
  let ctx : Core.Context := { fileName := "<env_index>", fileMap := default }
  for (name, cinfo) in entries do
    if isInternalDecl name then
      continue
    let kind := constantKind cinfo
    if kind == "recursor" then
      continue
    let res ← ((do
      let tyFmt ← Meta.ppExpr cinfo.type
      let doc? ← Lean.findDocString? env name
      return (tyFmt.pretty, doc?.getD "")
    ).run' {} {}).run ctx { env := env } |>.toIO'
    let (sigStr, docStr) ← match res with
      | .ok ((s, d), _) => pure (s.trimAscii.toString, d.trimAscii.toString)
      | .error _        => pure ("", "")
    let modStr := moduleOf env name
    let isThm := kind == "theorem"
    let isSimp := false
    let fields : List (String × Json) := [
      ("name",       Json.str name.toString),
      ("kind",       Json.str kind),
      ("module",     Json.str modStr),
      ("signature",  Json.str sigStr),
      ("docstring",  Json.str docStr),
      ("is_theorem", Json.bool isThm),
      ("is_simp",    Json.bool isSimp)
    ]
    IO.println (Json.mkObj fields).compress
  return 0

end EnvIndexer


unsafe def main (args : List String) : IO UInt32 := do
  initSearchPath (← findSysroot)
  enableInitializersExecution

  match args with
  | ["--file", filePath] =>
      let input ← IO.FS.readFile filePath
      let inputCtx := Parser.mkInputContext input filePath
      let (header, parserState, messages) ← Parser.parseHeader inputCtx
      let (env, headerMessages) ← processHeader header {} messages inputCtx
      if headerMessages.hasErrors then
        for msg in headerMessages.toList do
          IO.eprintln (← msg.toString).trimAscii.toString
        return 1
      let cmdState := Command.mkState env headerMessages {}
      let s ← IO.processCommands inputCtx parserState cmdState
      EnvIndexer.dumpConstants s.commandState.env false
  | ["--local", filePath] =>
      let input ← IO.FS.readFile filePath
      let inputCtx := Parser.mkInputContext input filePath
      let (header, parserState, messages) ← Parser.parseHeader inputCtx
      let (env, headerMessages) ← processHeader header {} messages inputCtx
      if headerMessages.hasErrors then
        for msg in headerMessages.toList do
          IO.eprintln (← msg.toString).trimAscii.toString
        return 1
      let cmdState := Command.mkState env headerMessages {}
      let s ← IO.processCommands inputCtx parserState cmdState
      EnvIndexer.dumpConstants s.commandState.env true
  | modNames =>
      if modNames.isEmpty then
        IO.eprintln "Usage: lake exe env_index (--file <File.lean> | --local <File.lean> | <ModuleName>...)"
        return 1
      let imports := modNames.toArray.map fun m => { module := m.toName : Import }
      let env ← importModules imports {} (loadExts := true)
      EnvIndexer.dumpConstants env false
