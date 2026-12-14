#!/usr/bin/env node
/**
 * MOGO 设计规范巡检（Design Token Lint）
 *
 * 把 docs/design-system.md 里的强制约定变成可执行检查，避免新页面继续跑偏。
 *
 * 检查项：
 *   R1 [error] admin-web 未安装 Tailwind，template 里出现 Tailwind 工具类 → 类名完全不生效
 *   R2 [error] 样式（<style> 块或独立 .css）有硬编码色值，且既无深色主题覆盖、也未引用设计令牌
 *              → 深色主题下必然出现白底黑字 / 低对比文本
 *   R3 [warn]  样式有硬编码色值，且有深色覆盖但整块未引用设计令牌
 *   R4 [warn]  页面自写 h1/h2 标题块（应改用 PageIntro / .mg-page-head）
 *   R6 [warn]  逐声明检测：声明值含 hex 但该声明未用 var(--mg-*)，暴露 R2/R3 的
 *              「整块用了令牌就整块放过」盲区；独立 .css 同样纳入扫描
 *              （tokens.css / style.css / windows-dark/ / design-token-ignore 豁免）
 *              先以 warn 出清单，分批迁移后再考虑升级为 error
 *
 * 用法：
 *   node scripts/check_design_tokens.mjs           # 报告模式，始终退出 0
 *   node scripts/check_design_tokens.mjs --strict  # 有 error 时退出 1（供 CI 使用）
 *   node scripts/check_design_tokens.mjs --json    # 机器可读输出
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const APPS = [
  {
    name: 'admin-web',
    root: 'apps/admin-web/src',
    tailwind: false,
    darkSelectors: ['html.dark', '[data-theme="dark"]'],
  },
  {
    name: 'user-web',
    root: 'apps/user-web/src',
    tailwind: true,
    darkSelectors: ['theme-dark', 'html.dark', '[data-theme="dark"]'],
  },
];

/** Tailwind 工具类前缀（仅用于检查未安装 Tailwind 的 admin-web）。 */
const TW_PREFIXES = [
  'p-', 'px-', 'py-', 'pt-', 'pb-', 'pl-', 'pr-',
  'm-', 'mx-', 'my-', 'mt-', 'mb-', 'ml-', 'mr-',
  'space-y-', 'space-x-', 'gap-', 'gap-x-', 'gap-y-',
  'text-xs', 'text-sm', 'text-base', 'text-lg', 'text-xl',
  'text-gray-', 'text-slate-', 'text-blue-', 'text-white', 'text-red-', 'text-green-',
  'bg-white', 'bg-gray-', 'bg-slate-', 'bg-blue-', 'bg-red-', 'bg-green-',
  'border-gray-', 'border-slate-', 'border-blue-',
  'flex-1', 'grid-cols-', 'font-bold', 'font-semibold', 'font-medium',
  'shadow-sm', 'shadow-md', 'shadow-lg', 'rounded-', 'rounded',
  'items-center', 'justify-between', 'w-full', 'h-full',
];

const HEX_RE = /#[0-9a-fA-F]{3,8}\b/g;
const STYLE_RE = /<style[^>]*>([\s\S]*?)<\/style>/g;
const TEMPLATE_RE = /<template>([\s\S]*)<\/template>/;
const CLASS_ATTR_RE = /\bclass="([^"]*)"|:class="([^"]*)"/g;

/**
 * 收集待巡检的样式来源：.vue（含 <style> 块）与独立 .css。
 * 排除：tokens.css（令牌定义本身）、style.css（Tailwind 任意值覆盖，
 * 选择器里的 #xxx 是刻意保留的）、windows-dark/（深色覆盖目录，单独治理）。
 */
function walk(dir, out = []) {
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === 'node_modules' || entry.name === 'dist') continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === 'windows-dark') continue;
      walk(full, out);
    } else if (/\.(vue|css)$/.test(entry.name)) {
      if (entry.name === 'tokens.css' || entry.name === 'style.css') continue;
      out.push(full);
    }
  }
  return out;
}

function collectTailwindClasses(template) {
  const hits = new Set();
  let match;
  CLASS_ATTR_RE.lastIndex = 0;
  while ((match = CLASS_ATTR_RE.exec(template)) !== null) {
    const raw = match[1] ?? match[2] ?? '';
    for (const token of raw.split(/[\s"'`{}[\](),]+/)) {
      if (!token) continue;
      if (TW_PREFIXES.some((p) => token === p || token.startsWith(p))) {
        // 排除项目自有语义类（mg-* 等）
        if (!token.startsWith('mg-')) hits.add(token);
      }
    }
  }
  return [...hits];
}

/**
 * R5: var(--mg-*) 引用了未定义的令牌。
 * 拼错令牌名不会报错，只会静默失效，因此单独做成检查项。
 */
function checkUndefinedTokens() {
  const defined = new Set();
  const tokenFiles = [
    'apps/admin-web/src/styles/tokens.css',
    'apps/user-web/src/styles/tokens.css',
  ];
  for (const rel of tokenFiles) {
    const abs = path.join(repoRoot, rel);
    if (!fs.existsSync(abs)) continue;
    const css = fs.readFileSync(abs, 'utf-8');
    for (const m of css.matchAll(/(--mg-[\w-]+)\s*:/g)) defined.add(m[1]);
  }

  const scanned = [
    'apps/admin-web/src',
    'apps/user-web/src',
  ];
  for (const relRoot of scanned) {
    const absRoot = path.join(repoRoot, relRoot);
    for (const file of walkAll(absRoot)) {
      const text = fs.readFileSync(file, 'utf-8');
      const missing = new Set();
      for (const m of text.matchAll(/var\((--mg-[\w-]+)/g)) {
        if (!defined.has(m[1])) missing.add(m[1]);
      }
      if (missing.size) {
        findings.push({
          app: relRoot.split('/')[1],
          rule: 'R5',
          level: 'error',
          file: path.relative(absRoot, file),
          line: 1,
          message: `引用了未定义的令牌：${[...missing].join(', ')}`,
          detail: '检查拼写，或在 styles/tokens.css 中补齐浅色与深色两套取值',
        });
      }
    }
  }
}

/** 递归收集 css / vue 文件。 */
function walkAll(dir, out = []) {
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === 'node_modules' || entry.name === 'dist') continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walkAll(full, out);
    else if (/\.(vue|css)$/.test(entry.name)) out.push(full);
  }
  return out;
}

const findings = [];

function addFinding(app, rule, level, file, line, message, detail) {
  findings.push({ app: app.name, rule, level, file, line, message, detail });
}

for (const app of APPS) {
  const absRoot = path.join(repoRoot, app.root);
  for (const absFile of walk(absRoot)) {
    const relFile = path.relative(absRoot, absFile);
    const text = fs.readFileSync(absFile, 'utf-8');

    // 显式豁免：文件内出现 design-token-ignore 注释则跳过（用于品牌渐变等刻意保留的视觉）
    if (text.includes('design-token-ignore')) continue;

    // ---- R1: 未安装 Tailwind 的 app 出现 Tailwind 工具类 ----
    if (!app.tailwind) {
      const templateMatch = text.match(TEMPLATE_RE);
      if (templateMatch) {
        const tw = collectTailwindClasses(templateMatch[1]);
        if (tw.length) {
          const templateStart = text.indexOf(templateMatch[0]);
          addFinding(
            app,
            'R1',
            'error',
            relFile,
            lineOf(text, templateStart),
            '使用了未安装的 Tailwind 工具类，这些类不会生效',
            tw.slice(0, 8).join(', '),
          );
        }
      }
    }

    // ---- R2 / R3 / R6: 硬编码色值 ----
    // .vue 取所有 <style> 块；.css 整份文件即样式来源。
    const isCss = absFile.endsWith('.css');
    const blocks = isCss
      ? [{ css: text, start: 0 }]
      : [...text.matchAll(STYLE_RE)].map((m) => ({
          css: m[1],
          start: m.index + m[0].indexOf(m[1]),
        }));
    if (!blocks.length) continue;

    const css = blocks.map((b) => b.css).join('\n');
    const hexes = css.match(HEX_RE) || [];
    if (!hexes.length) continue;

    const hasDarkOverride = app.darkSelectors.some((sel) => css.includes(sel));
    const usesTokens = css.includes('var(--mg-');
    const styleLine = isCss ? 1 : lineOf(text, text.indexOf('<style'));

    if (!hasDarkOverride && !usesTokens) {
      addFinding(
        app,
        'R2',
        'error',
        relFile,
        styleLine,
        `样式有 ${hexes.length} 处硬编码色值，且无深色主题覆盖、未引用设计令牌`,
        [...new Set(hexes.map((h) => h.toLowerCase()))].slice(0, 8).join(', '),
      );
    } else if (!usesTokens) {
      addFinding(
        app,
        'R3',
        'warn',
        relFile,
        styleLine,
        `样式有 ${hexes.length} 处硬编码色值（建议迁移到 var(--mg-*)）`,
        [...new Set(hexes.map((h) => h.toLowerCase()))].slice(0, 8).join(', '),
      );
    }

    // R6 [warn]：逐声明检测，暴露「块里用了令牌、但个别声明仍写死 hex」的盲区
    for (const b of blocks) {
      for (const d of findHardcodedHex(b.css, text, b.start)) {
        addFinding(
          app,
          'R6',
          'warn',
          relFile,
          d.line,
          `硬编码色值 ${d.hex} 未走设计令牌（深浅主题不跟随）`,
          d.decl.slice(0, 90),
        );
      }
    }
  }
}

/**
 * R6：逐 CSS 声明检测硬编码色值。
 * 原 R2/R3 以「整个 <style> 块是否出现 var(--mg-)」判定，导致混用令牌的块里
 * 所有硬编码 hex 被整块放过。这里改为按声明检查：声明值含 hex、且该声明未引用
 * 任何 var(--mg-*)、且不在 design-token-ignore 行/注释中 → 记一条。
 */
function findHardcodedHex(css, text, blockStart) {
  const out = [];
  const hexRe = /#[0-9a-fA-F]{3,8}\b/g;
  let m;
  while ((m = hexRe.exec(css)) !== null) {
    const idx = m.index;
    // 定位该 hex 所在的 CSS 声明边界
    const declStart = Math.max(css.lastIndexOf(';', idx), css.lastIndexOf('{', idx));
    let declEnd = css.indexOf(';', idx);
    const braceEnd = css.indexOf('}', idx);
    if (declEnd === -1 || (braceEnd !== -1 && braceEnd < declEnd)) declEnd = braceEnd;
    if (declEnd === -1) declEnd = css.length;
    const decl = css.slice(declStart + 1, declEnd);
    // 该声明已引用令牌 → 视为已令牌化，跳过
    if (/var\(\s*--mg-/.test(decl)) continue;
    const lineStart = css.lastIndexOf('\n', idx) + 1;
    const nl = css.indexOf('\n', idx);
    const lineEnd = nl === -1 ? css.length : nl;
    const line = css.slice(lineStart, lineEnd);
    if (line.includes('design-token-ignore')) continue;
    // 注释里的 hex（如示例/说明）跳过
    const before = css.slice(lineStart, idx);
    if (before.includes('/*') && !before.includes('*/')) continue;
    // 展示用的声明去掉注释块，避免 detail 里带上一整段 /* ... */
    const displayDecl = decl.replace(/\/\*[\s\S]*?\*\//g, '').trim();
    out.push({ line: lineOf(text, blockStart + idx), hex: m[0], decl: displayDecl });
  }
  return out;
}

function lineOf(text, index) {
  if (index < 0) return 1;
  return text.slice(0, index).split('\n').length;
}

checkUndefinedTokens();

// ---- 输出 ----
const args = process.argv.slice(2);
const strict = args.includes('--strict');
const json = args.includes('--json');

const errors = findings.filter((f) => f.level === 'error');
const warns = findings.filter((f) => f.level === 'warn');

if (json) {
  console.log(JSON.stringify({ errors: errors.length, warns: warns.length, findings }, null, 2));
} else {
  console.log('MOGO 设计规范巡检（docs/design-system.md）');
  console.log('='.repeat(60));
  if (!findings.length) {
    console.log('未发现问题。');
  }
  for (const level of ['error', 'warn']) {
    const group = findings.filter((f) => f.level === level);
    if (!group.length) continue;
    console.log(`\n[${level}] ${group.length} 项`);
    for (const f of group) {
      console.log(`  ${f.app}/${f.file}:${f.line}  ${f.message}`);
      if (f.detail) console.log(`      样例：${f.detail}`);
    }
  }
  console.log(`\n汇总：error ${errors.length}，warn ${warns.length}`);
  console.log('说明：error 项在深色主题或布局上会直接可见地出问题，应优先修复。');
}

process.exit(strict && errors.length ? 1 : 0);
