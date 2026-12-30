#!/usr/bin/env node
/**
 * MOGO 两前端同源文件一致性校验（Shared Parity）
 *
 * 背景：admin-web 与 user-web 是两个独立的 Vue 工程。纯展示工具曾靠"两份副本"
 * 复用，代价是漂移：只改一端时另一端会静默落后。2026-12 起，高频重复的 4 个
 * 组件与 tableActionIcons 已抽到根 packages/shared-ui 单例，两端通过
 * @mogo/shared-ui vite alias 引用；本脚本保留对"仍以双份副本存在"的文件对的
 * 字节校验，另校验 packages 单例存在且两端无遗留副本。
 *
 * 本脚本把"必须逐字节相同"的文件对登记成清单，逐对比对内容哈希：
 *   - 已登记文件对内容不一致 → [error]
 *   - 已登记文件对在某一端缺失 → [error]（文件被改名/移动后清单过期）
 *   - 两端已 100% 相同但未登记     → [warn]（应登记，否则后续漂移无人察觉）
 *
 * 判定口径：只登记"设计上就应完全相同"的文件（纯工具函数、共享展示组件）。
 * 业务语义不同、只是恰好同名的文件不登记——登记会产生无意义的强制同步。
 *
 * 用法：
 *   node scripts/check_web_shared_parity.mjs           # 报告模式，始终退出 0
 *   node scripts/check_web_shared_parity.mjs --strict  # 有 error 时退出 1（供 CI 使用）
 *   node scripts/check_web_shared_parity.mjs --json    # 机器可读输出
 *   node scripts/check_web_shared_parity.mjs --list    # 只打印已登记清单
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const APP_ROOTS = ['apps/admin-web/src', 'apps/user-web/src'];

/**
 * 两端必须逐字节相同的文件对。路径相对仓库根。
 * label 用于报告，说明这对文件为什么必须同步。
 */
const SHARED_PAIRS = [
  {
    label: '懒加载可见性组合式函数',
    admin: 'apps/admin-web/src/composables/useLazyReveal.ts',
    user: 'apps/user-web/src/composables/useLazyReveal.ts',
  },
  {
    label: '表格动作定义（动作键与语义）',
    admin: 'apps/admin-web/src/utils/tableActions.ts',
    user: 'apps/user-web/src/utils/tableActions.ts',
  },
  {
    label: '工作流章节结构定义',
    admin: 'apps/admin-web/src/views/skills/workflowSectionStructure.ts',
    user: 'apps/user-web/src/components/workflowSectionStructure.ts',
  },
  {
    label: '工作流文本推断规则（关键字到章节的映射）',
    admin: 'apps/admin-web/src/locales/workflowTextInferenceRules.ts',
    user: 'apps/user-web/src/locales/workflowTextInferenceRules.ts',
  },
  {
    label: 'Skill 脚本插件编排（生成/修复/校验流程与错误提示）',
    admin: 'apps/admin-web/src/views/skills/useSkillScriptPlugin.ts',
    user: 'apps/user-web/src/components/useSkillScriptPlugin.ts',
  },
  {
    label: 'Skill 安装错误映射（错误码到可读文案）',
    admin: 'apps/admin-web/src/views/skills/skillInstallError.ts',
    user: 'apps/user-web/src/components/skills/skillInstallError.ts',
  },
  {
    label: '工作流默认配置本地化（源文本翻译）',
    admin: 'apps/admin-web/src/views/skills/workflowDefaultLocale.ts',
    user: 'apps/user-web/src/components/workflowDefaultLocale.ts',
  },
  {
    label: '工作流下拉选项与内容形式建议（中英文案必须一致）',
    admin: 'apps/admin-web/src/locales/workflowSelectOptions.ts',
    user: 'apps/user-web/src/locales/workflowSelectOptions.ts',
  },
  {
    label: 'PDF.js 懒加载与 worker 配置',
    admin: 'apps/admin-web/src/utils/pdfjs.ts',
    user: 'apps/user-web/src/utils/pdfjs.ts',
  },
  {
    label: '状态标签语义档映射（状态到 mg-status 色调）',
    admin: 'apps/admin-web/src/composables/mgStatus.ts',
    user: 'apps/user-web/src/composables/mgStatus.ts',
  },
  {
    label: '原生文件预览的 markdown 分块与高亮定位',
    admin: 'apps/admin-web/src/composables/useMarkdownPreviewBlocks.ts',
    user: 'apps/user-web/src/composables/useMarkdownPreviewBlocks.ts',
  },
  {
    label: '客户端 UUID 生成（RFC 4122 v4，双端同源纯函数）',
    admin: 'apps/admin-web/src/utils/clientUuid.ts',
    user: 'apps/user-web/src/utils/clientUuid.ts',
  },
  {
    label: '插件安装对话框（在线安装/本地上传，i18n 命名空间 plugins.*）',
    admin: 'apps/admin-web/src/components/plugins/PluginInstallDialog.vue',
    user: 'apps/user-web/src/components/plugins/PluginInstallDialog.vue',
  },
  {
    label: '插件可用性状态标签与诊断弹层（i18n 命名空间 plugins.availability.*）',
    admin: 'apps/admin-web/src/components/plugins/PluginAvailability.vue',
    user: 'apps/user-web/src/components/plugins/PluginAvailability.vue',
  },
  {
    label: '技能包详情卡片（i18n 命名空间 skills.detail.*）',
    admin: 'apps/admin-web/src/components/skills/SkillPackageDetails.vue',
    user: 'apps/user-web/src/components/skills/SkillPackageDetails.vue',
  },
  {
    label: 'MCP 工具启用校验与确认文案（i18n 命名空间 toolActivation.*）',
    admin: 'apps/admin-web/src/utils/toolActivation.ts',
    user: 'apps/user-web/src/utils/toolActivation.ts',
  },
  {
    label: '技能包来源文案映射（i18n 命名空间 skills.detail.source_*）',
    admin: 'apps/admin-web/src/components/skills/skillSourceLabel.ts',
    user: 'apps/user-web/src/components/skills/skillSourceLabel.ts',
  },
  {
    label: '技能安装错误文案映射 components 副本（i18n 键 skills.install_*）',
    admin: 'apps/admin-web/src/components/skills/skillInstallError.ts',
    user: 'apps/user-web/src/components/skills/skillInstallError.ts',
  },
  {
    label: '客户端分页组合式函数（切片 + 页码钳制）',
    admin: 'apps/admin-web/src/composables/useClientPagination.ts',
    user: 'apps/user-web/src/composables/useClientPagination.ts',
  },
  {
    label: '列表页外壳卡片（list-card shell-card + 插槽，纯布局）',
    admin: 'apps/admin-web/src/components/ResourceListPanel.vue',
    user: 'apps/user-web/src/components/ResourceListPanel.vue',
  },
  {
    label: 'Skill 标签配色（标签色调到色值的映射，两端必须一致）',
    admin: 'apps/admin-web/src/skillTagColors.ts',
    user: 'apps/user-web/src/skillTagColors.ts',
  },
];

/**
 * 两端 base.css 里必须逐字相同的样式片段（按选择器定位整块）。
 *
 * 为什么不整份比对 base.css：两端页面容器类本就不同（admin 有 .mg-page--wide /
 * .page-stack / .mg-page--flush，user 有 .app-view-page），差异约 600 行，整份
 * 同源既不现实也会误报。但表格基础样式与通用卡面属于跨端必须一致的部分，
 * 因此按选择器逐块校验。
 *
 * 只登记当前已逐字相同的片段。.shell-card 刻意未登记：admin 端是 flex column
 * 容器（含 display:flex / flex-direction:column / min-width:0），user 端是块级
 * 容器，属两端布局差异而非漂移。
 */
const SHARED_FRAGMENTS = {
  admin: 'apps/admin-web/src/styles/base.css',
  user: 'apps/user-web/src/styles/base.css',
  selectors: [
    '.n-data-table .n-data-table-th',
    '.n-data-table .n-data-table-td',
    '.n-data-table .n-data-table-tr:hover .n-data-table-td',
    '.n-data-table-td,',
    '.n-data-table td.num,',
    '.mg-table-actions',
    '.mg-grid-card',
    '.list-card',
    '.metric-card',
  ],
};

const SCAN_EXT_RE = /\.(vue|ts|css)$/;

function abs(rel) {
  return path.join(repoRoot, rel);
}

function sha256(file) {
  return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
}

function readLines(file) {
  return fs.readFileSync(file, 'utf8').split('\n');
}

/** 从 CSS 文本里按选择器提取整块（选择器行 + 配对右括号，逐字保留缩进）。 */
function extractBlock(cssLines, selector) {
  for (let i = 0; i < cssLines.length; i += 1) {
    const text = cssLines[i].trim();
    if (text !== selector && text !== `${selector} {`) continue;
    const out = [];
    let depth = 0;
    let started = false;
    for (let j = i; j < cssLines.length; j += 1) {
      const line = cssLines[j];
      if (!started && line.includes('{')) started = true;
      out.push(line);
      if (!started) continue;
      depth += (line.match(/{/g) || []).length - (line.match(/}/g) || []).length;
      if (depth === 0) break;
    }
    return out.join('\n');
  }
  return null;
}

/** 返回首个不同行的 1 基行号；完全相同返回 0。 */
function firstDiffLine(aLines, bLines) {
  const max = Math.max(aLines.length, bLines.length);
  for (let i = 0; i < max; i += 1) {
    if ((aLines[i] ?? null) !== (bLines[i] ?? null)) return i + 1;
  }
  return 0;
}

function snippet(line) {
  const text = (line ?? '').trim();
  if (!text) return '(空行)';
  return text.length > 72 ? `${text.slice(0, 72)}…` : text;
}

function walk(dir, out = []) {
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full, out);
    else if (SCAN_EXT_RE.test(entry.name)) out.push(full);
  }
  return out;
}

/** 目录树快照：相对路径 → 绝对路径。 */
function snapshot(appRoot) {
  const root = abs(appRoot);
  const map = new Map();
  for (const file of walk(root)) {
    map.set(path.relative(root, file).split(path.sep).join('/'), file);
  }
  return map;
}

const findings = [];
function report(level, message, detail) {
  findings.push({ level, message, detail });
}

// ---- 已登记文件对 ----
const registeredSamePath = new Set();
const registeredBasenames = new Set();

for (const pair of SHARED_PAIRS) {
  const adminFile = abs(pair.admin);
  const userFile = abs(pair.user);
  const adminExists = fs.existsSync(adminFile);
  const userExists = fs.existsSync(userFile);

  if (!adminExists || !userExists) {
    const missing = [!adminExists && pair.admin, !userExists && pair.user].filter(Boolean).join('、');
    report('error', `${pair.label}：清单登记的文件不存在 → ${missing}`, '文件被改名或移动后必须同步更新本脚本清单');
    continue;
  }

  const adminRel = path.posix.relative(APP_ROOTS[0], pair.admin);
  const userRel = path.posix.relative(APP_ROOTS[1], pair.user);
  if (adminRel === userRel) {
    registeredSamePath.add(adminRel);
  } else {
    registeredBasenames.add(path.posix.basename(adminRel));
  }

  const adminHash = sha256(adminFile);
  const userHash = sha256(userFile);
  if (adminHash === userHash) continue;

  const aLines = readLines(adminFile);
  const uLines = readLines(userFile);
  const line = firstDiffLine(aLines, uLines);
  report(
    'error',
    `${pair.label}：两端副本已漂移（首个差异在第 ${line} 行）`,
    `admin: ${snippet(aLines[line - 1])} ｜ user: ${snippet(uLines[line - 1])}\n       同步方式：以一端为准整体覆盖另一端，然后重跑本脚本`,
  );
}

// ---- packages/shared-ui 单例校验（2026-12 抽包后）----
{
  const SHARED_SINGLETONS = [
    'packages/shared-ui/src/components/EmptyState.vue',
    'packages/shared-ui/src/components/TablePagination.vue',
    'packages/shared-ui/src/components/TableActionButtons.vue',
    'packages/shared-ui/src/components/PythonCodeEditor.vue',
    'packages/shared-ui/src/utils/tableActionIcons.ts',
  ];
  const LEGACY_COPIES = SHARED_SINGLETONS.flatMap((rel) => [
    rel.replace('packages/shared-ui/src/', 'apps/admin-web/src/'),
    rel.replace('packages/shared-ui/src/', 'apps/user-web/src/'),
  ]);
  for (const rel of SHARED_SINGLETONS) {
    if (!fs.existsSync(abs(rel))) {
      report('error', `共享单例缺失：${rel}`, 'packages/shared-ui 是这些文件的唯一真相源，缺失会导致两端构建失败');
    }
  }
  for (const rel of LEGACY_COPIES) {
    if (fs.existsSync(abs(rel))) {
      report('error', `已迁移文件仍有遗留副本：${rel}`, '应通过 @mogo/shared-ui vite alias 引用，勿保留双份副本');
    }
  }
}

// ---- base.css 片段同源校验 ----
{
  const adminFile = abs(SHARED_FRAGMENTS.admin);
  const userFile = abs(SHARED_FRAGMENTS.user);
  if (!fs.existsSync(adminFile) || !fs.existsSync(userFile)) {
    report(
      'error',
      'base.css 片段校验：文件不存在',
      [!fs.existsSync(adminFile) && SHARED_FRAGMENTS.admin, !fs.existsSync(userFile) && SHARED_FRAGMENTS.user]
        .filter(Boolean)
        .join('、'),
    );
  } else {
    const adminLines = readLines(adminFile);
    const userLines = readLines(userFile);
    for (const selector of SHARED_FRAGMENTS.selectors) {
      const adminBlock = extractBlock(adminLines, selector);
      const userBlock = extractBlock(userLines, selector);
      if (adminBlock === null || userBlock === null) {
        const missing = [!adminBlock && 'admin', !userBlock && 'user'].filter(Boolean).join('、');
        report(
          'error',
          `base.css 片段缺失（${missing}）：${selector}`,
          '选择器被改名或删除；若确实下线，请同步更新本脚本的 SHARED_FRAGMENTS',
        );
        continue;
      }
      if (adminBlock === userBlock) continue;
      const adminBlockLines = adminBlock.split('\n');
      const userBlockLines = userBlock.split('\n');
      const diffLine = firstDiffLine(adminBlockLines, userBlockLines);
      report(
        'error',
        `base.css 片段两端已漂移：${selector}（块内第 ${diffLine} 行）`,
        `admin: ${snippet(adminBlockLines[diffLine - 1])} ｜ user: ${snippet(userBlockLines[diffLine - 1])}\n       同步方式：以一端为准覆盖另一端该块，然后重跑本脚本`,
      );
    }
  }
}

// ---- 未登记但两端已完全一致的同路径文件 ----
const adminSnapshot = snapshot(APP_ROOTS[0]);
const userSnapshot = snapshot(APP_ROOTS[1]);

for (const [rel, adminFile] of [...adminSnapshot].sort()) {
  const userFile = userSnapshot.get(rel);
  if (!userFile) continue;
  if (registeredSamePath.has(rel)) continue;
  if (sha256(adminFile) !== sha256(userFile)) continue;
  report(
    'warn',
    `两端已 100% 相同但未登记：${rel}`,
    '若是设计上就应保持一致的文件，请登记到 SHARED_PAIRS，否则后续单侧修改无人察觉',
  );
}

// ---- 未登记但两端已完全一致的跨目录同名文件 ----
const byBasename = new Map();
for (const [root, snap] of [
  ['admin', adminSnapshot],
  ['user', userSnapshot],
]) {
  for (const [rel, file] of snap) {
    const name = path.posix.basename(rel);
    if (!byBasename.has(name)) byBasename.set(name, { admin: [], user: [] });
    byBasename.get(name)[root].push({ rel, file });
  }
}

for (const [name, group] of [...byBasename].sort()) {
  // 只在两端各自唯一时比较，避免同名文件互相错配产生噪音
  if (group.admin.length !== 1 || group.user.length !== 1) continue;
  if (registeredBasenames.has(name)) continue;
  const a = group.admin[0];
  const u = group.user[0];
  if (path.posix.dirname(a.rel) === path.posix.dirname(u.rel)) continue; // 同路径已在上节处理
  if (sha256(a.file) !== sha256(u.file)) continue;
  report(
    'warn',
    `两端跨目录同名且已 100% 相同但未登记：${a.rel} ↔ ${u.rel}`,
    '若是设计上就应保持一致的文件，请登记到 SHARED_PAIRS',
  );
}

// ---- 输出 ----
const args = process.argv.slice(2);
const strict = args.includes('--strict');
const json = args.includes('--json');
const listOnly = args.includes('--list');

const errors = findings.filter((f) => f.level === 'error');
const warns = findings.filter((f) => f.level === 'warn');

if (listOnly) {
  console.log(`已登记的两端同源文件对：${SHARED_PAIRS.length} 组`);
  for (const pair of SHARED_PAIRS) {
    console.log(`\n- ${pair.label}`);
    console.log(`  admin: ${pair.admin}`);
    console.log(`  user : ${pair.user}`);
  }
  console.log(`已登记的 base.css 同源样式片段：${SHARED_FRAGMENTS.selectors.length} 个选择器块`);
  for (const selector of SHARED_FRAGMENTS.selectors) {
    console.log(`- ${selector}`);
  }
} else if (json) {
  console.log(
    JSON.stringify(
      {
        pairs: SHARED_PAIRS.length,
        fragments: SHARED_FRAGMENTS.selectors.length,
        errors: errors.length,
        warns: warns.length,
        findings,
      },
      null,
      2,
    ),
  );
} else {
  console.log('MOGO 两前端同源文件一致性校验（Shared Parity）');
  console.log('='.repeat(60));
  console.log(`已登记 ${SHARED_PAIRS.length} 组必须逐字节相同的文件对，${SHARED_FRAGMENTS.selectors.length} 个 base.css 同源样式片段。`);
  if (!findings.length) {
    console.log('未发现问题。');
  }
  for (const level of ['error', 'warn']) {
    const group = findings.filter((f) => f.level === level);
    if (!group.length) continue;
    console.log(`\n[${level}] ${group.length} 项`);
    for (const f of group) {
      console.log(`  ${f.message}`);
      if (f.detail) console.log(`       ${f.detail}`);
    }
  }
  console.log(`\n汇总：error ${errors.length}，warn ${warns.length}`);
  console.log('说明：error 项是两端副本已漂移或清单过期，会让同一交互在两端表现不一致。');
}

process.exit(strict && errors.length ? 1 : 0);
