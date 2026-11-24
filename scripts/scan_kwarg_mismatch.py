"""作用域+import 感知的 kwarg 签名扫描：只报能确定定义来源的调用。"""
import ast, pathlib, sys, collections

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.')
APP = ROOT  # e.g. services/chat-api/app
SKIP = {'.venv','venv','node_modules','__pycache__','.git'}

def modname(path):
    # app/dsh_runtime/transport.py -> app.dsh_runtime.transport ; app/x/__init__.py -> app.x
    rel = path.relative_to(APP).with_suffix('')
    parts = list(rel.parts)
    if parts[-1] == '__init__':
        parts = parts[:-1]
    name = '.'.join(parts)
    # imports 用 app.<module> 前缀，索引同时登记带/不带 app. 两种
    return name

def sig(node):
    a = node.args
    names = {x.arg for x in (a.posonlyargs + a.args + a.kwonlyargs)}
    return names, a.kwarg is not None

# 1) 建全量定义索引
# index[(module, qualname)] = (names, has_varkw, file, line, kind)
index = {}
files = {}
for p in APP.rglob('*.py'):
    if any(s in SKIP for s in p.parts):
        continue
    files[p] = modname(p)
    try:
        tree = ast.parse(p.read_text(encoding='utf-8', errors='replace'))
    except Exception:
        continue
    m = modname(p)
    mod_aliases = {m}
    if m.startswith('app.'):
        mod_aliases.add(m[4:])
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names, vw = sig(node)
            for ma in mod_aliases:
                index[(ma, node.name)] = (names, vw, str(p), node.lineno, 'func')
        elif isinstance(node, ast.ClassDef):
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    names, vw = sig(sub)
                    q = f"{node.name}.{sub.name}"
                    for ma in mod_aliases:
                        index[(ma, q)] = (names, vw, str(p), sub.lineno, 'method')

# 2) 逐文件解析 import + 调用
issues = []
import_builtins = {'print','len','dict','list','set','str','int','float','range','open','super','isinstance','getattr','setattr','enumerate','zip','min','max','sum','sorted','any','all','next','iter','type','bool','tuple','frozenset','reversed','map','filter','round','abs','hash','id','repr','format','compile','eval','exec','input','breakpoint','property','staticmethod','classmethod'}

for p, m in files.items():
    try:
        tree = ast.parse(p.read_text(encoding='utf-8', errors='replace'))
    except Exception:
        continue
    # local imports: name -> (module, orig_name)
    imap = {}
    class_defs = set()
    top_funcs = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                imap[alias.asname or alias.name] = (node.module, alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imap[alias.asname or alias.name.split('.')[0]] = (alias.name, alias.name.split('.')[0])
        elif isinstance(node, ast.ClassDef):
            class_defs.add(node.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.col_offset == 0:
            top_funcs.add(node.name)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.keywords:
            continue
        kws = {k.arg for k in node.keywords if k.arg is not None}
        if not kws:
            continue
        target = None
        if isinstance(node.func, ast.Name):
            name = node.func.id
            if name in imap:
                mod, orig = imap[name]
                mod_candidates = [mod]
                if mod.startswith('app.'):
                    mod_candidates.append(mod[4:])
                cand = None
                for mc in mod_candidates:
                    cand = index.get((mc, orig)) or index.get((mc, f"{orig}.__init__"))
                    if cand:
                        break
                if cand:
                    target = cand
            elif name in class_defs:
                target = index.get((m, f"{name}.__init__"))
            elif name in top_funcs and name not in import_builtins:
                target = index.get((m, name))
        elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == 'self':
            target = index.get((m, node.func.attr))  # 同类内方法（简化：按模块匹配）
        if not target:
            continue
        names, has_vw, f, line, kind = target
        if has_vw:
            continue
        extra = kws - names
        if extra:
            issues.append((str(p), node.lineno, kind, sorted(extra), f, line))

for f, line, kind, extra, df, dl in issues:
    print(f"{f}:{line}: {kind} 传入未定义 kwarg {extra}  (定义在 {df}:{dl})")
print(f"\n总计 {len(issues)} 处真实候选")
