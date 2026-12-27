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
    "The backend proposes Lean from your statement, asks about missing details, and only marks code verified after a Lean check.": "后端会根据陈述生成 Lean 草稿、询问缺失信息，并且只有通过 Lean 检查后才标记为已验证。",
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
    "Add a theorem statement, then generate a Lean draft.": "请输入定理陈述，然后生成 Lean 草稿。",
    "Draft only · not kernel-verified": "仅为草稿 · 未经内核验证",
    "The statement needs clarification before Lean can be generated.": "生成 Lean 前需要补充陈述中的信息。",
    "Choose an answer": "请选择答案",
    "Enter a clarification": "输入补充信息",
    "Apply this clarification": "应用此澄清",
    "Answer each clarification before continuing.": "请先回答所有澄清问题。",
    "Lean draft verified by the Lean checker.": "Lean 检查器已验证此草稿。",
    "Lean rejected this draft.": "Lean 未通过此草稿。",
    "Draft generated but Lean validation is unavailable; do not treat it as verified.": "草稿已生成，但 Lean 验证不可用；请勿将其视为已验证。",
    "Generating a Lean draft and checking for missing details…": "正在生成 Lean 草稿并检查缺失信息…",
    "Assumptions must be stated in the theorem before continuing.": "继续前，请在定理陈述中明确写出所需假设。",
    "Backend request failed.": "后端请求失败。",
    "Backend style profile could not be saved.": "后端风格配置保存失败。",
    "Backend style profile could not be loaded.": "后端风格配置读取失败。",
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
    "Lean draft copied": "Lean 草稿已复制",
    "Unsupported theorem statement": "定理陈述暂不支持",
    "Lean source": "Lean 源码",
    "Load example": "加载示例",
    "Upload .lean": "上传 .lean",
    "Translate proof": "翻译证明",
    "Human proof": "人类证明",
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
    "Lean 4 source": "Lean 4 源码",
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
    "No sync workspace yet": "尚无同步工作区",
    "Start with a Lean file and its human explanation to get linked edits, conflict resolution, and roundtrip checks.": "从 Lean 文件及其自然语言说明开始，实现关联编辑、冲突解决和往返检查。",
    "Use the example proof": "使用示例证明",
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
    "Nickname": "昵称",
    "Edit nickname": "编辑昵称",
    "Enter a nickname": "请输入昵称",
    "Guest": "访客",
    "Close profile": "关闭资料",
    "Close learn about": "关闭了解更多",
    "Collapse sidebar": "收起边栏",
    "Expand sidebar": "展开边栏",
    "Rename session": "重命名会话",
    "Select an extraction step": "选择一个提取步骤",
    "no diagnostics": "无诊断",
    "✓ no diagnostics": "✓ 无诊断",
    "Copy Lean": "复制 Lean",
    "Copy human proof": "复制人类证明",
    "Back to justification": "返回论证判断",
    "PASS": "通过",
    "0 violations": "0 个违规",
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
    "Proof integrity is on": "证明完整性保护已开启",
    "and custom axioms remain visible. Human blocks stay linked to Lean IR step IDs.": "和自定义公理始终可见。自然语言段落仍关联 Lean IR 步骤编号。",
    "fall back": "回退",
    "Workspace ready": "工作区已就绪",
    "The example Lean and human proof are staged for linked editing.": "示例 Lean 和自然语言证明已准备好进行关联编辑。",
    "Example proof staged": "示例证明已准备好",
    "Session renamed": "会话已重命名",
    "Human proof copied": "人类证明已复制",
    "Lean source copied": "Lean 源码已复制",
    "What this workbench does": "了解这个工作台的功能",
    "ABOUT THIS WORKBENCH": "关于这个工作台",
    "A bridge between formal proof and readable reasoning.": "在形式化证明与可读推理之间搭建桥梁。",
    "Extract Lean spans": "提取 Lean 片段",
    "Parse theorem declarations, tactic steps, goals, and source locations.": "解析定理声明、策略步骤、目标和源码位置。",
    "Justify every step": "论证每一步",
    "Compare proof goals before and after each tactic, keeping evidence traceable.": "比较每个策略执行前后的证明目标，保持证据可追踪。",
    "Present human proof": "呈现人类证明",
    "Turn Lean structure into clear, concise, or annotated natural-language explanations.": "将 Lean 结构转化为清晰、简洁或带注释的自然语言说明。",
    "Preserve integrity": "保持证明完整性",
    "Surface": "显示",
    "and custom axioms instead of hiding incomplete proof.": "和自定义公理，而不会隐藏未完成的证明。",
    "Draft Lean from human statements": "从自然语言陈述生成 Lean 草稿",
    "Turn explicitly typed Nat or Int linear equalities into Lean drafts without inferring assumptions.": "将明确声明 Nat 或 Int 类型的线性等式转换为 Lean 草稿，不会推断假设。",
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
    "Refresh": "刷新",
    "Untitled proof": "未命名证明",
    "Local session": "本地会话",
    "Just now": "刚刚",
    "Example loaded": "示例已加载",
    "Style profile saved": "风格配置已保存",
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
    "Workspace ready": "工作区已就绪",
    "The example Lean and human proof are staged for linked editing.": "示例 Lean 和自然语言证明已准备好进行关联编辑。",
    "Example proof staged": "示例证明已准备好",
    "Human proof copied": "人类证明已复制",
    "Lean source copied": "Lean 源码已复制",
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

  function translateText(value) {
    if (typeof value !== "string") return value;
    const trimmed = value.trim();
    const leading = value.slice(0, value.indexOf(trimmed));
    const trailing = value.slice(value.indexOf(trimmed) + trimmed.length);
    if (currentLanguage === "zh") {
      return leading + (translations[trimmed] || trimmed) + trailing;
    }
    const reverse = Object.fromEntries(Object.entries(translations).map(([en, zh]) => [zh, en]));
    return leading + (reverse[trimmed] || trimmed) + trailing;
  }

  const textNodeOriginals = new WeakMap();

  function translateTextTree(root = document) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach((node) => {
      if (node.parentElement?.closest("script, style, code, pre")) return;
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

  let sessions = loadSessions();
  let activeSessionName = "New session";
  let proofMode = "standard";
  let currentProofIr = null;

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

  async function apiRequest(path, { method = "GET", body } = {}) {
    const options = { method, headers: { Accept: "application/json" } };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    const response = await fetch(`${API_BASE}${path}`, options);
    let result;
    try {
      result = await response.json();
    } catch {
      throw new Error(`Backend returned an invalid response (${response.status}).`);
    }
    if (!response.ok) {
      const errorMessage = typeof result.error === "string" ? result.error : result.error?.message;
      throw new Error(errorMessage || `Backend request failed (${response.status}).`);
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

  function saveSessions() {
    localStorage.setItem("proofflow_sessions", JSON.stringify(sessions.slice(0, 8)));
  }

  function renderSessions() {
    const list = $("#sessionList");
    if (!list) return;
    list.replaceChildren();

    const items = sessions.length
      ? sessions
      : [{ name: "Untitled proof", detail: "Just now", current: true }];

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
      if (session.current) {
        item.classList.add("current");
      }
      const firstWord = firstSessionWord(session.name);
      item.innerHTML = `
        <button type="button" class="session-open"><span class="session-name" data-session-icon="${escapeHtml(nicknameInitial(firstWord))}">${escapeHtml(firstWord)}</span><small>${escapeHtml(session.detail || "Local session")}</small></button>
        <button type="button" class="session-edit" title="Rename session" aria-label="Rename session">•••</button>
      `;
      $(".session-open", item).addEventListener("click", () => {
        $$(".session-item").forEach((node) => node.classList.remove("current"));
        item.classList.add("current");
        activeSessionName = session.name;
        $("#breadcrumbTitle").textContent = activeSessionName;
        showToast(`Opened ${activeSessionName}`);
      });
      $(".session-edit", item).addEventListener("click", (event) => {
        event.stopPropagation();
        const nextName = window.prompt(currentLanguage === "zh" ? "重命名会话" : "Rename session", session.name);
        if (!nextName?.trim()) return;
        const previousName = session.name;
        if (!sessions.length) sessions = [{ name: nextName.trim(), detail: session.detail || "Local session", current: true }];
        else session.name = nextName.trim();
        if (!sessions.length) activeSessionName = nextName.trim();
        else if (activeSessionName === previousName || session.current) activeSessionName = nextName.trim();
        $("#breadcrumbTitle").textContent = activeSessionName;
        saveSessions();
        renderSessions();
        showToast(currentLanguage === "zh" ? "会话已重命名" : "Session renamed");
      });
      list.appendChild(item);
      });
    });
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
    $("#pipelineStatus").textContent = "Validating and extracting Lean source";
    $("#diagnosticStatus").textContent = "Checking with Lean";
    $("#diagnosticStatus").className = "";
    $("#translateButton").disabled = true;
    try {
      const result = await apiRequest("/api/translate", {
        method: "POST",
        body: { source, mode: proofMode }
      });
      currentProofIr = result.ir || null;
      const theorems = result.refined?.theorems || [];
      const validation = result.validation || result.refined?.validation || {};
      if (!theorems.length) throw new Error("The extractor returned no theorem proof blocks.");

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
        <button type="button" class="primary-button full-width" id="presentHumanProof">Present human proof <span>→</span></button>
      `;

      $("#presentHumanProof").addEventListener("click", () => presentHumanProof(result));
      $("#pipelineStatus").textContent = result.used_fallback ? "Validated fallback ready" : "Justification ready";
      $("#diagnosticStatus").textContent = validation.passed
        ? currentLanguage === "zh"
          ? `✓ Lean 检查通过 · ${validation.warning_count || 0} 条警告`
          : `✓ Lean checked · ${validation.warning_count || 0} warnings`
        : currentLanguage === "zh" ? "⚠ 验证失败" : "⚠ validation failed";
      $("#diagnosticStatus").className = validation.passed ? "success-label" : "warning-label";
      addSessionFromLean(source);
    } catch (error) {
      const message = error instanceof Error ? error.message : "Backend translation failed.";
      $("#justificationOutput").innerHTML = `<div class="clarification-empty"><span>!</span><strong>Translation unavailable</strong><small>${escapeHtml(message)}</small></div>`;
      $("#pipelineStatus").textContent = message;
      $("#diagnosticStatus").textContent = "⚠ validation unavailable";
      $("#diagnosticStatus").className = "warning-label";
      showToast(message);
    } finally {
      $("#translateButton").disabled = false;
    }
  }

  function presentHumanProof(result) {
    if (!humanOutput) return;
    const theorems = result.refined?.theorems || [];
    const validation = result.validation || result.refined?.validation || {};
    const contents = theorems.map((theorem, index) => {
      const blocks = Array.isArray(theorem.blocks) ? theorem.blocks : [];
      const warnings = Array.isArray(theorem.warnings) ? theorem.warnings : [];
      return `
        ${index ? '<div class="proof-divider"></div>' : ""}
        <div class="proof-label">${escapeHtml(theorem.header || theorem.name || `THEOREM ${index + 1}`)}</div>
        ${warnings.map((warning) => `<div class="obligation-warning"><strong>Open obligation</strong><span>${escapeHtml(typeof warning === "string" ? warning : warning.message || "Proof obligation disclosed.")}</span></div>`).join("")}
        ${blocks.map((block) => {
          const references = Array.isArray(block.ir_refs) ? block.ir_refs.join(" ") : "";
          return `<p class="linked-proof-block" data-ir-refs="${escapeHtml(references)}">${escapeHtml(block.text || "")}</p>`;
        }).join("")}
      `;
    }).join("");
    humanOutput.innerHTML = contents;
    $("#targetModePill").textContent = proofMode.toUpperCase();
    $("#justificationCard").classList.add("hidden");
    $("#targetCard").classList.remove("hidden");
    const violationCount = validation.error_count || 0;
    const warningCount = validation.warning_count || 0;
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

  function addSessionFromLean(source) {
    const now = new Date();
    const detail = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    const firstName = (source.match(/theorem\s+([A-Za-z0-9_']+)/) || [])[1];
    activeSessionName = firstName ? `Proof · ${firstName}` : "Lean translation";
    $("#breadcrumbTitle").textContent = activeSessionName;
    sessions = [
      { name: activeSessionName, detail, group: "Today", current: true },
      ...sessions.map((session) => ({ ...session, current: false }))
    ].slice(0, 8);
    saveSessions();
    renderSessions();
  }

  let formalizeSessionId = null;

  async function formalizeHumanStatement(clarifications = {}) {
    const text = humanInput.value.trim();
    const output = $("#leanDraftOutput");
    const status = $("#formalizationStatus");
    const copyButton = $("#copyGeneratedLeanButton");
    const useButton = $("#useGeneratedLeanButton");
    const footerStatus = $("#formalizationFooterStatus");
    output.textContent = "";
    copyButton.disabled = true;
    useButton.disabled = true;
    const setStatus = (message, className) => {
      status.className = `formalization-status ${className}`;
      status.replaceChildren(document.createTextNode(translateText(message)));
    };

    if (!text) {
      humanInput.focus();
      setStatus("No statement entered. Add a theorem statement first.", "warning-label");
      return;
    }

    $("#formalizeButton").disabled = true;
    setStatus("Generating a Lean draft and checking for missing details…", "");
    footerStatus.textContent = "Draft only · not kernel-verified";
    try {
      const result = await apiRequest("/api/formalize", {
        method: "POST",
        body: { statement: text, clarifications, ...(formalizeSessionId ? { session_id: formalizeSessionId } : {}) }
      });
      formalizeSessionId = result.session_id || formalizeSessionId;
      const gaps = Array.isArray(result.gaps) ? result.gaps : [];
      const assumptions = Array.isArray(result.assumptions) ? result.assumptions : [];
      if (result.status === "needs_clarification") {
        status.className = "formalization-status warning-label";
        status.replaceChildren();
        const introduction = document.createElement("div");
        introduction.textContent = "The statement needs clarification before Lean can be generated.";
        status.appendChild(introduction);
        const clarificationList = document.createElement("div");
        clarificationList.className = "clarification-list";
        gaps.forEach((gap, index) => {
          const question = typeof gap === "string" ? gap : gap.question || "Please clarify this detail.";
          const category = typeof gap === "object" && gap ? gap.category || "Clarification" : "Clarification";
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
          clarificationList.appendChild(card);
        });
        assumptions.forEach((assumption) => {
          const notice = document.createElement("div");
          notice.className = "obligation-warning";
          notice.textContent = `Assumption not added: ${typeof assumption === "string" ? assumption : assumption.description || JSON.stringify(assumption)}`;
          clarificationList.appendChild(notice);
        });
        status.appendChild(clarificationList);
        if (gaps.length) {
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
            formalizeHumanStatement({ ...clarifications, ...answers });
          });
          status.appendChild(submitClarifications);
        } else {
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
        setStatus("Lean draft verified by the Lean checker.", "success-label");
        footerStatus.textContent = "Lean verified";
        useButton.disabled = false;
      } else if (result.status === "validation_failed") {
        const diagnostics = (validation.diagnostics || []).map((diagnostic) =>
          `• ${diagnostic.line ? `${diagnostic.line}:${diagnostic.col || 0} ` : ""}${diagnostic.message || "Lean validation failed."}`
        );
        setStatus(["Lean rejected this draft.", ...diagnostics].join("\n"), "warning-label");
        footerStatus.textContent = "Lean validation failed";
      } else {
        setStatus(validation.message || "Draft generated but Lean validation is unavailable; do not treat it as verified.", "warning-label");
        footerStatus.textContent = "Not verified · Lean unavailable";
      }
      copyButton.disabled = !result.lean_source;
    } catch (error) {
      const message = error instanceof Error ? translateText(error.message) : "Backend request failed.";
      setStatus(message, "warning-label");
      footerStatus.textContent = "Draft only · not kernel-verified";
      showToast(message);
    } finally {
      $("#formalizeButton").disabled = false;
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
    leanInput.value = "";
    if (humanInput) humanInput.value = "";
    $("#leanDraftOutput").textContent = "";
    $("#formalizationStatus").className = "formalization-status";
    $("#formalizationStatus").replaceChildren(document.createTextNode(translateText("Add a theorem statement, then generate a Lean draft.")));
    $("#formalizationFooterStatus").textContent = "Draft only · not kernel-verified";
    $("#copyGeneratedLeanButton").disabled = true;
    $("#useGeneratedLeanButton").disabled = true;
    updateLineNumbers();
    activeSessionName = "New session";
    $("#breadcrumbTitle").textContent = activeSessionName;
    switchView("translate");
    switchDirection("lean-human");
    switchMode("lean-human");
    $("#targetCard")?.classList.add("hidden");
    $("#justificationCard")?.classList.remove("hidden");
    showToast("New session created");
  });

  $$(".nav-item").forEach((button) => {
    button.addEventListener("click", () => switchView(button.dataset.view));
  });
  $$(".direction-button").forEach((button) => {
    button.addEventListener("click", () => switchDirection(button.dataset.direction));
  });
  $$(".mode-button").forEach((button) => {
    button.addEventListener("click", () => switchMode(button.dataset.mode));
  });

  leanInput?.addEventListener("input", () => {
    currentProofIr = null;
    updateLineNumbers();
  });
  $("#loadExampleButton")?.addEventListener("click", () => {
    leanInput.value = exampleLean;
    updateLineNumbers();
    showToast("Example loaded");
  });
  $("#leanFileInput")?.addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".lean")) {
      showToast("Choose a .lean file");
      event.target.value = "";
      return;
    }
    leanInput.value = await file.text();
    updateLineNumbers();
    activeSessionName = file.name;
    $("#breadcrumbTitle").textContent = activeSessionName;
    sessions = [
      { name: file.name, detail: "Opened just now", group: "Today", current: true },
      ...sessions.map((session) => ({ ...session, current: false }))
    ].slice(0, 8);
    saveSessions();
    renderSessions();
    showToast(`${file.name} loaded`);
  });

  $("#translateButton")?.addEventListener("click", translateLean);
  $("#formalizeButton")?.addEventListener("click", formalizeHumanStatement);
  humanInput?.addEventListener("input", () => {
    $("#leanDraftOutput").textContent = "";
    $("#formalizationStatus").className = "formalization-status";
    $("#formalizationStatus").replaceChildren(document.createTextNode(translateText("Add a theorem statement, then generate a Lean draft.")));
    $("#formalizationFooterStatus").textContent = "Draft only · not kernel-verified";
    $("#copyGeneratedLeanButton").disabled = true;
    $("#useGeneratedLeanButton").disabled = true;
  });
  $("#copyGeneratedLeanButton")?.addEventListener("click", () => {
    copyText($("#leanDraftOutput").textContent, "Lean draft");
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
    });
  });

  $("#backToJustification")?.addEventListener("click", () => {
    $("#targetCard").classList.add("hidden");
    $("#justificationCard").classList.remove("hidden");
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
      const savedProfile = localStorage.getItem("proofflow_style_profile");
      if (savedProfile) {
        const localProfile = JSON.parse(savedProfile);
        await apiRequest("/api/style", {
          method: "PUT",
          body: {
              exposition_order: localProfile.expositionOrder || "match_lean",
              layout: localProfile.layout || "flowing_paragraphs",
              lemma_signposting: localProfile.signposting || "explicit",
              custom_notes: String(localProfile.customNotes || "").split(/\r?\n/).map((note) => note.trim()).filter(Boolean)
          }
        });
        return;
      }
      const styleResponse = await apiRequest("/api/style");
      const profile = styleResponse.profile || styleResponse;
      $("#expositionOrder").value = profile.exposition_order || "match_lean";
      $("#layoutSelect").value = profile.layout || "flowing_paragraphs";
      $("#signpostingSelect").value = profile.lemma_signposting || "explicit";
      $("#customNotes").value = Array.isArray(profile.custom_notes) ? profile.custom_notes.join("\n") : "";
    } catch (error) {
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

  $("#createSyncButton")?.addEventListener("click", () => {
    $(".sync-empty").innerHTML = `
      <div class="empty-icon">↔</div>
      <h2>Workspace ready</h2>
      <p>The example Lean and human proof are staged for linked editing.</p>
      <button class="secondary-button" id="syncFromExampleButton">Use the example proof</button>
    `;
    $("#syncFromExampleButton").addEventListener("click", loadSyncExample);
  });
  $("#syncFromExampleButton")?.addEventListener("click", loadSyncExample);

  function loadSyncExample() {
    leanInput.value = exampleLean;
    humanInput.value = "For all natural numbers a and b, a + b = b + a.";
    updateLineNumbers();
    switchView("translate");
    switchMode("lean-human");
    showToast("Example proof staged");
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
