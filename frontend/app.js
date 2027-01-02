(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const leanInput = $("#leanInput");
  const humanInput = $("#humanProofInput");
  const leanOutput = $("#leanOutput");
  const humanOutput = $("#humanOutput");
  const toast = $("#toast");

  const translations = {
    "New session": "新建会话",
    "TODAY": "今天",
    "30 DAYS": "30 天",
    "LEAN 4 EXTRACTION WORKBENCH": "LEAN 4 提取工作台",
    "From formal proof.": "从形式化证明。",
    "To readable reasoning.": "到可读推理。",
    "Extract Lean spans, inspect goals, justify each step, then present a traceable human proof.": "提取 Lean 片段、检查目标、逐步论证，再呈现可追踪的人类证明。",
    "Concise": "简洁",
    "Standard": "标准",
    "Annotated": "详细",
    "Lean 4 source": "Lean 4 源码",
    "Justification": "论证判断",
    "Extract proof": "提取证明",
    "Present human proof": "呈现人类证明",
    "Human proof": "人类证明",
    "Selected goal": "选定目标",
    "Extract proof structure": "提取证明结构",
    "Parse theorem declarations, spans and tactic steps.": "解析定理声明、源码片段和策略步骤。",
    "Justify each tactic": "逐项论证策略",
    "Compare goals before and after every step.": "比较每一步执行前后的目标。",
    "Check missing information": "检查缺失信息",
    "Ask only where a type or assumption is ambiguous.": "仅在类型或假设不明确时询问。",
    "Waiting for source": "等待源码",
    "Translate": "翻译",
    "Workbench": "工作台",
    "Lean Assistant": "Lean 助手",
    "Guest workspace": "访客工作区",
    "Profile & style": "个人资料与风格",
    "Workspace profile": "工作区资料",
    "PROFILE": "个人资料",
    "Local profile": "本地资料",
    "Style profile saved": "风格配置已保存",
    "Sync workspace": "同步工作区",
    "RECENT SESSIONS": "最近会话",
    "WORKSPACE": "工作区",
    "Style profile": "风格配置",
    "Standard · 4 rules": "标准 · 4 条规则",
    "Local API": "本地 API",
    "Workspace": "工作区",
    "Docs": "文档",
    "BIDIRECTIONAL PROOF WORKBENCH": "双向证明工作台",
    "Make proofs readable.": "让证明更易读。",
    "Make meaning precise.": "让含义更精确。",
    "Move between Lean 4 and human language without losing a single assumption.": "在 Lean 4 与自然语言之间转换，不遗漏任何假设。",
    "Lean → Human": "Lean → 人类语言",
    "Human → Lean": "人类语言 → Lean",
    "Translation direction": "翻译方向",
    "Human statement": "自然语言陈述",
    "Lean 4 output": "Lean 4 输出",
    "English / 中文": "英语 / 中文",
    "Generate Lean": "生成 Lean",
    "State the type and quantifiers explicitly": "请明确写出类型和量词",
    "The backend synthesizes a Lean proof from your statement, asks about missing details, and only marks code verified after a Lean check.": "后端会根据陈述合成 Lean 证明、询问缺失信息，并且只有通过 Lean 检查后才标记为已验证。",
    "Add a theorem statement, then synthesize a Lean proof.": "请输入定理陈述，然后合成 Lean 证明。",
    "Proof not yet synthesized": "尚未合成证明",
    "Synthesize Lean from human statements": "从自然语言陈述合成 Lean",
    "Generate a complete proof, ask about missing details, and require Lean validation before accepting it.": "生成完整证明、询问缺失信息，并要求通过 Lean 验证后才接受。",
    "Waiting for clarification": "等待补充信息",
    "Lean validation failed": "Lean 验证失败",
    "Not verified · Lean unavailable": "尚未验证 · Lean 不可用",
    "Lean verified": "Lean 已验证",
    "Validating and extracting Lean source": "正在验证并提取 Lean 源码",
    "Checking with Lean": "正在使用 Lean 检查",
    "Translation unavailable": "翻译不可用",
    "The extractor returned no theorem proof blocks.": "提取器未返回定理证明步骤。",
    "Lean extractor unavailable": "Lean 提取器不可用",
    "Lean validation unavailable": "Lean 验证不可用",
    "Backend unavailable": "后端不可用",
    "⚠ extractor unavailable": "⚠ 提取器不可用",
    "⚠ Lean unavailable": "⚠ Lean 不可用",
    "⚠ backend offline": "⚠ 后端离线",
    "⚠ validation unavailable": "⚠ 无法验证",
    "lean_extractor/src/cli.py is missing. The InfoTree extractor and fidelity validator are required for Lean → Human translation.": "缺少 lean_extractor/src/cli.py。Lean → 人类语言翻译需要 InfoTree 提取器和保真校验器。",
    "Lean is not installed or is not on PATH; validation was not performed.": "未安装 Lean 或 Lean 不在 PATH 中；尚未执行验证。",
    "The configured model endpoint is unavailable.": "无法连接已配置的模型服务。",
    "The configured model endpoint returned HTTP 401.": "模型服务返回 HTTP 401，请检查后端 API 密钥。",
    "The configured model endpoint returned HTTP 403.": "模型服务返回 HTTP 403，请检查 API 密钥权限。",
    "The statement needs clarification before Lean can be generated.": "生成 Lean 前需要补充陈述中的信息。",
    "Clarification data is invalid. Please try again.": "补充信息无效，请重试。",
    "Generating a Lean proof and checking for missing details…": "正在生成 Lean 证明并检查缺失信息…",
    "Proof synthesis in progress · not yet verified": "正在合成证明 · 尚未验证",
    "Lean proof verified by the Lean checker.": "Lean 检查器已验证此证明。",
    "Lean rejected this proof.": "Lean 未通过此证明。",
    "Choose an answer": "请选择答案",
    "Enter a clarification": "输入补充信息",
    "Apply this clarification": "应用此澄清",
    "Answer each clarification before continuing.": "请先回答所有澄清问题。",
    "Proof generated but Lean validation is unavailable; do not treat it as verified.": "证明已生成，但 Lean 验证不可用；请勿将其视为已验证。",
    "Assumptions must be stated in the theorem before continuing.": "继续前，请在定理陈述中明确写出所需假设。",
    "Backend request failed.": "后端请求失败。",
    "Backend style profile could not be saved.": "后端风格配置保存失败。",
    "Backend style profile could not be loaded.": "后端风格配置读取失败。",
    "Cached proof results were omitted to fit browser storage; re-run extraction after reload.": "浏览器存储空间不足，未保存证明结果；重新加载后请再次提取。",
    "Cached proof results and older sessions were trimmed to fit browser storage.": "浏览器存储空间不足，已精简证明结果和旧会话记录。",
    "Session history could not be saved because browser storage is full.": "浏览器存储空间已满，无法保存会话记录。",
    "Deterministic fallback": "确定性回退",
    "LLM refinement was rejected; validated fallback prose is shown.": "LLM 润色未通过校验，当前显示经验证的确定性回退文本。",
    "Validated fallback ready": "已准备好经验证的回退文本",
    "Set OPENAI_API_KEY or provide the local api_key.txt file.": "请设置 OPENAI_API_KEY 或提供本地 api_key.txt 文件。",
    "The local API key file is empty.": "本地 API 密钥文件为空。",
    "The configured model endpoint returned HTTP 429.": "模型服务返回 HTTP 429，请稍后重试。",
    "The configured model endpoint returned HTTP 500.": "模型服务暂时发生错误，请稍后重试。",
    "The model endpoint returned invalid JSON.": "模型服务返回了无效 JSON。",
    "The model returned invalid JSON.": "模型返回了无效 JSON。",
    "Use in Lean → Human": "用于 Lean → 人类语言",
    "No statement entered. Add a theorem statement first.": "尚未输入陈述，请先添加定理陈述。",
    "State the theorem type explicitly (Nat or Int).": "请明确说明定理类型（Nat 或 Int）。",
    "Make the theorem scope explicit (for all variables / 对所有变量).": "请明确写出定理范围（例如：对所有变量）。",
    "Conditional assumptions are not inferred; state a universally quantified equality.": "不会推断条件假设；请提供全称量化的等式。",
    "Use one equality with a supported arithmetic expression.": "请使用一个受支持的算术等式。",
    "Use variable names such as a, b, or n.": "请使用 a、b 或 n 这样的变量名。",
    "Nonlinear multiplication is not supported; only multiply by constants.": "不支持非线性乘法；乘法中仅支持常数系数。",
    "Lean draft generated locally; verify it with Lean before relying on it.": "已在本地生成 Lean 草稿；使用前请用 Lean 验证。",
    "Lean proof copied": "Lean 证明已复制",
    "Unsupported theorem statement": "定理陈述暂不支持",
    "Lean source": "Lean 源码",
    "Load example": "加载示例",
    "Upload .lean": "上传 .lean",
    "Upload .md / .tex": "上传 .md / .tex",
    "Choose a .lean, .md, or .tex file": "请选择 .lean、.md 或 .tex 文件",
    "The selected file could not be read.": "无法读取所选文件。",
    "Translate proof": "翻译证明",
    "Markdown / LaTeX": "Markdown / LaTeX",
    "Ask, don’t assume": "先询问，不要猜测",
    "Analyze proof": "分析证明",
    "Plain English, Markdown, or LaTeX": "纯英文、Markdown 或 LaTeX",
    "No blocking gaps are auto-answered": "不会自动回答阻断性缺口",
    "Ready for your proof": "可以开始分析证明",
    "We’ll surface missing types and assumptions before generating Lean.": "生成 Lean 前会提示缺失的类型和假设。",
    "THEOREM": "定理",
    "STANDARD": "标准",
    "VERIFIED": "已验证",
    "Goal state": "目标状态",
    "no open goals": "无未解决目标",
    "verified": "已验证",
    "Lean check passed": "Lean 检查通过",
    "Fidelity check passed": "保真检查通过",
    "Proof integrity is on": "证明完整性保护已开启",
    "Every human sentence is linked to source spans. Fallback prose, sorry, and custom axioms always stay visible.": "每一句自然语言都关联源码片段。回退文本、sorry 和自定义公理始终可见。",
    "PHASE 4 · INCREMENTAL SYNC": "第 4 阶段 · 增量同步",
    "Keep both sides": "让双方保持",
    "in agreement.": "一致。",
    "Edit Lean or human proof text and resolve conflicts with explicit choices.": "编辑 Lean 或自然语言证明，并通过明确选择解决冲突。",
    "Create workspace": "创建工作区",
    "New workspace": "新建工作区",
    "Edit either representation, review conflicts, and audit proof integrity.": "编辑任一表示，检查冲突并审计证明完整性。",
    "Link a Lean proof and its explanation": "关联 Lean 证明及其说明",
    "Leave the human side blank to generate an initial explanation from Lean.": "将自然语言一侧留空可从 Lean 自动生成初始说明。",
    "optional": "可选",
    "Paste a Lean theorem file": "粘贴 Lean 定理文件",
    "Paste Markdown or plain-language proof text": "粘贴 Markdown 或自然语言证明",
    "Use the example proof": "使用示例证明",
    "Create linked workspace": "创建关联工作区",
    "synced": "已同步",
    "conflict": "存在冲突",
    "awaiting clarification": "等待澄清",
    "verification failed": "验证失败",
    "Version": "版本",
    "Theorems updated": "已更新的定理",
    "Theorems skipped": "已跳过的定理",
    "Lean checks": "Lean 检查次数",
    "LLM calls": "模型调用次数",
    "Refresh": "刷新",
    "Roundtrip check": "往返检查",
    "Snapshot version": "快照版本",
    "Restore snapshot": "恢复快照",
    "Sync human edits": "同步自然语言修改",
    "Sync Lean edits": "同步 Lean 修改",
    "Conflicts": "冲突",
    "Clarifications": "澄清",
    "Style suggestions": "风格建议",
    "Proof integrity alerts": "证明完整性警报",
    "Keep human": "保留自然语言",
    "Keep Lean": "保留 Lean",
    "Merge manually": "手动合并",
    "Base human": "自然语言基线",
    "Human version": "自然语言版本",
    "Base Lean": "Lean 基线",
    "Lean version": "Lean 版本",
    "Manual human block": "手动自然语言块",
    "Manual Lean block": "手动 Lean 块",
    "Apply manual merge": "应用手动合并",
    "Resolve gap": "解决缺口",
    "Accept": "接受",
    "Dismiss": "忽略",
    "No open conflicts.": "没有待处理冲突。",
    "No open clarifications.": "没有待处理澄清。",
    "No pending style suggestions.": "没有待处理风格建议。",
    "No proof integrity alerts.": "没有证明完整性警报。",
    "No roundtrip issues.": "往返检查未发现问题。",
    "No linked theorem blocks yet.": "尚未关联定理块。",
    "No snapshots available.": "没有可用快照。",
    "Roundtrip passed": "往返检查通过",
    "Roundtrip found issues": "往返检查发现问题",
    "Workspace changed elsewhere. Latest version reloaded.": "工作区已在其他位置更改，已重新载入最新版本。",
    "Workspace created": "工作区已创建",
    "Workspace updated": "工作区已更新",
    "Workspace restored": "工作区已恢复",
    "Style suggestion applied": "风格建议已应用",
    "Style suggestion dismissed": "风格建议已忽略",
    "Choose an answer or enter a clarification.": "请选择答案或输入澄清内容。",
    "Lean source is required to create a linked workspace.": "创建关联工作区需要 Lean 源码。",
    "No sync workspace yet": "尚无同步工作区",
    "Start with a Lean file and its human explanation to get linked edits, conflict resolution, and roundtrip checks.": "从 Lean 文件及其自然语言说明开始，实现关联编辑、冲突解决和往返检查。",
    "Preview": "预览",
    "Edit": "编辑",
    "Human proof view": "自然语言证明视图",
    "Edit human proof": "编辑自然语言证明",
    "Rendered human proof": "渲染后的自然语言证明",
    "No human proof text to preview.": "没有可预览的自然语言证明。",
    "Math renderer is loading…": "数学公式渲染器正在加载…",
    "Mathematical notation could not be rendered.": "数学公式无法渲染。",
    "Loading workspace…": "正在加载工作区…",
    "Creating workspace…": "正在创建工作区…",
    "Saving human edits…": "正在同步自然语言修改…",
    "Saving Lean edits…": "正在同步 Lean 修改…",
    "Checking roundtrip…": "正在执行往返检查…",
    "Restoring snapshot…": "正在恢复快照…",
    "Resolving conflict…": "正在解决冲突…",
    "Resolving clarification…": "正在解决澄清问题…",
    "Updating style…": "正在更新风格…",
    "Updating workspace…": "正在更新工作区…",
    "PREFERENCES": "偏好设置",
    "Learn about": "了解更多",
    "What this workbench does": "了解这个工作台的功能",
    "ABOUT THIS WORKBENCH": "关于这个工作台",
    "Nickname": "昵称",
    "Edit nickname": "编辑昵称",
    "Enter a nickname": "请输入昵称",
    "Shape how translated proofs are written. Changes apply to future refinements.": "配置翻译证明的写作方式，修改将应用于后续生成。",
    "Add a preference for the proof writer…": "为证明写作器添加偏好设置…",
    "Your profile is stored locally in this browser.": "您的资料保存在此浏览器的本地存储中。",
    "Guest": "访客",
    "Close profile": "关闭资料",
    "Close learn about": "关闭了解更多",
    "Collapse sidebar": "收起边栏",
    "Expand sidebar": "展开边栏",
    "Rename session": "重命名会话",
    "Session options": "会话选项",
    "Rename": "重命名",
    "Delete": "删除",
    "Delete this session?": "确定删除此会话吗？",
    "Session deleted": "会话已删除",
    "This session has no saved content.": "此会话没有已保存的内容。",
    "Source loaded. Run extraction to view results.": "源码已载入。运行提取器以查看结果。",
    "Select an extraction step": "选择一个提取步骤",
    "no diagnostics": "无诊断",
    "✓ no diagnostics": "✓ 无诊断",
    "Copy Lean": "复制 Lean",
    "Copy human proof": "复制人类证明",
    "Back to justification": "返回论证判断",
    "PASS": "通过",
    "0 violations": "0 个违规",
    "Validation details": "验证详情",
    "This is a fidelity check, not a Lean compile result. It checks whether the explanation preserves the source proof’s assumptions, theorems, and steps. Errors mean a required check failed; warnings identify details to review.": "这是保真检查，而非 Lean 编译结果。它检查说明是否保留源码证明中的假设、定理和步骤。错误表示必要检查未通过；警告表示有内容需要复核。",
    "Error": "错误",
    "Warning": "警告",
    "Validator detail": "检查器详情",
    "Theorem ID": "定理 ID",
    "Lean steps": "Lean 步骤",
    "No detailed findings were returned.": "检查器未返回详细结果。",
    "Unknown proof-step reference": "未知证明步骤引用",
    "The explanation references Lean step IDs that do not exist in the extracted proof.": "说明引用了提取结果中不存在的 Lean 步骤编号。",
    "Missing proof-step links": "缺少证明步骤链接",
    "The proof has extracted steps, but the explanation does not link to any of them.": "证明包含已提取的步骤，但说明没有关联到任何步骤。",
    "Unfinished proof not disclosed": "未披露未完成的证明",
    "The source contains `sorry` or `admit`, but the explanation does not disclose that the proof is unfinished.": "源码包含 `sorry` 或 `admit`，但说明没有披露证明尚未完成。",
    "Unfinished step not linked": "未关联未完成的步骤",
    "An unfinished proof step is missing its required source reference.": "未完成的证明步骤缺少必要的源码引用。",
    "Custom axiom not disclosed": "未披露自定义公理",
    "The theorem uses a non-standard axiom that is not mentioned in the explanation.": "定理使用了说明中未提及的非标准公理。",
    "Theorem parameter may be missing": "定理参数可能缺失",
    "A parameter or hypothesis from the Lean theorem may be omitted from the explanation.": "说明可能遗漏了 Lean 定理中的参数或假设。",
    "Quantifier or negation may be unclear": "量词或否定可能不明确",
    "The source statement includes a quantifier or negation that the explanation may not preserve.": "源码陈述包含的量词或否定可能未在说明中保留。",
    "Theorem missing from explanation": "说明中缺少定理",
    "A theorem in the Lean source is missing from the generated explanation.": "Lean 源码中的一个定理没有出现在生成的说明中。",
    "Unsupported tactic claim": "策略说明缺少依据",
    "The explanation claims a proof method that is not present in the theorem’s Lean steps.": "说明声称使用了某种证明方法，但该方法并未出现在定理的 Lean 步骤中。",
    "Proof steps not referenced": "证明步骤未被引用",
    "Some extracted Lean proof steps are not referenced by the explanation.": "说明未引用部分已提取的 Lean 证明步骤。",
    "Unassigned unfinished proof not disclosed": "未披露未归属的未完成证明",
    "Unassigned Lean steps contain `sorry` or `admit`, but the explanation does not disclose this.": "未归属的 Lean 步骤包含 `sorry` 或 `admit`，但说明没有披露。",
    "Ready to extract": "准备提取",
    "Run the Lean extractor to build a traceable proof.": "运行 Lean 提取器以构建可追踪的证明。",
    "Proof mode": "证明模式",
    "Binder check": "约束检查",
    "Confirm that every named variable is bound by the theorem statement.": "确认每个命名变量都已由定理声明绑定。",
    "Confirmed": "已确认",
    "Needs review": "需要复核",
    "Binder confirmed": "约束已确认",
    "Review marked": "已标记复核",
    "Justification ready": "论证准备完成",
    "Open obligation": "未闭合义务",
    "Proof structure extracted": "证明结构已提取",
    "Tactic goals justified": "策略目标已论证",
    "Obligations checked": "义务已检查",
    "and custom axioms remain visible. Human blocks stay linked to Lean IR step IDs.": "和自定义公理始终可见。自然语言段落仍关联 Lean IR 步骤编号。",
    "fall back": "回退",
    "Session renamed": "会话已重命名",
    "A bridge between formal proof and readable reasoning.": "在形式化证明与可读推理之间搭建桥梁。",
    "Extract Lean spans": "提取 Lean 片段",
    "Parse theorem declarations, tactic steps, goals, and source locations.": "解析定理声明、策略步骤、目标和源码位置。",
    "Justify every step": "论证每一步",
    "Compare proof goals before and after each tactic, keeping evidence traceable.": "比较每个策略执行前后的证明目标，保持证据可追踪。",
    "Turn Lean structure into clear, concise, or annotated natural-language explanations.": "将 Lean 结构转化为清晰、简洁或带注释的自然语言说明。",
    "Preserve integrity": "保持证明完整性",
    "Surface": "显示",
    "and custom axioms instead of hiding incomplete proof.": "和自定义公理，而不会隐藏未完成的证明。",
    "Draft Lean from human statements": "从自然语言陈述生成 Lean 草稿",
    "Turn explicitly typed Nat or Int linear equalities into Lean proofs without inferring assumptions.": "将明确声明 Nat 或 Int 类型的线性等式转换为 Lean 证明，不会推断假设。",
    "Exposition order": "表述顺序",
    "Match Lean source": "匹配 Lean 源码",
    "Forward": "正向",
    "Backward": "逆向",
    "Layout": "布局",
    "Flowing paragraphs": "连贯段落",
    "Numbered steps": "编号步骤",
    "Structured bullets": "结构化项目",
    "Lemma signposting": "引理标注",
    "Explicit": "明确",
    "Minimal": "精简",
    "Custom notes": "自定义备注",
    "Save profile": "保存配置",
    "Your profile is stored locally in": "您的配置保存在本地：",
    "Untitled proof": "未命名证明",
    "Local session": "本地会话",
    "Just now": "刚刚",
    "Example loaded": "示例已加载",
    "Recent sessions refreshed": "最近会话已刷新",
    "Documentation is available in the workspace": "工作区中可查看文档",
    "New session created": "已创建新会话",
    "Add a Lean theorem before translating": "翻译前请添加 Lean 定理",
    "No theorem declarations found": "未找到定理声明",
    "No complete theorem declaration was found. Add a Lean theorem and try again.": "未找到完整的 theorem 声明，请添加 Lean 定理后重试。",
    "Describe a proof first": "请先描述证明",
    "Enter a statement before analysis.": "分析前请输入证明陈述。",
    "No blocking gaps found": "未发现阻断性缺口",
    "The statement has a type and a clear quantifier.": "该陈述包含类型和明确的量词。",
    "Clarification required": "需要澄清",
    "Clarification suggested": "建议澄清",
    "Type": "类型",
    "Assumption": "假设",
    "What numeric type is intended?": "预期使用哪种数值类型？",
    "Should this hold universally or under assumptions?": "这是普遍成立，还是在某些假设下成立？",
    "Natural numbers": "自然数",
    "Integers": "整数",
    "Real numbers": "实数",
    "For all variables": "对所有变量",
    "Only under stated assumptions": "仅在所述假设下",
    "Resolve queue locally": "在本地解决问题",
    "Clarifications recorded": "澄清信息已记录",
    "Review them before generating Lean.": "生成 Lean 前请复核这些信息。",
    "CLARIFICATION QUEUE": "澄清队列",
    "ANALYSIS": "分析",
    "Consider the proof goal stated in": "请考虑以下证明目标的声明：",
    "The source remains the authority for types and assumptions.": "类型和假设以源码为准。",
    "The supplied Lean tactic closes this goal.": "所提供的 Lean 策略闭合了此目标。",
    "2 theorems · 0 assumptions": "2 个定理 · 0 个假设",
    "Lean 4.37.1": "Lean 4.37.1",
    "Cut corner": "简化",
    "Required": "必需",
    "Check": "检查",
    "item": "项",
    "items": "项"
  };

  let currentLanguage = localStorage.getItem("proofflow_language") || "en";
  const reverseTranslations = Object.fromEntries(
    Object.entries(translations).map(([en, zh]) => [zh, en])
  );

  function translateText(value) {
    if (typeof value !== "string") return value;
    const trimmed = value.trim();
    const leading = value.slice(0, value.indexOf(trimmed));
    const trailing = value.slice(value.indexOf(trimmed) + trimmed.length);
    if (currentLanguage === "zh") {
      return leading + (translations[trimmed] || trimmed) + trailing;
    }
    return leading + (reverseTranslations[trimmed] || trimmed) + trailing;
  }

  const textNodeOriginals = new WeakMap();

  function translateTextTree(root = document) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach((node) => {
      if (
        node.parentElement?.closest(
          "script, style, code, pre, textarea, #humanOutput, #syncHumanPreview, #syncHumanEditor, #syncLeanEditor, #leanInput, #humanProofInput, #formalizationStatus, #syncRoundtripReport"
        )
      ) return;
      const original = textNodeOriginals.get(node) || node.textContent;
      if (!textNodeOriginals.has(node)) textNodeOriginals.set(node, original);
      const trimmed = original.trim();
      if (!trimmed) return;
      const translated = translateText(original);
      if (node.textContent !== translated) node.textContent = translated;
    });

    $$("[placeholder]", root).forEach((element) => {
      if (!element.dataset.placeholderOriginal) {
        element.dataset.placeholderOriginal = element.placeholder;
      }
      const original = element.dataset.placeholderOriginal;
      const translated = translateText(original);
      if (element.placeholder !== translated) element.placeholder = translated;
    });

    $$("[title], [aria-label]", root).forEach((element) => {
      ["title", "aria-label"].forEach((attribute) => {
        if (!element.hasAttribute(attribute)) return;
        const key = attribute === "aria-label" ? "ariaLabelOriginal" : "titleOriginal";
        if (!element.dataset[key]) element.dataset[key] = element.getAttribute(attribute);
        const original = element.dataset[key];
        const translated = translateText(original);
        if (element.getAttribute(attribute) !== translated) {
          element.setAttribute(attribute, translated);
        }
      });
    });

    document.title = currentLanguage === "zh"
      ? "Lean 助手 — Lean ↔ 人类语言"
      : "Lean Assistant — Lean ↔ Human";
    const description = document.querySelector('meta[name="description"]');
    if (description) {
      description.content = currentLanguage === "zh"
        ? "Lean Assistant — Lean 4 与自然语言证明的双向工作台。"
        : "Lean Assistant — a bidirectional Lean 4 and human proof workbench.";
    }
  }

  const exampleLean = `theorem add_comm_example (a b : Nat) :
  a + b = b + a := by
  omega

theorem double_zero (n : Nat) :
  n + n = 2 * n := by
  omega`;

  const SYNC_WORKSPACE_STORAGE_KEY = "proofflow_sync_workspace_id";
  let activeSyncWorkspace = null;
  let activeSyncRoundtrip = null;
  let syncSetupInitialized = false;
  let syncSetupInProgress = false;
  let syncActionInProgress = false;
  let syncHumanProofView = "preview";
  let mathRendererLoadComplete = false;

  function setSyncLoading(loading, message = "") {
    const notice = $("#syncLoadingNotice");
    notice.classList.toggle("hidden", !loading);
    if (loading) $("#syncLoadingText").textContent = translateText(message);
    $("#syncSetup").setAttribute("aria-busy", String(loading && !$("#syncSetup").classList.contains("hidden")));
    $("#syncWorkspacePanel").setAttribute("aria-busy", String(loading && !$("#syncWorkspacePanel").classList.contains("hidden")));
  }

  let sessions = loadSessions();
  let activeSessionName = "New session";
  let proofMode = "standard";
  let currentProofIr = null;
  let currentExtractionResult = null;
  let refinementSequence = 0;

  function firstSessionWord(value) {
    const cleaned = String(value || "")
      .replace(/\.[^.]+$/, "")
      .replace(/[·•_|-]+/g, " ")
      .trim();
    return cleaned.split(/\s+/)[0] || "Untitled";
  }

  function nicknameInitial(nickname) {
    const word = String(nickname || "").trim();
    return word ? Array.from(word)[0].toUpperCase() : "G";
  }

  function applyNickname(nickname) {
    const cleanNickname = String(nickname || "").trim() || "Guest";
    const initial = nicknameInitial(cleanNickname);

    $("#sidebarProfileName").textContent = cleanNickname;
    $("#drawerProfileName").textContent = cleanNickname;
    $("#sidebarProfileAvatar").textContent = initial;
    $("#drawerProfileAvatar").textContent = initial;
    $("#topbarAvatar").textContent = initial;
    $("#topbarAvatar").setAttribute("aria-label", cleanNickname);
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatProofText(value) {
    const cleaned = String(value || "")
      .replace(/\s*\[(?:thm_\d+|unassigned)\.s\d+(?:\.\d+)*(?:\s+(?:thm_\d+|unassigned)\.s\d+(?:\.\d+)*)*\]\s*/gi, " ")
      .replace(/^\s*[-*]\s+/gm, "")
      .replace(/\bAssume\/introduce\b/gi, "Introduce")
      .replace(/\bExecute tactic\s+`([^`]+)`\s+\(`[^`]*`\)\./gi, "Use the $1 tactic.")
      .replace(/[ \t]+/g, " ")
      .replace(/ +([.,])/g, "$1")
      .trim();

    return escapeHtml(cleaned)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\n{2,}/g, "</p><p>")
      .replace(/\n/g, "<br>");
  }

  function containsMathNotation(value) {
    return /(?:\$\$[\s\S]+?\$\$|\$[^$\n]+\$|\\\([\s\S]+?\\\)|\\\[[\s\S]+?\\\]|\\begin\{(?:equation\*?|align\*?|gather\*?|multline\*?|displaymath)\})/.test(String(value || ""));
  }

  function renderHumanOutputMath() {
    if (!humanOutput || !containsMathNotation(humanOutput.textContent)) return;

    let status = $(".math-renderer-status", humanOutput);
    if (typeof window.MathJax?.typesetPromise !== "function") {
      if (!status) {
        status = document.createElement("div");
        status.className = "math-renderer-status";
        status.setAttribute("role", "status");
        humanOutput.appendChild(status);
      }
      status.textContent = translateText(mathRendererLoadComplete
        ? "Mathematical notation could not be rendered."
        : "Math renderer is loading…");
      return;
    }

    status?.remove();
    window.MathJax.typesetPromise([humanOutput]).catch((error) => {
      console.error("MathJax could not render the translated human proof.", error);
      const failure = document.createElement("div");
      failure.className = "math-renderer-status";
      failure.setAttribute("role", "status");
      failure.textContent = translateText("Mathematical notation could not be rendered.");
      humanOutput.appendChild(failure);
    });
  }

  function showToast(message) {
    if (!toast) return;
    let localized = translateText(message);
    if (currentLanguage === "zh") {
      localized = localized
        .replace(/^(\d+) theorem(s)? translated locally$/, "$1 个定理已在本地翻译")
        .replace(/^Opened (.+)$/, "已打开 $1")
        .replace(/^(.+) copied$/, "$1已复制")
        .replace(/^(.+) loaded$/, "$1已加载")
        .replace(/^(\d+) clarification(s)? found$/, "发现 $1 个澄清问题")
        .replace(/^Choose a (.+) file$/, "请选择 $1 文件");
    } else {
      localized = localized
        .replace(/^(\d+) 个定理已在本地翻译$/, "$1 theorem(s) translated locally")
        .replace(/^已打开 (.+)$/, "Opened $1")
        .replace(/^(.+)已复制$/, "$1 copied")
        .replace(/^(.+)已加载$/, "$1 loaded")
        .replace(/^发现 (\d+) 个澄清问题$/, "$1 clarification(s) found");
    }
    toast.textContent = localized;
    toast.classList.add("show");
    window.clearTimeout(showToast.timer);
    showToast.timer = window.setTimeout(() => toast.classList.remove("show"), 2200);
  }

  const API_BASE = window.location.port === "8765" ? "" : "http://127.0.0.1:8765";

  async function apiRequest(path, { method = "GET", body, timeoutMs = 90000 } = {}) {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);
    const options = { method, headers: { Accept: "application/json" } };
    options.signal = controller.signal;
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(`${API_BASE}${path}`, options);
    } catch (error) {
      if (error && error.name === "AbortError") {
        const timeoutError = new Error("Request timed out after 90 seconds.");
        timeoutError.code = "timeout";
        throw timeoutError;
      }
      throw error;
    } finally {
      window.clearTimeout(timeoutId);
    }
    let result;
    try {
      result = await response.json();
    } catch {
      throw new Error(`Backend returned an invalid response (${response.status}).`);
    }
    if (!response.ok) {
      const errorMessage = typeof result.error === "string" ? result.error : result.error?.message;
      const error = new Error(errorMessage || `Backend request failed (${response.status}).`);
      error.status = response.status;
      error.payload = result;
      throw error;
    }
    return result;
  }

  async function checkBackendHealth() {
    try {
      const health = await apiRequest("/api/health");
      if (health.extractor_available === false) {
        $("#pipelineStatus").textContent = "Lean extractor unavailable";
        $("#diagnosticStatus").textContent = "⚠ extractor unavailable";
        $("#diagnosticStatus").className = "warning-label";
      } else if (health.lean_available === false && health.lake_available === false) {
        $("#pipelineStatus").textContent = "Lean validation unavailable";
        $("#diagnosticStatus").textContent = "⚠ Lean unavailable";
        $("#diagnosticStatus").className = "warning-label";
      }
    } catch {
      $("#pipelineStatus").textContent = "Backend unavailable";
      $("#diagnosticStatus").textContent = "⚠ backend offline";
      $("#diagnosticStatus").className = "warning-label";
    }
  }

  function loadSessions() {
    try {
      const stored = JSON.parse(localStorage.getItem("proofflow_sessions") || "[]");
      return Array.isArray(stored) ? stored : [];
    } catch {
      return [];
    }
  }

  function isStorageQuotaError(error) {
    return error?.name === "QuotaExceededError" || error?.code === 22 || error?.code === 1014;
  }

  function saveSessions() {
    const recentSessions = sessions.slice(0, 8);
    try {
      localStorage.setItem("proofflow_sessions", JSON.stringify(recentSessions));
      return;
    } catch (error) {
      if (!isStorageQuotaError(error)) throw error;
    }

    const currentSession = recentSessions.find((session) => session.current);
    const compactSessions = [currentSession, ...recentSessions.filter((session) => session !== currentSession)]
      .filter(Boolean)
      .slice(0, 8)
      .map((session) => {
        const persisted = { ...session };
        delete persisted.result;
        return persisted;
      });

    for (let count = compactSessions.length; count >= 0; count -= 1) {
      try {
        localStorage.setItem("proofflow_sessions", JSON.stringify(compactSessions.slice(0, count)));
        const message = count < compactSessions.length
          ? "Cached proof results and older sessions were trimmed to fit browser storage."
          : "Cached proof results were omitted to fit browser storage; re-run extraction after reload.";
        showToast(translateText(message));
        return;
      } catch (error) {
        if (!isStorageQuotaError(error)) throw error;
      }
    }
    showToast(translateText("Session history could not be saved because browser storage is full."));
  }

  function renderSessions() {
    const list = $("#sessionList");
    if (!list) return;
    list.replaceChildren();

    const items = sessions.length
      ? sessions
      : [{ name: "Untitled proof", detail: "Just now", current: true, placeholder: true }];

    const groups = [
      { key: "Today", label: "TODAY", items: [] },
      { key: "30 days", label: "30 DAYS", items: [] }
    ];
    items.forEach((session) => {
      const target = groups.find((group) => group.key === (session.group || "Today")) || groups[0];
      target.items.push(session);
    });

    groups.forEach((group) => {
      if (!group.items.length) return;
      const heading = document.createElement("div");
      heading.className = "session-group-label";
      heading.textContent = group.label;
      list.appendChild(heading);

      group.items.forEach((session) => {
        const item = document.createElement("div");
        item.className = "session-item";
        if (session.current) item.classList.add("current");
        const firstWord = firstSessionWord(session.name);
        const sessionMenu = session.placeholder ? "" : `
          <details class="session-menu">
            <summary class="session-edit" title="${escapeHtml(translateText("Session options"))}" aria-label="${escapeHtml(translateText("Session options"))}">•••</summary>
            <div class="session-menu-options" role="menu">
              <button type="button" class="session-rename" role="menuitem">${escapeHtml(translateText("Rename"))}</button>
              <button type="button" class="session-delete" role="menuitem">${escapeHtml(translateText("Delete"))}</button>
            </div>
          </details>
        `;
        item.innerHTML = `
          <button type="button" class="session-open"><span class="session-name" data-session-icon="${escapeHtml(nicknameInitial(firstWord))}">${escapeHtml(session.name)}</span><small>${escapeHtml(session.detail || "Local session")}</small></button>
          ${sessionMenu}
        `;
        $(".session-open", item).addEventListener("click", () => openSession(session));
        $(".session-rename", item)?.addEventListener("click", () => {
          const nextName = window.prompt(translateText("Rename session"), session.name);
          if (!nextName?.trim()) return;
          const name = nextName.trim();
          if (sessions.includes(session)) session.name = name;
          else sessions = [{ ...session, name }];
          if (session.current) activeSessionName = name;
          $("#breadcrumbTitle").textContent = activeSessionName;
          saveSessions();
          renderSessions();
          showToast(currentLanguage === "zh" ? "会话已重命名" : "Session renamed");
        });
        $(".session-delete", item)?.addEventListener("click", () => {
          if (!window.confirm(translateText("Delete this session?"))) return;
          const wasCurrent = session.current;
          sessions = sessions.filter((entry) => entry !== session);
          saveSessions();
          renderSessions();
          if (wasCurrent) resetWorkbench();
          showToast(translateText("Session deleted"));
        });
        list.appendChild(item);
      });
    });
  }

  function openSession(session) {
    refinementSequence += 1;
    sessions.forEach((entry) => { entry.current = entry === session; });
    activeSessionName = session.name;
    $("#breadcrumbTitle").textContent = activeSessionName;
    saveSessions();
    renderSessions();
    switchView("translate");
    switchDirection("lean-human");
    $("#targetCard").classList.add("hidden");
    $("#justificationCard").classList.remove("hidden");

    leanInput.value = typeof session.source === "string" ? session.source : "";
    proofMode = ["concise", "standard", "annotated"].includes(session.mode) ? session.mode : "standard";
    $$(".proof-mode-button").forEach((button) => {
      button.classList.toggle("active", button.dataset.proofMode === proofMode);
    });
    $("#justificationModePill").textContent = proofMode.toUpperCase();
    $("#targetModePill").textContent = proofMode.toUpperCase();
    updateLineNumbers();

    const result = session.result;
    if (result?.refined?.theorems?.length) {
      result.mode = proofMode;
      renderExtractionResult(result);
      if (session.presented) presentHumanProof(result);
      showToast(`Opened ${activeSessionName}`);
      return;
    }

    currentProofIr = null;
    currentExtractionResult = null;
    const message = leanInput.value ? "Source loaded. Run extraction to view results." : "This session has no saved content.";
    $("#justificationOutput").innerHTML = `<div class="clarification-empty"><span>◇</span><strong>${escapeHtml(translateText(message))}</strong><small>${escapeHtml(leanInput.value ? "Run the Lean extractor to build a traceable proof." : "")}</small></div>`;
    $("#pipelineStatus").textContent = translateText(message);
    showToast(leanInput.value ? `Opened ${activeSessionName}` : translateText("This session has no saved content."));
  }

  function renderExtractionResult(result) {
    currentExtractionResult = result;
    currentProofIr = result.ir || null;
    const theorems = result.refined?.theorems || [];
    const validation = result.validation || result.refined?.validation || {};
    $("#justificationOutput").innerHTML = theorems.map((theorem, index) => {
      const blocks = Array.isArray(theorem.blocks) ? theorem.blocks : [];
      const warnings = Array.isArray(theorem.warnings) ? theorem.warnings : [];
      return `
        <div class="pipeline-step ${index === 0 ? "active" : "complete"}">
          <span class="step-number">${index + 1}</span>
          <div>
            <strong>${escapeHtml(theorem.header || theorem.name || `Theorem ${index + 1}`)}</strong>
            <small>${escapeHtml(`${blocks.length} proof block${blocks.length === 1 ? "" : "s"} linked to Lean steps.`)}</small>
          </div>
        </div>
        ${warnings.map((warning) => `<div class="obligation-warning"><strong>Open obligation</strong><span>${escapeHtml(typeof warning === "string" ? warning : warning.message || "Proof obligation disclosed.")}</span></div>`).join("")}
      `;
    }).join("") + `
      ${result.used_fallback ? `<div class="obligation-warning"><strong>Deterministic fallback</strong><span>LLM refinement was rejected; validated fallback prose is shown.${result.refined?.fallback_reason ? ` Reason: ${escapeHtml(result.refined.fallback_reason)}` : ""}</span></div>` : ""}
      ${renderValidationDetails(validation)}
      <button type="button" class="primary-button full-width" id="presentHumanProof">Present human proof <span>→</span></button>
    `;

    $("#presentHumanProof").addEventListener("click", () => {
      presentHumanProof(result);
      const activeSession = sessions.find((session) => session.current);
      if (activeSession) {
        activeSession.presented = true;
        saveSessions();
      }
    });
    $("#pipelineStatus").textContent = result.used_fallback ? "Validated fallback ready" : "Justification ready";
    $("#diagnosticStatus").textContent = validation.passed
      ? currentLanguage === "zh"
        ? `✓ Lean 检查通过 · ${validation.warning_count || 0} 条警告`
        : `✓ Lean checked · ${validation.warning_count || 0} warnings`
      : currentLanguage === "zh" ? "⚠ 验证失败" : "⚠ validation failed";
    $("#diagnosticStatus").className = validation.passed ? "success-label" : "warning-label";
  }

  function resetWorkbench() {
    refinementSequence += 1;
    formalizeSessionId = null;
    currentProofIr = null;
    currentExtractionResult = null;
    leanInput.value = "";
    if (humanInput) humanInput.value = "";
    $("#leanDraftOutput").textContent = "";
    $("#formalizationStatus").className = "formalization-status";
    $("#formalizationStatus").replaceChildren(document.createTextNode(translateText("Add a theorem statement, then synthesize a Lean proof.")));
    $("#formalizationFooterStatus").textContent = "Proof not yet synthesized";
    $("#copyGeneratedLeanButton").disabled = true;
    $("#useGeneratedLeanButton").disabled = true;
    updateLineNumbers();
    activeSessionName = "New session";
    $("#breadcrumbTitle").textContent = activeSessionName;
    switchView("translate");
    switchDirection("lean-human");
    $("#targetCard")?.classList.add("hidden");
    $("#justificationCard")?.classList.remove("hidden");
    $("#justificationOutput").innerHTML = "";
    $("#pipelineStatus").textContent = translateText("Waiting for source");
    $("#diagnosticStatus").textContent = translateText("✓ no diagnostics");
    $("#diagnosticStatus").className = "success-label";
    sessions.forEach((entry) => { entry.current = false; });
    saveSessions();
    renderSessions();
  }

  function updateLineNumbers() {
    if (!leanInput) return;
    const count = Math.max(1, leanInput.value.split("\n").length);
    $("#lineNumbers").innerHTML = Array.from({ length: count }, (_, i) => i + 1).join("<br>");
    $("#sourceMeta").textContent = `${count} line${count === 1 ? "" : "s"} · Lean 4`;
  }

  async function translateLean() {
    const source = leanInput.value.trim();
    if (!source) {
      showToast("Add a Lean theorem before translating");
      leanInput.focus();
      return;
    }

    $("#justificationCard").classList.remove("hidden");
    $("#targetCard").classList.add("hidden");
    refinementSequence += 1;
    currentExtractionResult = null;
    const requestedMode = proofMode;
    let extractStage = "Reading extraction cache";
    $("#pipelineStatus").textContent = "Reading extraction cache";
    $("#diagnosticStatus").textContent = "Reading extraction cache";
    $("#diagnosticStatus").className = "";
    $("#translateButton").disabled = true;
    $("#translateButton").textContent = "Reading extraction cache…";
    const extractStageTimer = window.setTimeout(() => {
      extractStage = "Running Lean extraction";
      $("#pipelineStatus").textContent = "Running Lean extraction";
      $("#diagnosticStatus").textContent = "Running Lean extraction";
      $("#translateButton").textContent = "Running Lean extraction…";
    }, 350);
    try {
      const projectDir = $("#leanProjectDir")?.value.trim() || "";
      const body = projectDir
        ? { source, mode: requestedMode, project_dir: projectDir }
        : { source, mode: requestedMode };
      const result = await apiRequest("/api/translate", {
        method: "POST",
        body,
        timeoutMs: 90000
      });
      window.clearTimeout(extractStageTimer);
      if (!result.refined?.theorems?.length) {
        const diagnostic = result.ir?.diagnostics?.find((item) => item.severity === "error");
        throw new Error(
          diagnostic?.message || "The extractor returned no theorem proof blocks."
        );
      }
      result.mode = requestedMode;
      renderExtractionResult(result);
      addSessionFromLean(source, result);
      if (proofMode !== requestedMode) await refineCurrentProof();
    } catch (error) {
      const message = error instanceof Error ? error.message : "Backend translation failed.";
      window.clearTimeout(extractStageTimer);
      if (error?.code === "timeout") {
        const timeoutMessage = `${extractStage} did not finish within 90 seconds.`;
        $("#justificationOutput").innerHTML = `<div class="clarification-empty"><span>!</span><strong>Translation timed out</strong><small>${escapeHtml(timeoutMessage)}</small></div>`;
        $("#pipelineStatus").textContent = timeoutMessage;
        $("#diagnosticStatus").textContent = timeoutMessage;
        $("#diagnosticStatus").className = "warning-label";
        showToast(timeoutMessage);
        $("#translateButton").disabled = false;
        $("#translateButton").textContent = "Extract proof →";
        return;
      }
      $("#justificationOutput").innerHTML = `<div class="clarification-empty"><span>!</span><strong>Translation unavailable</strong><small>${escapeHtml(message)}</small></div>`;
      $("#pipelineStatus").textContent = message;
      $("#diagnosticStatus").textContent = "⚠ validation unavailable";
      $("#diagnosticStatus").className = "warning-label";
      showToast(message);
    } finally {
      $("#translateButton").disabled = false;
      if (!$("#translateButton").textContent.includes("timed out")) {
        $("#translateButton").textContent = "Extract proof →";
      }
    }
  }

  async function refineCurrentProof() {
    const sourceResult = currentExtractionResult;
    if (!sourceResult?.lowered) return;

    const requestedMode = proofMode;
    const requestSequence = ++refinementSequence;
    const wasPresented = !$("#targetCard").classList.contains("hidden");
    try {
      const refinement = await apiRequest("/api/refine", {
        method: "POST",
        body: { lowered: sourceResult.lowered, mode: requestedMode }
      });
      if (
        requestSequence !== refinementSequence ||
        sourceResult !== currentExtractionResult ||
        requestedMode !== proofMode
      ) return;
      if (!refinement.refined?.theorems?.length) {
        throw new Error("The refiner returned no proof blocks.");
      }

      const updatedResult = { ...sourceResult, ...refinement, mode: requestedMode };
      const activeSession = sessions.find((session) => session.current);
      if (activeSession?.result === sourceResult) {
        activeSession.result = updatedResult;
        activeSession.mode = requestedMode;
        saveSessions();
      }
      renderExtractionResult(updatedResult);
      if (wasPresented) presentHumanProof(updatedResult);
    } catch (error) {
      if (requestSequence !== refinementSequence || sourceResult !== currentExtractionResult) return;
      proofMode = sourceResult.mode || "standard";
      $$(".proof-mode-button").forEach((button) => {
        button.classList.toggle("active", button.dataset.proofMode === proofMode);
      });
      $("#justificationModePill").textContent = proofMode.toUpperCase();
      $("#targetModePill").textContent = proofMode.toUpperCase();
      const message = error instanceof Error ? error.message : "Proof refinement failed.";
      $("#pipelineStatus").textContent = "Refinement failed; the previous explanation remains available.";
      showToast(message);
    }
  }

  const validationIssueCopy = {
    unknown_ir_ref: ["Unknown proof-step reference", "The explanation references Lean step IDs that do not exist in the extracted proof."],
    missing_traceability: ["Missing proof-step links", "The proof has extracted steps, but the explanation does not link to any of them."],
    hidden_sorry: ["Unfinished proof not disclosed", "The source contains `sorry` or `admit`, but the explanation does not disclose that the proof is unfinished."],
    uncited_sorry_step: ["Unfinished step not linked", "An unfinished proof step is missing its required source reference."],
    hidden_custom_axiom: ["Custom axiom not disclosed", "The theorem uses a non-standard axiom that is not mentioned in the explanation."],
    dropped_binder: ["Theorem parameter may be missing", "A parameter or hypothesis from the Lean theorem may be omitted from the explanation."],
    missing_theorem: ["Theorem missing from explanation", "A theorem in the Lean source is missing from the generated explanation."],
    hallucinated_tactic: ["Unsupported tactic claim", "The explanation claims a proof method that is not present in the theorem’s Lean steps."],
    uncovered_steps: ["Proof steps not referenced", "Some extracted Lean proof steps are not referenced by the explanation."],
    hidden_unassigned_sorry: ["Unassigned unfinished proof not disclosed", "Unassigned Lean steps contain `sorry` or `admit`, but the explanation does not disclose this."]
  };

  function getValidationIssueCopy(code) {
    if (validationIssueCopy[code]) return validationIssueCopy[code];
    if (code.startsWith("missing_quantifier_")) {
      return ["Quantifier or negation may be unclear", "The source statement includes a quantifier or negation that the explanation may not preserve."];
    }
    return [code.replaceAll("_", " "), "The validator reported a fidelity issue for this proof."];
  }

  function renderValidationDetails(validation) {
    const violations = Array.isArray(validation.violations) ? validation.violations : [];
    const hasIssues = violations.length > 0
      || (validation.error_count || 0) > 0
      || (validation.warning_count || 0) > 0
      || validation.passed === false;
    if (!hasIssues) return "";

    const issueItems = violations.map((violation) => {
      const severity = violation.severity === "error" ? "error" : "warning";
      const [title, explanation] = getValidationIssueCopy(String(violation.code || ""));
      const context = [];
      if (violation.theorem_id) {
        context.push(`<span><b>${translateText("Theorem ID")}:</b> <code>${escapeHtml(violation.theorem_id)}</code></span>`);
      }
      if (Array.isArray(violation.ir_refs) && violation.ir_refs.length) {
        context.push(`<span><b>${translateText("Lean steps")}:</b> <code>${escapeHtml(violation.ir_refs.join(", "))}</code></span>`);
      }
      return `
        <li class="validation-issue ${severity}">
          <div class="validation-issue-heading">
            <span class="validation-severity">${translateText(severity === "error" ? "Error" : "Warning")}</span>
            <strong>${escapeHtml(translateText(title))}</strong>
          </div>
          <p>${escapeHtml(translateText(explanation))}</p>
          ${violation.message ? `<p class="validation-issue-message"><b>${translateText("Validator detail")}:</b> ${escapeHtml(violation.message)}</p>` : ""}
          ${context.length ? `<div class="validation-issue-context">${context.join("")}</div>` : ""}
        </li>
      `;
    }).join("");
    const emptyMessage = violations.length ? "" : `
      <p class="validation-issue-message">${escapeHtml(validation.message || translateText("No detailed findings were returned."))}</p>
    `;

    return `
      <details class="validation-details">
        <summary>${translateText("Validation details")}</summary>
        <p class="validation-details-intro">${translateText("This is a fidelity check, not a Lean compile result. It checks whether the explanation preserves the source proof’s assumptions, theorems, and steps. Errors mean a required check failed; warnings identify details to review.")}</p>
        ${issueItems ? `<ul class="validation-issue-list">${issueItems}</ul>` : emptyMessage}
      </details>
    `;
  }

  function presentHumanProof(result) {
    if (!humanOutput) return;
    const theorems = result.refined?.theorems || [];
    const validation = result.validation || result.refined?.validation || {};
    window.MathJax?.typesetClear?.([humanOutput]);
    const contents = theorems.map((theorem, index) => {
      const blocks = Array.isArray(theorem.blocks) ? theorem.blocks : [];
      const warnings = Array.isArray(theorem.warnings) ? theorem.warnings : [];
      return `
        ${index ? '<div class="proof-divider"></div>' : ""}
        <div class="proof-label">${escapeHtml(theorem.header || theorem.name || `THEOREM ${index + 1}`)}</div>
        ${warnings.map((warning) => `<div class="obligation-warning"><strong>Open obligation</strong><span>${escapeHtml(typeof warning === "string" ? warning : warning.message || "Proof obligation disclosed.")}</span></div>`).join("")}
        ${blocks.map((block) => {
          const references = Array.isArray(block.ir_refs) ? block.ir_refs.join(" ") : "";
          return `<p class="linked-proof-block" data-ir-refs="${escapeHtml(references)}">${formatProofText(block.text || "")}</p>`;
        }).join("")}
      `;
    }).join("");
    humanOutput.innerHTML = contents + renderValidationDetails(validation);
    renderHumanOutputMath();
    $("#targetModePill").textContent = proofMode.toUpperCase();
    $("#justificationCard").classList.add("hidden");
    $("#targetCard").classList.remove("hidden");
    const violations = Array.isArray(validation.violations) ? validation.violations : [];
    const violationCount = validation.error_count ?? violations.filter((item) => item.severity === "error").length;
    const warningCount = validation.warning_count ?? violations.filter((item) => item.severity === "warning").length;
    const validationSummary = currentLanguage === "zh"
      ? `${result.used_fallback ? "回退" : validation.passed ? "通过" : "失败"} · ${violationCount} 个违规项 · ${warningCount} 条警告`
      : `${result.used_fallback ? "FALLBACK" : validation.passed ? "PASS" : "FAIL"} · ${violationCount} violations · ${warningCount} warnings`;
    $("#validationStatus").innerHTML = `<span class="${validation.passed && !result.used_fallback ? "success-dot" : "warning-dot"}"></span> ${validationSummary}`;
    $$(".linked-proof-block", humanOutput).forEach((block) => {
      block.addEventListener("click", () => highlightProofReference(block.dataset.irRefs));
    });
  }

  function highlightProofReference(referenceList) {
    const stepId = String(referenceList || "").split(/\s+/).find(Boolean);
    if (!stepId || !currentProofIr) return;
    const pending = [...(currentProofIr.theorems || []), ...(currentProofIr.unassigned_steps || [])];
    while (pending.length) {
      const step = pending.shift();
      if (step.id === stepId) {
        const span = step.span;
        if (span) {
          const lines = leanInput.value.split("\n");
          const lineOffset = (line) => lines.slice(0, Math.max(0, line - 1)).reduce((total, value) => total + value.length + 1, 0);
          const start = lineOffset(span.start_line) + span.start_col;
          const end = lineOffset(span.end_line) + span.end_col;
          leanInput.focus();
          leanInput.setSelectionRange(start, end);
        }
        const goals = Array.isArray(step.goals_before) ? step.goals_before : [];
        $("#selectedGoal").textContent = goals[0] || step.tactic || stepId;
        return;
      }
      pending.push(...(step.steps || []), ...(step.children || []));
    }
  }

  function addSessionFromLean(source, result) {
    const now = new Date();
    const detail = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    activeSessionName = sessionNameForSource(source);
    $("#breadcrumbTitle").textContent = activeSessionName;
    sessions = [
      { name: activeSessionName, detail, group: "Today", current: true, source, mode: proofMode, result },
      ...sessions.map((session) => ({ ...session, current: false }))
    ].slice(0, 8);
    saveSessions();
    renderSessions();
  }

  function sessionNameForSource(source, fallback = "Untitled proof") {
    const theoremName = String(source).match(
      /^\s*(?:(?:private|protected)\s+)*(?:theorem|lemma)\s+([^\s:(]+)/m
    )?.[1];
    return theoremName || fallback;
  }

  let formalizeSessionId = null;

  async function formalizeHumanStatement(clarifications = {}) {
    const text = humanInput.value.trim();
    const output = $("#leanDraftOutput");
    const status = $("#formalizationStatus");
    const copyButton = $("#copyGeneratedLeanButton");
    const useButton = $("#useGeneratedLeanButton");
    const footerStatus = $("#formalizationFooterStatus");
    const previousOutput = output.textContent;
    let submittedHeaderProposal = null;
    output.textContent = "";
    copyButton.disabled = true;
    useButton.disabled = true;
    const setStatus = (message, className) => {
      status.className = `formalization-status ${className}`;
      status.replaceChildren(document.createTextNode(translateText(message)));
    };

    if (
      !clarifications ||
      typeof clarifications !== "object" ||
      Array.isArray(clarifications) ||
      Object.getPrototypeOf(clarifications) !== Object.prototype
    ) {
      setStatus("Clarification data is invalid. Please try again.", "warning-label");
      return;
    }
    submittedHeaderProposal = Object.entries(clarifications).find(
      ([, answer]) => answer && typeof answer === "object" && answer.kind === "replace_header"
    ) || null;

    if (!text) {
      humanInput.focus();
      setStatus("No statement entered. Add a theorem statement first.", "warning-label");
      return;
    }

    $("#formalizeButton").disabled = true;
    let formalizeStage = Object.keys(clarifications).length
      ? "Checking the header"
      : "Parsing the statement";
    setStatus(formalizeStage === "Checking the header"
      ? "Checking the header…"
      : "Parsing the statement…", "");
    footerStatus.textContent = formalizeStage === "Checking the header"
      ? "Checking the header · not yet verified"
      : "Parsing the statement · not yet verified";
    $("#formalizeButton").textContent = formalizeStage === "Checking the header"
      ? "Checking the header…"
      : "Parsing…";
    const formalizeStageTimer = window.setTimeout(() => {
      if (formalizeStage !== "Synthesizing") {
        formalizeStage = "Synthesizing";
        setStatus("Synthesizing Lean proof…", "");
        footerStatus.textContent = "Synthesizing Lean proof · not yet verified";
        $("#formalizeButton").textContent = "Synthesizing…";
      }
    }, 700);
    try {
      const result = await apiRequest("/api/formalize", {
        method: "POST",
        body: { statement: text, clarifications, ...(formalizeSessionId ? { session_id: formalizeSessionId } : {}) },
        timeoutMs: 90000
      });
      window.clearTimeout(formalizeStageTimer);
      formalizeSessionId = result.session_id || formalizeSessionId;
      const gaps = Array.isArray(result.gaps) ? result.gaps : [];
      const assumptions = Array.isArray(result.assumptions) ? result.assumptions : [];
      if (result.status === "needs_clarification") {
        output.textContent = result.lean_source || "";
        copyButton.disabled = !result.lean_source;
        status.className = "formalization-status warning-label";
        status.replaceChildren();
        const introduction = document.createElement("div");
        const hasHeaderError = gaps.some(
          (gap) => typeof gap === "object" && gap?.category === "header_change_request"
        );
        introduction.textContent = hasHeaderError
          ? "Lean could not verify the generated theorem header. The header is locked for this session and was not changed."
          : "The statement needs clarification before Lean can be generated.";
        status.appendChild(introduction);
        const clarificationList = document.createElement("div");
        clarificationList.className = "clarification-list";
        gaps.forEach((gap, index) => {
          const question = typeof gap === "string" ? gap : gap.question || "Please clarify this detail.";
          const category = typeof gap === "object" && gap ? gap.category || "Clarification" : "Clarification";
          const isHeaderChange = category === "header_change_request";
          const key = typeof gap === "object" && gap ? gap.id || `${category}_${index + 1}` : `clarification_${index + 1}`;
          const card = document.createElement("div");
          card.className = "gap-card";
          const cardHeader = document.createElement("div");
          cardHeader.className = "gap-card-header";
          const categoryLabel = document.createElement("span");
          categoryLabel.className = "gap-category";
          categoryLabel.textContent = category;
          cardHeader.appendChild(categoryLabel);
          card.appendChild(cardHeader);
          const prompt = document.createElement("strong");
          prompt.textContent = question;
          card.appendChild(prompt);

          if (isHeaderChange) {
            const diagnostics = result.validation?.diagnostics || [];
            if (diagnostics.length) {
              const diagnosticList = document.createElement("pre");
              diagnosticList.textContent = diagnostics.map((diagnostic) =>
                `• ${diagnostic.line ? `${diagnostic.line}:${diagnostic.col || 0} ` : ""}${diagnostic.message || "Lean validation failed."}`
              ).join("\n");
              card.appendChild(diagnosticList);
            }
            const suggestion = document.createElement("div");
            suggestion.textContent = "The draft below is the generated header, not an automatic correction. You can apply it as-is or edit it to address the diagnostic. Lean will verify it before proof synthesis.";
            card.appendChild(suggestion);
            const headerInput = document.createElement("textarea");
            headerInput.className = "custom-answer";
            headerInput.value = typeof gap === "object" && gap ? gap.proposed_header || "" : "";
            headerInput.rows = 3;
            headerInput.setAttribute("aria-label", "Proposed replacement Lean header");
            headerInput.spellcheck = false;
            card.appendChild(headerInput);
            const applyHeaderButton = document.createElement("button");
            applyHeaderButton.type = "button";
            applyHeaderButton.className = "secondary-button answer-gaps-button";
            applyHeaderButton.textContent = "Verify and use replacement header";
            applyHeaderButton.addEventListener("click", () => {
              const headerCode = headerInput.value.trim();
              if (!headerCode) {
                showToast("Enter a replacement theorem header first.");
                return;
              }
              formalizeHumanStatement({
                [key]: { kind: "replace_header", header_code: headerCode }
              });
            });
            card.appendChild(applyHeaderButton);
            const editStatementButton = document.createElement("button");
            editStatementButton.type = "button";
            editStatementButton.className = "secondary-button answer-gaps-button";
            editStatementButton.textContent = "Revise original statement instead";
            editStatementButton.addEventListener("click", () => {
              formalizeSessionId = null;
              humanInput.focus();
              humanInput.scrollIntoView({ behavior: "smooth", block: "center" });
            });
            card.appendChild(editStatementButton);
          } else {
            const choices = typeof gap === "object" && gap && Array.isArray(gap.choices) ? gap.choices : [];
            let answer;
            if (choices.length) {
              answer = document.createElement("select");
              answer.className = "custom-answer";
              const placeholder = document.createElement("option");
              placeholder.value = "";
              placeholder.textContent = "Choose an answer";
              answer.appendChild(placeholder);
              choices.forEach((choice) => {
                const option = document.createElement("option");
                option.value = typeof choice === "string" ? choice : choice.value || choice.label || "";
                option.textContent = typeof choice === "string" ? choice : choice.label || choice.value || "";
                answer.appendChild(option);
              });
            } else {
              answer = document.createElement("textarea");
              answer.className = "custom-answer";
              answer.placeholder = "Enter a clarification";
            }
            answer.dataset.gapKey = key;
            answer.setAttribute("aria-label", question);
            card.appendChild(answer);
            if (
              typeof gap === "object" &&
              gap &&
              ["ambiguous_definition", "multiple_mathlib_matches", "unjustified_step"].includes(category)
            ) {
              addLemmaSuggestions(gap, answer, card, text);
            }
          }
          clarificationList.appendChild(card);
        });
        assumptions.forEach((assumption) => {
          const notice = document.createElement("div");
          notice.className = "obligation-warning";
          notice.textContent = `Assumption not added: ${typeof assumption === "string" ? assumption : assumption.description || JSON.stringify(assumption)}`;
          clarificationList.appendChild(notice);
        });
        status.appendChild(clarificationList);
        const answerableGapCount = gaps.filter(
          (gap) => !(typeof gap === "object" && gap?.category === "header_change_request")
        ).length;
        if (answerableGapCount) {
          const submitClarifications = document.createElement("button");
          submitClarifications.type = "button";
          submitClarifications.className = "secondary-button answer-gaps-button";
          submitClarifications.textContent = "Apply this clarification";
          submitClarifications.addEventListener("click", () => {
            const answers = {};
            let hasEmptyAnswer = false;
            $$("[data-gap-key]", clarificationList).forEach((field) => {
              const answer = field.value.trim();
              if (!answer) hasEmptyAnswer = true;
              else answers[field.dataset.gapKey] = answer;
            });
            if (hasEmptyAnswer || !Object.keys(answers).length) {
              showToast("Answer each clarification before continuing.");
              return;
            }
            formalizeHumanStatement(answers);
          });
          status.appendChild(submitClarifications);
        } else if (!hasHeaderError) {
          const nextStep = document.createElement("div");
          nextStep.textContent = "Assumptions must be stated in the theorem before continuing.";
          status.appendChild(nextStep);
        }
        footerStatus.textContent = "Waiting for clarification";
        return;
      }

      output.textContent = result.lean_source || "";
      const validation = result.validation || {};
      if (result.verified) {
        setStatus("Lean proof verified by the Lean checker.", "success-label");
        footerStatus.textContent = "Lean verified";
        useButton.disabled = false;
      } else if (["validation_failed", "proof_generation_blocked"].includes(result.status)) {
        const diagnostics = (validation.diagnostics || []).map((diagnostic) =>
          `• ${diagnostic.line ? `${diagnostic.line}:${diagnostic.col || 0} ` : ""}${diagnostic.message || "Lean validation failed."}`
        );
        const blockedByGuardrail = result.status === "proof_generation_blocked";
        setStatus([
          blockedByGuardrail ? "Proof generation blocked by safety checks." : "Lean rejected this proof.",
          ...(diagnostics.length ? diagnostics : [validation.message || "Lean validation failed."])
        ].join("\n"), "warning-label");
        footerStatus.textContent = blockedByGuardrail ? "Proof synthesis blocked" : "Lean validation failed";
      } else {
        setStatus(validation.message || "Proof generated but Lean validation is unavailable; do not treat it as verified.", "warning-label");
        footerStatus.textContent = "Not verified · Lean unavailable";
      }
      copyButton.disabled = !result.lean_source;
    } catch (error) {
      const message = error instanceof Error ? translateText(error.message) : "Backend request failed.";
      window.clearTimeout(formalizeStageTimer);
      if (error?.code === "timeout") {
        const timeoutMessage = `${formalizeStage} did not finish within 90 seconds.`;
        setStatus(timeoutMessage, "warning-label");
        footerStatus.textContent = "Formalization timed out";
        showToast(timeoutMessage);
        $("#formalizeButton").disabled = false;
        $("#formalizeButton").textContent = "Generate Lean";
        return;
      }
      setStatus(message, "warning-label");
      footerStatus.textContent = "Proof not yet synthesized";
      showToast(message);
      if (submittedHeaderProposal) {
        output.textContent = previousOutput;
        const [gapId, proposal] = submittedHeaderProposal;
        const replacementInput = document.createElement("textarea");
        replacementInput.className = "custom-answer";
        replacementInput.value = String(proposal.header_code || "");
        replacementInput.setAttribute("aria-label", "Proposed replacement Lean header");
        replacementInput.spellcheck = false;
        const retryHeaderButton = document.createElement("button");
        retryHeaderButton.type = "button";
        retryHeaderButton.className = "secondary-button answer-gaps-button";
        retryHeaderButton.textContent = "Edit and retry replacement header";
        retryHeaderButton.addEventListener("click", () => {
          formalizeHumanStatement({
            [gapId]: {
              kind: "replace_header",
              header_code: replacementInput.value
            }
          });
        });
        status.append(replacementInput, retryHeaderButton);
      }
    } finally {
      $("#formalizeButton").disabled = false;
      $("#formalizeButton").textContent = "Generate Lean";
    }
  }

  async function addLemmaSuggestions(gap, answer, card, statement) {
    const query = String(gap.trigger_text || gap.question || statement || "").trim();
    if (!query) return;

    const panel = document.createElement("div");
    const heading = document.createElement("small");
    heading.className = "gap-category";
    heading.textContent = translateText("Suggested lemmas");
    const message = document.createElement("small");
    message.textContent = translateText("Searching the Lean declaration index…");
    const list = document.createElement("div");
    list.className = "suggestion-list";
    panel.append(heading, message, list);
    card.appendChild(panel);

    try {
      const result = await apiRequest(
        `/api/env/search?q=${encodeURIComponent(query)}&limit=8&kind=theorem`
      );
      if (!panel.isConnected) return;
      const suggestions = Array.isArray(result.results)
        ? result.results.filter((item) => item?.is_theorem === true || item?.kind === "theorem")
        : [];
      if (!suggestions.length) {
        message.textContent = result.note
          ? `Lemma suggestions unavailable: ${result.note}`
          : translateText("No matching lemmas found.");
        return;
      }

      message.textContent = "";
      suggestions.forEach((suggestion) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "suggestion-option";
        const name = document.createElement("span");
        name.textContent = suggestion.name;
        const detail = document.createElement("small");
        detail.textContent = suggestion.signature || suggestion.module || "";
        button.append(name, detail);
        button.addEventListener("click", () => {
          if (answer instanceof HTMLSelectElement) {
            let option = Array.from(answer.options).find((item) => item.value === suggestion.name);
            if (!option) {
              option = document.createElement("option");
              option.value = suggestion.name;
              option.textContent = suggestion.name;
              answer.appendChild(option);
            }
            answer.value = suggestion.name;
          } else {
            answer.value = suggestion.name;
          }
          answer.dispatchEvent(new Event("input", { bubbles: true }));
          answer.dispatchEvent(new Event("change", { bubbles: true }));
          list.querySelectorAll(".suggestion-option").forEach((item) => {
            const selected = item === button;
            item.classList.toggle("selected", selected);
            item.setAttribute("aria-pressed", String(selected));
          });
        });
        button.setAttribute("aria-pressed", "false");
        list.appendChild(button);
      });
    } catch (error) {
      if (!panel.isConnected) return;
      const detail = error instanceof Error ? error.message : "Lemma search failed.";
      message.textContent = `Lemma suggestions unavailable: ${detail}`;
    }
  }

  function switchDirection(direction) {
    const humanToLean = direction === "human-lean";
    $("#leanToHumanPanel").classList.toggle("hidden", humanToLean);
    $("#humanToLeanPanel").classList.toggle("hidden", !humanToLean);
    $("#proofModeSelector").classList.toggle("hidden", humanToLean);
    $$(".direction-button").forEach((button) => {
      const active = button.dataset.direction === direction;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
  }

  function switchView(viewName) {
    const translateView = $("#translateView");
    const syncView = $("#syncView");
    if (!translateView || !syncView) return;
    translateView.classList.toggle("hidden", viewName !== "translate");
    syncView.classList.toggle("hidden", viewName !== "sync");
    $$(".nav-item").forEach((item) => item.classList.toggle("active", item.dataset.view === viewName));
  }

  function prepareSyncSetup(prefillFromWorkbench = false) {
    activeSyncWorkspace = null;
    activeSyncRoundtrip = null;
    syncSetupInProgress = true;
    setSyncLoading(false);
    if (prefillFromWorkbench || !syncSetupInitialized) {
      $("#syncLeanSourceInput").value = leanInput?.value.trim() || "";
      $("#syncHumanSourceInput").value = humanOutput?.innerText.trim() || "";
      syncSetupInitialized = true;
    }
    $("#syncSetup").classList.remove("hidden");
    $("#syncWorkspacePanel").classList.add("hidden");
    $("#cancelSyncSetupButton").classList.toggle("hidden", !localStorage.getItem(SYNC_WORKSPACE_STORAGE_KEY));
    $("#syncSetupMessage").textContent = "";
  }

  async function enterSyncView() {
    switchView("sync");
    if (syncSetupInProgress) return;
    const workspaceId = localStorage.getItem(SYNC_WORKSPACE_STORAGE_KEY);
    if (!workspaceId) {
      prepareSyncSetup();
      return;
    }
    $("#syncSetup").classList.add("hidden");
    $("#syncWorkspacePanel").classList.add("hidden");
    setSyncLoading(true, "Loading workspace…");
    try {
      await loadSyncWorkspace(workspaceId);
    } catch (error) {
      setSyncLoading(false);
      if (error.status === 404) {
        prepareSyncSetup();
      } else {
        $("#syncSetup").classList.remove("hidden");
        $("#syncWorkspacePanel").classList.add("hidden");
        $("#syncSetupMessage").textContent = error.message;
      }
      showToast(error instanceof Error ? error.message : "Backend request failed.");
    }
  }

  async function createSyncWorkspace() {
    const leanText = $("#syncLeanSourceInput").value.trim();
    const humanText = $("#syncHumanSourceInput").value.trim();
    if (!leanText) {
      $("#syncSetupMessage").textContent = translateText("Lean source is required to create a linked workspace.");
      return;
    }
    const button = $("#initializeSyncButton");
    button.disabled = true;
    setSyncLoading(true, "Creating workspace…");
    try {
      const workspace = await apiRequest("/api/sync/init", {
        method: "POST",
        body: { lean_text: leanText, human_text: humanText }
      });
      localStorage.setItem(SYNC_WORKSPACE_STORAGE_KEY, workspace.workspace_id);
      syncSetupInitialized = true;
      renderSyncWorkspace(workspace);
      showToast("Workspace created");
    } catch (error) {
      $("#syncSetupMessage").textContent = error instanceof Error ? error.message : "Backend request failed.";
      showToast($("#syncSetupMessage").textContent);
    } finally {
      setSyncLoading(false);
      button.disabled = false;
    }
  }

  async function loadSyncWorkspace(workspaceId = activeSyncWorkspace?.workspace_id, showLoading = true) {
    const id = workspaceId || localStorage.getItem(SYNC_WORKSPACE_STORAGE_KEY);
    if (!id) return;
    if (showLoading) setSyncLoading(true, "Loading workspace…");
    try {
      const workspace = await apiRequest(`/api/sync/${encodeURIComponent(id)}`);
      localStorage.setItem(SYNC_WORKSPACE_STORAGE_KEY, workspace.workspace_id);
      renderSyncWorkspace(workspace);
    } finally {
      if (showLoading) setSyncLoading(false);
    }
  }

  function renderSyncWorkspace(workspace) {
    activeSyncWorkspace = workspace;
    activeSyncRoundtrip = null;
    syncSetupInProgress = false;
    setSyncLoading(false);
    $("#syncSetup").classList.add("hidden");
    $("#syncWorkspacePanel").classList.remove("hidden");
    $("#syncWorkspaceMessage").textContent = "";

    const status = String(workspace.status || "synced");
    const statusPill = $("#syncStatusPill");
    statusPill.textContent = translateText(status.replaceAll("_", " "));
    statusPill.className = `sync-status-pill status-${status.replace(/[^a-z0-9_-]/gi, "")}`;
    $("#syncVersionLabel").textContent = `Version ${workspace.sync_version}`;
    $("#syncWorkspaceId").textContent = workspace.workspace_id;

    const metrics = workspace.metrics || {};
    $("#syncMetrics").innerHTML = [
      [translateText("Theorems updated"), metrics.theorems_updated || 0],
      [translateText("Theorems skipped"), metrics.theorems_skipped || 0],
      [translateText("Lean checks"), metrics.lean_checks_last_sync || 0],
      [translateText("LLM calls"), metrics.llm_calls_last_sync || 0]
    ].map(([label, value]) => `<div><strong>${escapeHtml(value)}</strong><small>${escapeHtml(label)}</small></div>`).join("");

    $("#syncHumanEditor").value = workspace.human_text || "";
    syncHumanProofView = "preview";
    setSyncHumanProofView(syncHumanProofView);
    renderSyncHumanPreview();
    $("#syncLeanEditor").value = workspace.lean_text || "";
    const links = Array.isArray(workspace.links) ? workspace.links : [];
    const linkSummary = links.length
      ? `${links.length} theorem${links.length === 1 ? "" : "s"} · ${links.filter((link) => link.status === "synced").length} synced`
      : "No linked theorem blocks yet.";
    $("#syncHumanLinkSummary").textContent = linkSummary;
    $("#syncLeanLinkSummary").textContent = linkSummary;
    renderSyncSnapshots(workspace.snapshots || []);
    renderSyncConflicts(workspace.conflicts || []);
    renderSyncGaps(workspace.clarification_session?.gaps || []);
    renderSyncSuggestions(workspace.style_suggestions || []);
    renderSyncAlerts(workspace.alerts || []);
    renderSyncRoundtrip();
    updateSyncSaveButtons();
  }

  function setSyncHumanProofView(mode) {
    syncHumanProofView = mode === "edit" ? "edit" : "preview";
    $("#syncHumanEditorPane").classList.toggle("hidden", syncHumanProofView !== "edit");
    $("#syncHumanPreview").classList.toggle("hidden", syncHumanProofView !== "preview");
    if (syncHumanProofView !== "preview") $("#syncMathStatus").classList.add("hidden");
    $$("[data-human-view]").forEach((button) => {
      const active = button.dataset.humanView === syncHumanProofView;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    if (syncHumanProofView === "preview") renderSyncHumanPreview();
  }

  function formatHumanInline(text) {
    const mathPattern = /(\$\$[\s\S]*?\$\$|\$[^$\n]+\$|\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\])/g;
    const mathSegmentPattern = /^(?:\$\$[\s\S]*\$\$|\$[^$\n]+\$|\\\([\s\S]*\\\)|\\\[[\s\S]*\\\])$/;
    return text.split(mathPattern).map((part) => {
      if (mathSegmentPattern.test(part)) return escapeHtml(part);
      return escapeHtml(part)
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\*([^*\n]+)\*/g, "<em>$1</em>")
        .replace(/\n/g, "<br>");
    }).join("");
  }

  function renderHumanMarkdown(source) {
    const lines = source.replace(/\r\n?/g, "\n").split("\n");
    const blocks = [];
    let paragraph = [];
    const flushParagraph = () => {
      if (paragraph.length) {
        blocks.push(`<p>${formatHumanInline(paragraph.join("\n"))}</p>`);
        paragraph = [];
      }
    };

    for (let index = 0; index < lines.length; index += 1) {
      const line = lines[index];
      if (!line.trim()) {
        flushParagraph();
        continue;
      }
      if (/^\s*```/.test(line)) {
        flushParagraph();
        const code = [];
        index += 1;
        while (index < lines.length && !/^\s*```\s*$/.test(lines[index])) {
          code.push(lines[index]);
          index += 1;
        }
        blocks.push(`<pre><code>${escapeHtml(code.join("\n"))}</code></pre>`);
        continue;
      }
      const mathEnvironment = line.match(/^\s*\\begin\{(equation\*?|align\*?|gather\*?|multline\*?|displaymath)\}/);
      if (/^\s*(\$\$|\\\[)/.test(line) || mathEnvironment) {
        flushParagraph();
        const math = [line];
        const environmentEnd = mathEnvironment ? `\\end{${mathEnvironment[1]}}` : "";
        const closesMath = (candidate) => /^\s*(\$\$|\\\])\s*$/.test(candidate);
        const completeMath = /^\s*\$\$.*\$\$\s*$/.test(line) || /^\s*\\\[.*\\\]\s*$/.test(line);
        const completeEnvironment = Boolean(environmentEnd && line.includes(environmentEnd));
        if (!completeMath && !completeEnvironment) {
          index += 1;
          while (index < lines.length) {
            math.push(lines[index]);
            if (closesMath(lines[index]) || (environmentEnd && lines[index].includes(environmentEnd))) break;
            index += 1;
          }
        }
        const mathSource = math.join("\n");
        blocks.push(`<div class="sync-display-math">${escapeHtml(mathSource)}</div>`);
        continue;
      }
      const heading = line.match(/^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$/);
      if (heading) {
        flushParagraph();
        const level = heading[1].length;
        blocks.push(`<h${level}>${formatHumanInline(heading[2])}</h${level}>`);
        continue;
      }
      if (/^\s*[-*+]\s+/.test(line)) {
        flushParagraph();
        const items = [];
        while (index < lines.length && /^\s*[-*+]\s+/.test(lines[index])) {
          items.push(`<li>${formatHumanInline(lines[index].replace(/^\s*[-*+]\s+/, ""))}</li>`);
          index += 1;
        }
        index -= 1;
        blocks.push(`<ul>${items.join("")}</ul>`);
        continue;
      }
      if (/^\s*\d+[.)]\s+/.test(line)) {
        flushParagraph();
        const items = [];
        while (index < lines.length && /^\s*\d+[.)]\s+/.test(lines[index])) {
          items.push(`<li>${formatHumanInline(lines[index].replace(/^\s*\d+[.)]\s+/, ""))}</li>`);
          index += 1;
        }
        index -= 1;
        blocks.push(`<ol>${items.join("")}</ol>`);
        continue;
      }
      if (/^\s*>\s?/.test(line)) {
        flushParagraph();
        const quote = [];
        while (index < lines.length && /^\s*>\s?/.test(lines[index])) {
          quote.push(formatHumanInline(lines[index].replace(/^\s*>\s?/, "")));
          index += 1;
        }
        index -= 1;
        blocks.push(`<blockquote>${quote.join("<br>")}</blockquote>`);
        continue;
      }
      paragraph.push(line);
    }
    flushParagraph();
    return blocks.join("");
  }

  function renderSyncHumanPreview() {
    const preview = $("#syncHumanPreview");
    const source = $("#syncHumanEditor").value;
    window.MathJax?.typesetClear?.([preview]);
    preview.innerHTML = source.trim()
      ? renderHumanMarkdown(source)
      : `<p class="sync-preview-empty">${escapeHtml(translateText("No human proof text to preview."))}</p>`;

    const mathStatus = $("#syncMathStatus");
    if (!containsMathNotation(source)) {
      mathStatus.classList.add("hidden");
      return;
    }
    if (typeof window.MathJax?.typesetPromise !== "function") {
      mathStatus.textContent = translateText(mathRendererLoadComplete
        ? "Mathematical notation could not be rendered."
        : "Math renderer is loading…");
      mathStatus.classList.remove("hidden");
      return;
    }

    mathStatus.classList.add("hidden");
    window.MathJax.typesetPromise([preview]).catch((error) => {
      console.error("MathJax could not render the human proof.", error);
      mathStatus.textContent = translateText("Mathematical notation could not be rendered.");
      mathStatus.classList.remove("hidden");
    });
  }

  function renderSyncSnapshots(snapshots) {
    const select = $("#syncRollbackVersion");
    const options = [...snapshots].reverse();
    select.innerHTML = options.length
      ? options.map((snapshot) =>
        `<option value="${escapeHtml(snapshot.sync_version)}">v${escapeHtml(snapshot.sync_version)} · ${escapeHtml(snapshot.reason || "snapshot")}</option>`
      ).join("")
      : `<option value="">${escapeHtml(translateText("No snapshots available."))}</option>`;
    $("#syncRollbackButton").disabled = options.length === 0;
  }

  function renderSyncConflicts(conflicts) {
    const open = conflicts.filter((conflict) => conflict.status === "open");
    $("#syncConflictCount").textContent = String(open.length);
    $("#syncConflicts").innerHTML = open.length ? open.map((conflict) => `
      <article class="sync-conflict" data-conflict-id="${escapeHtml(conflict.conflict_id)}">
        <strong>${escapeHtml(conflict.theorem_name)}</strong>
        <details><summary>${escapeHtml(translateText("Base human"))}</summary><pre>${escapeHtml(conflict.base_human_block)}</pre></details>
        <details><summary>${escapeHtml(translateText("Human version"))}</summary><pre>${escapeHtml(conflict.human_block)}</pre></details>
        <details><summary>${escapeHtml(translateText("Base Lean"))}</summary><pre>${escapeHtml(conflict.base_lean_block)}</pre></details>
        <details><summary>${escapeHtml(translateText("Lean version"))}</summary><pre>${escapeHtml(conflict.lean_block)}</pre></details>
        <div class="sync-action-row">
          <button class="secondary-button" data-sync-action="resolve-conflict" data-resolution="keep_human">${escapeHtml(translateText("Keep human"))}</button>
          <button class="secondary-button" data-sync-action="resolve-conflict" data-resolution="keep_lean">${escapeHtml(translateText("Keep Lean"))}</button>
        </div>
        <label>${escapeHtml(translateText("Manual human block"))}<textarea data-manual-human>${escapeHtml(conflict.human_block)}</textarea></label>
        <label>${escapeHtml(translateText("Manual Lean block"))}<textarea data-manual-lean>${escapeHtml(conflict.lean_block)}</textarea></label>
        <button class="primary-button" data-sync-action="resolve-conflict" data-resolution="merge_manual">${escapeHtml(translateText("Apply manual merge"))}</button>
      </article>
    `).join("") : `<p class="sync-empty-state">${escapeHtml(translateText("No open conflicts."))}</p>`;
  }

  function renderSyncGaps(gaps) {
    const open = gaps.filter((gap) => gap.status === "open");
    $("#syncGapCount").textContent = String(open.length);
    $("#syncGaps").innerHTML = open.length ? open.map((gap) => {
      const options = Array.isArray(gap.options) ? gap.options : [];
      const choices = options.length ? `
        <select class="sync-gap-choice">
          <option value="">${escapeHtml(translateText("Choose an answer"))}</option>
          ${options.map((option) => `<option value="${escapeHtml(option.id)}">${escapeHtml(option.label)}</option>`).join("")}
        </select>
      ` : "";
      const freeText = gap.allow_free_text || !options.length
        ? `<textarea class="sync-gap-free-text" placeholder="${escapeHtml(translateText("Enter a clarification"))}"></textarea>`
        : "";
      return `
        <article class="sync-gap" data-gap-id="${escapeHtml(gap.id)}">
          <span class="sync-gap-category">${escapeHtml(gap.category)}</span>
          <strong>${escapeHtml(gap.question)}</strong>
          ${choices}${freeText}
          <button class="primary-button" data-sync-action="resolve-gap">${escapeHtml(translateText("Resolve gap"))}</button>
        </article>
      `;
    }).join("") : `<p class="sync-empty-state">${escapeHtml(translateText("No open clarifications."))}</p>`;
  }

  function renderSyncSuggestions(suggestions) {
    const pending = suggestions.filter((suggestion) => suggestion.status === "pending");
    $("#syncSuggestionCount").textContent = String(pending.length);
    $("#syncSuggestions").innerHTML = pending.length ? pending.map((suggestion) => `
      <article class="sync-suggestion">
        <strong>${escapeHtml(suggestion.rule_key)}</strong>
        <p>${escapeHtml(suggestion.current_value)} → <b>${escapeHtml(suggestion.suggested_value)}</b></p>
        <small>${escapeHtml(suggestion.evidence)}</small>
        <div class="sync-action-row">
          <button class="secondary-button" data-sync-action="style-suggestion" data-suggestion-id="${escapeHtml(suggestion.suggestion_id)}" data-suggestion-status="accept">${escapeHtml(translateText("Accept"))}</button>
          <button class="secondary-button" data-sync-action="style-suggestion" data-suggestion-id="${escapeHtml(suggestion.suggestion_id)}" data-suggestion-status="dismiss">${escapeHtml(translateText("Dismiss"))}</button>
        </div>
      </article>
    `).join("") : `<p class="sync-empty-state">${escapeHtml(translateText("No pending style suggestions."))}</p>`;
  }

  function renderSyncAlerts(alerts) {
    const latest = [...alerts].reverse();
    $("#syncAlertCount").textContent = String(alerts.length);
    $("#syncAlerts").innerHTML = latest.length ? latest.slice(0, 12).map((alert) => `
      <article class="sync-alert severity-${escapeHtml(alert.severity)}">
        <strong>${escapeHtml(String(alert.code || "").replaceAll("_", " "))}${alert.theorem_name ? ` · ${escapeHtml(alert.theorem_name)}` : ""}</strong>
        <p>${escapeHtml(alert.message)}</p>
      </article>
    `).join("") : `<p class="sync-empty-state">${escapeHtml(translateText("No proof integrity alerts."))}</p>`;
  }

  function renderSyncRoundtrip() {
    const panel = $("#syncRoundtripReport");
    if (!activeSyncRoundtrip) {
      panel.classList.add("hidden");
      panel.innerHTML = "";
      return;
    }
    panel.classList.remove("hidden");
    const passed = Boolean(activeSyncRoundtrip.passed);
    const issues = Array.isArray(activeSyncRoundtrip.issues) ? activeSyncRoundtrip.issues : [];
    panel.innerHTML = `
      <div class="sync-panel-heading"><h2>${escapeHtml(translateText(passed ? "Roundtrip passed" : "Roundtrip found issues"))}</h2><span>${escapeHtml(activeSyncRoundtrip.issue_count || 0)}</span></div>
      ${issues.length ? `<ul>${issues.map((issue) => `<li><strong>${escapeHtml(issue.code)}</strong> · ${escapeHtml(issue.message)}</li>`).join("")}</ul>` : `<p>${escapeHtml(translateText("No roundtrip issues."))}</p>`}
    `;
  }

  function updateSyncSaveButtons() {
    if (!activeSyncWorkspace) return;
    $("#syncSaveHumanButton").disabled = $("#syncHumanEditor").value === activeSyncWorkspace.human_text;
    $("#syncSaveLeanButton").disabled = $("#syncLeanEditor").value === activeSyncWorkspace.lean_text;
  }

  async function saveSyncEdit(side) {
    if (!activeSyncWorkspace) return;
    const workspaceId = activeSyncWorkspace.workspace_id;
    const text = side === "human" ? $("#syncHumanEditor").value : $("#syncLeanEditor").value;
    try {
      const workspace = await apiRequest(`/api/sync/${encodeURIComponent(workspaceId)}/edit`, {
        method: "POST",
        body: { side, text, expected_sync_version: activeSyncWorkspace.sync_version }
      });
      renderSyncWorkspace(workspace);
      showToast("Workspace updated");
    } catch (error) {
      if (error.status === 409) {
        await loadSyncWorkspace(workspaceId, false);
        $("#syncWorkspaceMessage").textContent = translateText("Workspace changed elsewhere. Latest version reloaded.");
        return;
      }
      throw error;
    }
  }

  async function handleSyncAction(event) {
    const button = event.target instanceof Element ? event.target.closest("[data-sync-action]") : null;
    if (!button || !activeSyncWorkspace || syncActionInProgress) return;
    const workspaceId = activeSyncWorkspace.workspace_id;
    const action = button.dataset.syncAction;
    const loadingMessages = {
      "save-human": "Saving human edits…",
      "save-lean": "Saving Lean edits…",
      roundtrip: "Checking roundtrip…",
      rollback: "Restoring snapshot…",
      "resolve-conflict": "Resolving conflict…",
      "resolve-gap": "Resolving clarification…",
      "style-suggestion": "Updating style…",
      refresh: "Loading workspace…"
    };
    syncActionInProgress = true;
    setSyncLoading(true, loadingMessages[action] || "Updating workspace…");
    $("#syncWorkspaceMessage").textContent = "";
    try {
      if (action === "save-human" || action === "save-lean") {
        await saveSyncEdit(action === "save-human" ? "human" : "lean");
      } else if (action === "refresh") {
        await loadSyncWorkspace(workspaceId, false);
      } else if (action === "roundtrip") {
        activeSyncRoundtrip = await apiRequest(`/api/sync/${encodeURIComponent(workspaceId)}/roundtrip`);
        renderSyncRoundtrip();
      } else if (action === "rollback") {
        const targetVersion = Number($("#syncRollbackVersion").value);
        if (!Number.isInteger(targetVersion)) return;
        const workspace = await apiRequest(`/api/sync/${encodeURIComponent(workspaceId)}/rollback`, {
          method: "POST",
          body: { target_sync_version: targetVersion }
        });
        renderSyncWorkspace(workspace);
        showToast("Workspace restored");
      } else if (action === "resolve-conflict") {
        const conflictCard = button.closest(".sync-conflict");
        const resolution = button.dataset.resolution;
        const body = { conflict_id: conflictCard.dataset.conflictId, resolution };
        if (resolution === "merge_manual") {
          body.manual_human = conflictCard.querySelector("[data-manual-human]").value;
          body.manual_lean = conflictCard.querySelector("[data-manual-lean]").value;
        }
        const workspace = await apiRequest(`/api/sync/${encodeURIComponent(workspaceId)}/resolve`, { method: "POST", body });
        renderSyncWorkspace(workspace);
      } else if (action === "resolve-gap") {
        const gapCard = button.closest(".sync-gap");
        const choice = gapCard.querySelector(".sync-gap-choice")?.value || "";
        const freeText = gapCard.querySelector(".sync-gap-free-text")?.value.trim() || "";
        const answer = freeText || choice;
        if (!answer) {
          showToast("Choose an answer or enter a clarification.");
          return;
        }
        const workspace = await apiRequest(`/api/sync/${encodeURIComponent(workspaceId)}/resolve`, {
          method: "POST",
          body: { gap_id: gapCard.dataset.gapId, answer }
        });
        renderSyncWorkspace(workspace);
      } else if (action === "style-suggestion") {
        const result = await apiRequest(`/api/sync/${encodeURIComponent(workspaceId)}/style-suggestion`, {
          method: "POST",
          body: {
            suggestion_id: button.dataset.suggestionId,
            action: button.dataset.suggestionStatus
          }
        });
        if (result.style) syncStyleProfileFromApi(result.style);
        renderSyncWorkspace(result.workspace);
        showToast(button.dataset.suggestionStatus === "accept" ? "Style suggestion applied" : "Style suggestion dismissed");
      }
    } catch (error) {
      $("#syncWorkspaceMessage").textContent = error instanceof Error ? error.message : "Backend request failed.";
      showToast($("#syncWorkspaceMessage").textContent);
    } finally {
      syncActionInProgress = false;
      setSyncLoading(false);
    }
  }

  function syncStyleProfileFromApi(style) {
    const profile = {
      expositionOrder: style.exposition_order || "match_lean",
      layout: style.layout || "flowing_paragraphs",
      signposting: style.lemma_signposting || "explicit",
      customNotes: Array.isArray(style.custom_notes) ? style.custom_notes.join("\n") : ""
    };
    localStorage.setItem("proofflow_style_profile", JSON.stringify(profile));
    $("#expositionOrder").value = profile.expositionOrder;
    $("#layoutSelect").value = profile.layout;
    $("#signpostingSelect").value = profile.signposting;
    $("#customNotes").value = profile.customNotes;
  }

  function switchMode(modeName) {
    $$(".mode-button").forEach((button) => button.classList.toggle("active", button.dataset.mode === modeName));
    $("#leanHumanPanel")?.classList.toggle("hidden", modeName !== "lean-human");
    $("#humanLeanPanel")?.classList.toggle("hidden", modeName !== "human-lean");
  }

  async function copyText(text, label) {
    try {
      await navigator.clipboard.writeText(text);
      showToast(`${label} copied`);
    } catch {
      const textarea = document.createElement("textarea");
      textarea.value = text;
      textarea.style.position = "fixed";
      textarea.style.opacity = "0";
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      textarea.remove();
      showToast(`${label} copied`);
    }
  }

  function setLanguage(language) {
    currentLanguage = language === "zh" ? "zh" : "en";
    document.documentElement.lang = currentLanguage === "zh" ? "zh-CN" : "en";
    localStorage.setItem("proofflow_language", currentLanguage);
    $$(".language-button").forEach((button) => {
      const active = button.dataset.language === currentLanguage;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    renderSessions();
    translateTextTree();
  }

  $("#newSessionButton")?.addEventListener("click", () => {
    resetWorkbench();
    showToast("New session created");
  });

  $$(".nav-item").forEach((button) => {
    button.addEventListener("click", () => {
      if (button.dataset.view === "sync") enterSyncView();
      else switchView(button.dataset.view);
    });
  });
  $$(".direction-button").forEach((button) => {
    button.addEventListener("click", () => switchDirection(button.dataset.direction));
  });
  $$(".mode-button").forEach((button) => {
    button.addEventListener("click", () => switchMode(button.dataset.mode));
  });

  leanInput?.addEventListener("input", () => {
    refinementSequence += 1;
    currentProofIr = null;
    currentExtractionResult = null;
    updateLineNumbers();
  });
  $("#loadExampleButton")?.addEventListener("click", () => {
    leanInput.value = exampleLean;
    refinementSequence += 1;
    currentProofIr = null;
    currentExtractionResult = null;
    $("#leanSourceName").textContent = "example.lean";
    updateLineNumbers();
    showToast("Example loaded");
  });
  function recordOpenedFile(file, source) {
    const fileLabel = file.name.replace(/\.[^.]+$/, "") || "Untitled proof";
    activeSessionName = sessionNameForSource(source, fileLabel);
    $("#breadcrumbTitle").textContent = activeSessionName;
    sessions = [
      { name: activeSessionName, detail: "Opened just now", group: "Today", current: true, source, mode: proofMode },
      ...sessions.map((session) => ({ ...session, current: false }))
    ].slice(0, 8);
    saveSessions();
    renderSessions();
    showToast(`${file.name} loaded`);
  }
  async function loadUploadedFile(event, acceptedExtensions, onLoad) {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;
    const extension = file.name.toLowerCase().slice(file.name.lastIndexOf("."));
    if (!acceptedExtensions.includes(extension)) {
      showToast(acceptedExtensions.length === 1
        ? `Choose a ${acceptedExtensions[0]} file`
        : "Choose a .lean, .md, or .tex file");
      input.value = "";
      return;
    }
    let source;
    try {
      source = await file.text();
    } catch {
      showToast("The selected file could not be read.");
      return;
    } finally {
      input.value = "";
    }
    onLoad(source, file);
    recordOpenedFile(file, source);
  }
  const leanProjectDirInput = $("#leanProjectDir");
  if (leanProjectDirInput) {
    leanProjectDirInput.value = localStorage.getItem("proofflow_lean_project_dir") || "";
    leanProjectDirInput.addEventListener("input", () => {
      const value = leanProjectDirInput.value.trim();
      if (value) localStorage.setItem("proofflow_lean_project_dir", value);
      else localStorage.removeItem("proofflow_lean_project_dir");
    });
  }
  $("#leanFileInput")?.addEventListener("change", (event) => {
    loadUploadedFile(event, [".lean"], (source, file) => {
      leanInput.value = source;
      refinementSequence += 1;
      currentProofIr = null;
      currentExtractionResult = null;
      $("#leanSourceName").textContent = file.name;
      updateLineNumbers();
    });
  });
  $("#humanFileInput")?.addEventListener("change", (event) => {
    loadUploadedFile(event, [".md", ".markdown", ".tex", ".latex"], (source) => {
      humanInput.value = source;
      humanInput.dispatchEvent(new Event("input", { bubbles: true }));
    });
  });

  $("#translateButton")?.addEventListener("click", translateLean);
  $("#formalizeButton")?.addEventListener("click", () => formalizeHumanStatement());
  humanInput?.addEventListener("input", () => {
    formalizeSessionId = null;
    $("#leanDraftOutput").textContent = "";
    $("#formalizationStatus").className = "formalization-status";
    $("#formalizationStatus").replaceChildren(document.createTextNode(translateText("Add a theorem statement, then synthesize a Lean proof.")));
    $("#formalizationFooterStatus").textContent = "Proof not yet synthesized";
    $("#copyGeneratedLeanButton").disabled = true;
    $("#useGeneratedLeanButton").disabled = true;
  });
  $("#copyGeneratedLeanButton")?.addEventListener("click", () => {
    copyText($("#leanDraftOutput").textContent, "Lean proof");
  });
  $("#useGeneratedLeanButton")?.addEventListener("click", () => {
    leanInput.value = $("#leanDraftOutput").textContent;
    updateLineNumbers();
    switchDirection("lean-human");
    translateLean();
  });
  $("#copyHumanButton")?.addEventListener("click", () => copyText(humanOutput?.innerText || "", "Human proof"));
  $("#copyLeanButton")?.addEventListener("click", () => copyText(leanInput.value || leanOutput?.innerText || "", "Lean source"));

  $$(".proof-mode-button").forEach((button) => {
    button.addEventListener("click", () => {
      proofMode = button.dataset.proofMode;
      $$(".proof-mode-button").forEach((node) => node.classList.toggle("active", node === button));
      $("#justificationModePill").textContent = proofMode.toUpperCase();
      showToast(`${proofMode[0].toUpperCase()}${proofMode.slice(1)} mode selected`);
      void refineCurrentProof();
    });
  });

  $("#backToJustification")?.addEventListener("click", () => {
    $("#targetCard").classList.add("hidden");
    $("#justificationCard").classList.remove("hidden");
    const activeSession = sessions.find((session) => session.current);
    if (activeSession) {
      activeSession.presented = false;
      saveSessions();
    }
  });

  $("#profileButton")?.addEventListener("click", () => $("#styleDrawer").classList.remove("hidden"));
  $("#closeDrawer")?.addEventListener("click", () => $("#styleDrawer").classList.add("hidden"));
  $("#learnAboutButton")?.addEventListener("click", () => $("#learnDrawer").classList.remove("hidden"));
  $("#closeLearnDrawer")?.addEventListener("click", () => $("#learnDrawer").classList.add("hidden"));
  const nicknameInput = $("#nicknameInput");
  const savedNickname = localStorage.getItem("proofflow_nickname") || "Guest";
  if (nicknameInput) nicknameInput.value = savedNickname;
  applyNickname(savedNickname);
  nicknameInput?.addEventListener("input", () => {
    const nickname = nicknameInput.value;
    applyNickname(nickname);
  });
  $("#saveStyleButton")?.addEventListener("click", async () => {
    const nickname = nicknameInput.value.trim() || "Guest";
    localStorage.setItem("proofflow_nickname", nickname);
    const profile = {
      expositionOrder: $("#expositionOrder").value,
      layout: $("#layoutSelect").value,
      signposting: $("#signpostingSelect").value,
      customNotes: $("#customNotes").value
    };
    localStorage.setItem("proofflow_style_profile", JSON.stringify(profile));
    const drawerNote = $("#styleDrawer .drawer-note");
    try {
      await apiRequest("/api/style", {
        method: "PUT",
        body: {
          exposition_order: profile.expositionOrder,
          layout: profile.layout,
          lemma_signposting: profile.signposting,
          custom_notes: profile.customNotes.split(/\r?\n/).map((note) => note.trim()).filter(Boolean)
        }
      });
      $("#styleDrawer").classList.add("hidden");
      if (drawerNote) drawerNote.textContent = "Your profile is stored locally in this browser.";
      showToast("Style profile saved");
      void refineCurrentProof();
    } catch (error) {
      const message = error instanceof Error ? translateText(error.message) : "Backend style profile could not be saved.";
      if (drawerNote) drawerNote.textContent = `Saved in this browser, but backend sync failed: ${message}`;
      showToast(message);
    }
  });

  try {
    const profile = JSON.parse(localStorage.getItem("proofflow_style_profile") || "null");
    if (profile) {
      $("#expositionOrder").value = profile.expositionOrder || "match_lean";
      $("#layoutSelect").value = profile.layout || "flowing_paragraphs";
      $("#signpostingSelect").value = profile.signposting || "explicit";
      $("#customNotes").value = profile.customNotes || "";
    }
  } catch {}

  async function loadBackendStyleProfile() {
    try {
      const styleResponse = await apiRequest("/api/style");
      const profile = styleResponse.profile || styleResponse;
      $("#expositionOrder").value = profile.exposition_order || "match_lean";
      $("#layoutSelect").value = profile.layout || "flowing_paragraphs";
      $("#signpostingSelect").value = profile.lemma_signposting || "explicit";
      $("#customNotes").value = Array.isArray(profile.custom_notes) ? profile.custom_notes.join("\n") : "";
      localStorage.setItem(
        "proofflow_style_profile",
        JSON.stringify({
          expositionOrder: $("#expositionOrder").value,
          layout: $("#layoutSelect").value,
          signposting: $("#signpostingSelect").value,
          customNotes: $("#customNotes").value,
        })
      );
    } catch (error) {
      const savedProfile = localStorage.getItem("proofflow_style_profile");
      if (savedProfile) {
        try {
          const localProfile = JSON.parse(savedProfile);
          $("#expositionOrder").value = localProfile.expositionOrder || "match_lean";
          $("#layoutSelect").value = localProfile.layout || "flowing_paragraphs";
          $("#signpostingSelect").value = localProfile.signposting || "explicit";
          $("#customNotes").value = String(localProfile.customNotes || "");
        } catch {
          // Ignore corrupted local cache and surface backend error below.
        }
      }
      const message = error instanceof Error ? translateText(error.message) : "Backend style profile could not be loaded.";
      const drawerNote = $("#styleDrawer .drawer-note");
      if (drawerNote) drawerNote.textContent = message;
      showToast(message);
    }
  }

  $(".dismiss-button")?.addEventListener("click", (event) => event.currentTarget.closest(".guardrail-banner").remove());
  $("#docsButton")?.addEventListener("click", () => showToast("Documentation is available in the workspace"));
  $(".icon-button[title='Refresh']")?.addEventListener("click", () => {
    sessions = loadSessions();
    renderSessions();
    showToast("Recent sessions refreshed");
  });

  $("#createSyncButton")?.addEventListener("click", () => prepareSyncSetup(true));
  $("#syncFromExampleButton")?.addEventListener("click", loadSyncExample);
  $("#cancelSyncSetupButton")?.addEventListener("click", () => {
    syncSetupInProgress = false;
    enterSyncView();
  });
  $("#initializeSyncButton")?.addEventListener("click", createSyncWorkspace);
  $("#syncWorkspacePanel")?.addEventListener("click", handleSyncAction);
  $$("[data-human-view]").forEach((button) => {
    button.addEventListener("click", () => setSyncHumanProofView(button.dataset.humanView));
  });
  $("#syncHumanEditor")?.addEventListener("input", () => {
    updateSyncSaveButtons();
    if (syncHumanProofView === "preview") renderSyncHumanPreview();
  });
  $("#syncLeanEditor")?.addEventListener("input", updateSyncSaveButtons);
  window.addEventListener("load", () => {
    mathRendererLoadComplete = true;
    if (syncHumanProofView === "preview") renderSyncHumanPreview();
    if (!$("#targetCard").classList.contains("hidden")) renderHumanOutputMath();
  });

  function loadSyncExample() {
    $("#syncLeanSourceInput").value = exampleLean;
    $("#syncHumanSourceInput").value = [
      "## Theorem add_comm_example",
      "For natural numbers a and b, addition is commutative: a + b = b + a.",
      "",
      "## Theorem double_zero",
      "For every natural number n, adding n to itself gives twice n: n + n = 2 × n."
    ].join("\n");
    $("#syncSetupMessage").textContent = "";
    syncSetupInitialized = true;
  }

  document.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventEventDefault?.();
      event.preventDefault();
      $("#newSessionButton")?.click();
    }
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
      event.preventDefault();
      if (!$("#humanToLeanPanel").classList.contains("hidden")) formalizeHumanStatement();
      else translateLean();
    }
  });

  $$(".language-button").forEach((button) => {
    button.addEventListener("click", () => setLanguage(button.dataset.language));
  });

  $("#sidebarCollapseButton")?.addEventListener("click", () => {
    const collapsed = document.body.classList.toggle("sidebar-collapsed");
    localStorage.setItem("lean_assistant_sidebar_collapsed", String(collapsed));
    $("#sidebarCollapseButton").textContent = collapsed ? "◨" : "◧";
    $("#sidebarCollapseButton").title = collapsed ? "Expand sidebar" : "Collapse sidebar";
  });
  if (localStorage.getItem("lean_assistant_sidebar_collapsed") === "true") {
    document.body.classList.add("sidebar-collapsed");
    $("#sidebarCollapseButton").textContent = "◨";
    $("#sidebarCollapseButton").title = "Expand sidebar";
  }

  const pageObserver = new MutationObserver(() => translateTextTree());
  pageObserver.observe(document.body, { childList: true, characterData: true, subtree: true });

  renderSessions();
  updateLineNumbers();
  setLanguage(currentLanguage);
  checkBackendHealth();
  loadBackendStyleProfile();
})();
