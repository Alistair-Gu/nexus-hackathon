import Lean

open Lean Elab Command Meta

namespace ProofExtractor

/-- Convert a Syntax node's byte range into 1-indexed line/column spans. -/
def syntaxSpan? (fileMap : FileMap) (stx : Syntax) : Option Json := do
  let range ← stx.getRange?
  let start := fileMap.toPosition range.start
  let stop  := fileMap.toPosition range.stop
  return Json.mkObj [
    ("start_line", start.line),
    ("start_col",  start.column),
    ("end_line",   stop.line),
    ("end_col",    stop.column)
  ]

/-- Pretty-print goals under a specific MetavarContext. -/
def ppGoalsInCtx (ci : ContextInfo) (mctx : MetavarContext)
    (goals : List MVarId) : IO (List String) := do
  let ci' := { ci with mctx := mctx }
  ci'.runMetaM {} do
    goals.mapM fun g => do
      let fmt ← Meta.ppGoal g
      return fmt.pretty

/-- Extract a single TacticInfo node with source span and before/after goals. -/
def extractTactic? (ci : ContextInfo) (ti : TacticInfo) : IO (Option Json) := do
  let some span := syntaxSpan? ci.fileMap ti.stx | return none
  let raw := (ti.stx.reprint.getD ti.stx.prettyPrint.pretty).trimAscii.toString
  let goalsBefore ← ppGoalsInCtx ci ti.mctxBefore ti.goalsBefore
  let goalsAfter  ← ppGoalsInCtx ci ti.mctxAfter  ti.goalsAfter
  return some <| Json.mkObj [
    ("kind",         "tactic"),
    ("tactic",       raw),
    ("span",         span),
    ("goals_before", Json.arr (goalsBefore.map Json.str).toArray),
    ("goals_after",  Json.arr (goalsAfter.map Json.str).toArray)
  ]

/-- Walk an InfoTree, merging PartialContextInfo into the enclosing ContextInfo. -/
partial def walkTree (ci? : Option ContextInfo) (tree : InfoTree)
    (acc : Array Json) : IO (Array Json) := do
  match tree with
  | .context inner child =>
      walkTree (inner.mergeIntoOuter? ci?) child acc
  | .node info children =>
      let acc' ← match info, ci? with
        | .ofTacticInfo ti, some ci =>
            match ← extractTactic? ci ti with
            | some j => pure (acc.push j)
            | none   => pure acc
        | _, _ => pure acc
      children.foldlM (fun a c => walkTree ci? c a) acc'
  | .hole _ =>
      pure acc

/-- Standard logical axioms that are not useful as retrieval dependencies. -/
def isStandardAxiom (name : Name) : Bool :=
  name == ``propext || name == ``Classical.choice || name == ``Quot.sound || name == ``sorryAx

/-- Constants reachable from a declaration's type and value, plus the axioms among them. -/
partial def collectDependencies (env : Environment) (declName : Name) : (Array String × Array String × Bool) :=
  let rec go (pending : List Name) (visited : NameSet) (axioms : NameSet) : (NameSet × NameSet) :=
    match pending with
    | [] => (visited, axioms)
    | n :: rest =>
        if visited.contains n then
          go rest visited axioms
        else
          let visited' := visited.insert n
          match env.find? n with
          | none => go rest visited' axioms
          | some cinfo =>
              let axioms' := match cinfo with
                | .axiomInfo _ => axioms.insert n
                | _ => axioms
              let deps :=
                cinfo.type.getUsedConstants ++
                (match cinfo.value? with
                 | some v => v.getUsedConstants
                 | none   => #[])
              go (deps.toList ++ rest) visited' axioms'
  let (visited, axioms) := go [declName] {} {}
  let depNames := visited.toArray.filter fun n => n != declName && !isStandardAxiom n
  let axNames := axioms.toArray
  (depNames.map Name.toString, axNames.map Name.toString, axioms.contains ``sorryAx)

/-- Map Lean BinderInfo to a stable JSON string label. -/
def binderInfoLabel : BinderInfo → String
  | .default        => "explicit"
  | .implicit       => "implicit"
  | .strictImplicit => "strict_implicit"
  | .instImplicit   => "instance"

/-- Summarize theorems/lemmas newly declared in the target file, with spans and structured binders. -/
def extractTheorems (env : Environment) : IO (Array Json) := do
  let mut out : Array Json := #[]
  for (name, cinfo) in env.constants.map₂.toList do
    match cinfo with
    | .thmInfo ti =>
        let (deps, axioms, hasSorry) := collectDependencies env name
        let ctx : Core.Context := { fileName := "<extract>", fileMap := default }
        let res ← ((do
          let fmt ← Meta.ppExpr ti.type
          let (hyps, conclStr) ← Meta.forallTelescope ti.type fun xs body => do
            let mut hArr : Array Json := #[]
            for x in xs do
              let ldecl ← x.fvarId!.getDecl
              let tyFmt ← Meta.ppExpr ldecl.type
              let hFields : List (String × Json) := [
                ("name",        Json.str ldecl.userName.toString),
                ("type",        Json.str tyFmt.pretty),
                ("binder_info", Json.str (binderInfoLabel ldecl.binderInfo))
              ]
              hArr := hArr.push (Json.mkObj hFields)
            let bFmt ← Meta.ppExpr body
            return (hArr, bFmt.pretty)
          let ranges? ← Lean.findDeclarationRanges? name
          return (fmt.pretty, hyps, conclStr, ranges?)
        ).run' {} {}).run ctx { env := env } |>.toIO'
        let (tyStr, hypsArr, conclStr, spanField, includeInOutput) ← match res with
          | .ok ((ty, hyps, concl, some ranges), _) =>
              let sp := Json.mkObj [
                ("start_line", ranges.range.pos.line),
                ("start_col",  ranges.range.pos.column),
                ("end_line",   ranges.range.endPos.line),
                ("end_col",    ranges.range.endPos.column)
              ]
              pure (ty, hyps, concl, [("span", sp)], true)
          | .ok ((ty, hyps, concl, none), _) =>
              -- Tactics such as `group` can add theorem helpers without source ranges.
              pure (ty, hyps, concl, [], false)
          | .error err =>
              pure (s!"<pp error: {← err.toMessageData.toString}>", #[], "", [], true)
        if includeInOutput then
          let fields : List (String × Json) := [
            ("name",         Json.str name.toString),
            ("type",         Json.str tyStr),
            ("hypotheses",   Json.arr hypsArr),
            ("conclusion",   Json.str conclStr),
            ("dependencies", Json.arr (deps.map Json.str)),
            ("axioms_used",  Json.arr (axioms.map Json.str)),
            ("has_sorry",    Json.bool hasSorry)
          ] ++ spanField
          out := out.push (Json.mkObj fields)
    | _ => pure ()
  return out

/-- Format any elaboration errors/warnings emitted while checking the file. -/
def extractDiagnostics (messages : MessageLog) : IO (Array Json) := do
  let mut diags : Array Json := #[]
  for msg in messages.toList do
    let sev := match msg.severity with
      | .error       => "error"
      | .warning     => "warning"
      | .information => "info"
    let text ← msg.toString
    diags := diags.push <| Json.mkObj [
      ("severity", sev),
      ("line",     msg.pos.line),
      ("col",      msg.pos.column),
      ("message",  text.trimAscii.toString)
    ]
  return diags

end ProofExtractor


unsafe def main (args : List String) : IO UInt32 := do
  let [filePath] := args | do
    IO.eprintln "Usage: lake exe extract <path/to/File.lean>"
    return 1

  initSearchPath (← findSysroot)
  enableInitializersExecution
  let input ← IO.FS.readFile filePath
  let inputCtx := Parser.mkInputContext input filePath

  let (header, parserState, messages) ← Parser.parseHeader inputCtx
  let (env, headerMessages) ← processHeader header {} messages inputCtx
  if headerMessages.hasErrors then
    let diagnostics ← ProofExtractor.extractDiagnostics headerMessages
    let payload := Json.mkObj [
      ("file",        filePath),
      ("theorems",    Json.arr #[]),
      ("steps",       Json.arr #[]),
      ("diagnostics", Json.arr diagnostics)
    ]
    IO.println payload.compress
    return 0

  let cmdState := { Command.mkState env headerMessages {} with
    infoState := { enabled := true }
  }
  let s ← IO.processCommands inputCtx parserState cmdState

  let mut steps : Array Json := #[]
  for tree in s.commandState.infoState.trees do
    steps ← ProofExtractor.walkTree none tree steps

  let theorems ← ProofExtractor.extractTheorems s.commandState.env
  -- `IO.processCommands` may discard prior `cmdState.messages`; prepend header messages.
  let headerDiags ← ProofExtractor.extractDiagnostics headerMessages
  let cmdDiags    ← ProofExtractor.extractDiagnostics s.commandState.messages
  let diagnostics := headerDiags ++ cmdDiags

  let payload := Json.mkObj [
    ("file",        filePath),
    ("theorems",    Json.arr theorems),
    ("steps",       Json.arr steps),
    ("diagnostics", Json.arr diagnostics)
  ]
  IO.println payload.compress
  return 0
