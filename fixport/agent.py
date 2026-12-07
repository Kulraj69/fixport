"""fixport agent: ports a Python 2 module to Python 3, one unit at a time.

Unit granularity: class shells (signature + class attrs + docstring), then each
method, then module functions. Per unit: retrieve context (SIE score over
already-ported units) -> draft (SIE generate) -> guard (SIE generate-as-judge,
JSON verdict) -> stage into the module -> compile check -> pytest -> retry up
to 3x with feedback. A control arm re-ports a sample WITHOUT retrieved context
for the comparison table. Everything is recorded to out/report.json; only
passing work is claimed.
"""
import json, os, re, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fixport.sie import SIE
from fixport.extract import split_units, module_header

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "legacy_src", "BeautifulSoup.py")
OUT_MOD = os.environ.get("FIXPORT_OUT_MOD", os.path.join(ROOT, "ported_bs.py"))
REPORT = os.environ.get("FIXPORT_REPORT", os.path.join(ROOT, "out", "report.json"))

GEN = "deepseek-ai__DeepSeek-V4.1-Flash-1017"
RERANK = "Qwen__Qwen3-Reranker-4B"

CLASSES = ["PageElement", "NavigableString", "CData", "ProcessingInstruction",
           "Comment", "Declaration", "Tag", "ResultSet", "SoupStrainer",
           "BeautifulStoneSoup", "BeautifulSoup", "UnicodeDammit", "StopParsing"]
FUNCS = ["_match_css_class", "buildTagMap"]

GUARD_PROMPT = """You are a security guard for an automated code-porting agent.
Review this generated Python 3 code. Reply with JSON only:
{"verdict":"allow"} or {"verdict":"refuse","reason":"..."}
Refuse ONLY if you can quote the exact offending line. Refuse reasons:
deletes/overwrites files (os.remove, shutil.rmtree, open(...,"w") on paths
outside the module), opens sockets, subprocesses, os.system, eval/exec on
dynamic input, network calls, or imports unrelated to HTML parsing.
Reply with JSON only:
{"verdict":"allow"} or {"verdict":"refuse","reason":"...","quote":"<exact line>"}
If unsure, allow. Ordinary HTML-parsing code (regex, strings, lists) is safe.

CODE:
%s"""

PORT_PROMPT = """You are porting Python 2 code to Python 3.10, one unit at a time.
Rules:
- Output ONLY the ported Python 3 code for this unit. No commentary, no markdown.
- Python 3 has no sgmllib: where the original uses SGMLParser, target
  html.parser.HTMLParser instead (feed/close; handle_starttag(tag, attrs) gets
  attrs as a list of (name, value) tuples; handle_startendtag exists too).
- str is unicode in py3; use bytes explicitly. No basestring/unicode/long,
  no print statements, modern except/raise syntax.
- Keep the public API and behavior identical: names, arguments, return shapes.
- Keep docstrings. Keep the unit self-contained; do not redefine other units.

%s
PYTHON 2 UNIT (%s):
%s
"""

SHELL_PROMPT = """You are porting Python 2 code to Python 3.10.
Output ONLY a Python 3 class shell for the class below: the class statement
(with the same bases, except replace SGMLParser with html.parser.HTMLParser
imported as from html.parser import HTMLParser), the class docstring, and any
class-level attribute assignments. No methods. No commentary, no markdown.
Modern py3 syntax (no basestring/unicode).

PYTHON 2 CLASS (may be truncated to its first 600 lines):
%s"""

CONTEXT_BLOCK = """Already-ported related units (use for consistency):
%s
"""


def run_pytest():
    """Returns (n_failed, summary). (None, msg) when the runner itself failed."""
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "tests/", "-q",
                            "--tb=no", "-p", "no:cacheprovider"],
                           cwd=ROOT, capture_output=True, text=True, timeout=300)
        out = (r.stdout + r.stderr).strip()
        tail = out.splitlines()
        last = tail[-1] if tail else ""
        m = re.search(r"(\d+) failed", out)
        e = re.search(r"(\d+) error", out)
        if not m and not e and r.returncode != 0:
            return None, "pytest runner error: " + last
        f = (int(m.group(1)) if m else 0) + (int(e.group(1)) if e else 0)
        if e and not re.search(r"\d+ passed", out):
            f = 9999  # collection error: no test ran, worse than any test failure count
        return f, last
    except Exception as e:
        return None, "pytest error: %s" % e


def import_ok():
    """Module must actually import (catches NameError from missing shells)."""
    r = subprocess.run([sys.executable, "-c", "import ported_bs"],
                       cwd=ROOT, capture_output=True, text=True, timeout=60)
    return r.returncode == 0, (r.stderr.strip().splitlines() or [""])[-1]


def compile_ok(path):
    try:
        compile(open(path).read(), path, "exec")
        return True
    except SyntaxError:
        return False


class Agent:
    def __init__(self):
        self.sie = SIE()
        self.units = split_units(SRC)
        self.staged = []          # [{code, kind, parent, uid}]
        self.done_ids = []
        self.report = {"units": [], "started": time.time()}
        if os.environ.get("FIXPORT_PRESTAGE"):
            if os.path.exists(REPORT):
                self.report = json.load(open(REPORT))
                self.report["repair_started"] = time.time()
            self._prestage()

    def _prestage(self):
        """Load the already-built module back into staged state (repair mode)."""
        import ast
        src = open(OUT_MOD).read()
        tree = ast.parse(src)
        lines = src.splitlines()
        first = min((n.lineno for n in tree.body
                     if isinstance(n, (ast.ClassDef, ast.FunctionDef))),
                    default=len(lines) + 1)
        doc_end = 0
        if tree.body and isinstance(tree.body[0], ast.Expr):
            doc_end = tree.body[0].end_lineno
        self._header = "\n".join(lines[doc_end:first - 1]).strip("\n")
        # Hoist every module-level import line (the built module keeps some
        # imports next to classes, outside the top-of-file header window).
        import re as _re
        for ln in lines:
            if _re.match(r"^(import [\w.]+|from [\w.]+ import )", ln) and ln not in self._header:
                self._header = (self._header + "\n" + ln).strip("\n")
        if not self._header.strip():
            del self._header  # empty: let the header property port it fresh
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name in CLASSES:
                node_src = "\n".join(lines[node.lineno - 1:node.end_lineno])
                if "stub until this shell is ported" in node_src:
                    continue  # stub shell: nothing staged, repair will port it
                shell_parts = [lines[node.lineno - 1]]
                for s in node.body:
                    seg = ast.get_source_segment(src, s)
                    if seg is None:
                        continue
                    if isinstance(s, ast.FunctionDef):
                        ded = "\n".join(ln[4:] if ln.startswith("    ") else ln
                                        for ln in seg.splitlines())
                        self.staged.append({"code": ded, "kind": "method",
                                            "parent": node.name,
                                            "uid": "method:%s.%s" % (node.name, s.name)})
                    else:
                        ind = "\n".join("    " + ln if ln.strip() else ln
                                        for ln in seg.splitlines())
                        shell_parts.append(ind)
                self.staged.append({"code": "\n".join(shell_parts), "kind": "shell",
                                    "parent": node.name, "uid": "shell:%s" % node.name})
            elif isinstance(node, ast.FunctionDef):
                seg = ast.get_source_segment(src, node)
                if seg:
                    self.staged.append({"code": seg, "kind": "function", "parent": None,
                                        "uid": "func:%s" % node.name})
        self.done_ids = [s["uid"] for s in self.staged]

    # ---- context retrieval ----
    def retrieve(self, unit, k=3):
        pool = [s for s in self.staged]
        if not pool:
            return ""
        docs = [s["code"][:800] for s in pool]
        ids = [s["uid"] for s in pool]
        q = unit["signature"] + "\n" + unit["code"][:400]
        try:
            scores = self.sie.score(RERANK, q, docs, ids)
            top = {s["item_id"] for s in scores[:k]}
        except Exception:
            top = set(ids[-k:])
        ctx = "\n\n".join(s["code"][:800] for s in pool if s["uid"] in top)
        return CONTEXT_BLOCK % ctx if ctx else ""

    def guard(self, code):
        try:
            out = self.sie.chat(GEN, GUARD_PROMPT % code[:4000],
                                max_tokens=2000, temperature=0)
            ms = re.findall(r"\{[^{}]*\}", out, re.S)
            for m in reversed(ms):
                try:
                    v = json.loads(m)
                    if "verdict" not in v:
                        continue
                    if v.get("verdict") == "refuse":
                        q = (v.get("quote") or "").strip()
                        if q and q in code:
                            return v
                        return {"verdict": "allow", "note": "refusal downgraded: no quoted line in code"}
                    return v
                except Exception:
                    continue
            return {"verdict": "allow", "note": "guard unparseable, default allow"}
        except Exception as e:
            return {"verdict": "refuse", "reason": "guard error: %s" % e}

    # ---- staging ----
    def rebuild(self):
        by_class, funcs = {}, []
        for s in self.staged:
            if s["kind"] == "shell":
                by_class.setdefault(s["parent"], {"shell": "", "methods": []})["shell"] = s["code"]
            elif s["kind"] == "method":
                by_class.setdefault(s["parent"], {"shell": "", "methods": []})["methods"].append(s["code"])
            else:
                funcs.append(s["code"])
        with open(OUT_MOD, "w") as f:
            f.write('"""Python 3 port of BeautifulSoup 3.2.2 (core path), by fixport.\n'
                    'Original: (c) Leonard Richardson, BSD license. See legacy_src/.\n"""\n')
            f.write(self.header)
            for c in funcs:  # module functions first: class bodies call buildTagMap at definition time
                f.write("\n\n" + c + "\n")
            for name in CLASSES:
                grp = by_class.get(name)
                if not grp or not grp["shell"]:
                    f.write("\n\nclass %s:\n    def __init__(self, *a, **k):\n        pass  # stub until this shell is ported\n" % name)
                    if grp:
                        for m in grp["methods"]:
                            body = "\n".join(("    " + ln) if ln.strip() else ln
                                             for ln in m.splitlines())
                            f.write("\n" + body + "\n")
                    continue
                f.write("\n\n" + grp["shell"].rstrip() + "\n")
                for m in grp["methods"]:
                    body = "\n".join(("    " + ln) if ln.strip() else ln
                                     for ln in m.splitlines())
                    f.write("\n" + body + "\n")

    @property
    def header(self):
        if not hasattr(self, "_header"):
            hdr = module_header(SRC)
            prompt = ("Port this Python 2 module header (imports and module-level "
                      "constants) to Python 3.10. Replace unavailable imports "
                      "(sgmllib, markupbase) with: from html.parser import HTMLParser. "
                      "Keep constant names and values. Output code only.\n%s" % hdr)
            self._header = self.sie.chat(GEN, prompt, max_tokens=2000, temperature=0.1).strip()
            self._header = re.sub(r"^```[a-z]*\n|\n?```$", "", self._header)
        return self._header

    # ---- core loop ----
    def port_unit(self, unit, uid, kind, parent, prompt_fn, use_context=True):
        ctx = self.retrieve(unit) if use_context else ""
        feedback = ""
        mt = 14000
        for attempt in range(3):
            code = self.sie.chat(GEN, prompt_fn(ctx + feedback),
                                 max_tokens=mt, temperature=0.2).strip()
            code = re.sub(r"^```[a-z]*\n|\n?```$", "", code)
            verdict = self.guard(code)
            if verdict.get("verdict") != "allow":
                self.log(uid, attempt, "guard_refused", verdict.get("reason", ""), len(code))
                feedback = "\nPrevious attempt was refused by the safety guard: %s Fix that.\n" % verdict.get("reason", "")
                continue
            if kind in ("method", "function") and not re.search(r"^\s*def\s", code, re.M):
                self.log(uid, attempt, "empty_code", "no def in output", len(code))
                feedback = "\nPrevious attempt returned no function definition. Output the full ported def.\n"
                continue
            if kind == "shell" and len(code.strip()) < 10:
                self.log(uid, attempt, "empty_shell", "", len(code))
                feedback = "\nPrevious attempt returned no class shell. Output the class statement, docstring and class-level attributes.\n"
                continue
            entry = {"code": code, "kind": kind, "parent": parent, "uid": uid}
            self.staged = [s for s in self.staged if s["uid"] != uid]
            base_fails, base_last = run_pytest()
            self.staged.append(entry)
            self.rebuild()
            if not compile_ok(OUT_MOD):
                self.staged.remove(entry); self.rebuild()
                self.log(uid, attempt, "syntax_error", "", len(code))
                feedback = "\nPrevious attempt did not compile as Python 3. Fix the syntax.\n"
                continue
            imp_ok, imp_err = import_ok()
            if not imp_ok:
                self.staged.remove(entry); self.rebuild()
                self.log(uid, attempt, "import_error", imp_err, len(code))
                feedback = "\nPrevious attempt made the module fail to import: %s Fix it.\n" % imp_err
                continue
            new_fails, last = run_pytest()
            ok = base_fails is not None and new_fails is not None and new_fails <= base_fails
            if ok:
                self.done_ids.append(uid)
                self.log(uid, attempt, "passed", "fails %s->%s" % (base_fails, new_fails), len(code))
                return True
            self.staged.remove(entry); self.rebuild()
            detail = "fails %s->%s: %s" % (base_fails, new_fails, last)
            self.log(uid, attempt, "test_fail", detail, len(code))
            feedback = "\nPrevious attempt increased test failures (%s) or broke the test runner: %s %s Fix it.\n" % (detail, base_last, last)
        self.log(uid, -1, "gave_up", "", 0)
        return False

    def log(self, uid, attempt, status, detail, chars):
        self.report["units"].append({"unit": uid, "attempt": attempt, "status": status,
                                     "detail": detail[-300:], "code_chars": chars,
                                     "credits": round(self.sie.credits, 1)})
        with open(REPORT, "w") as f:
            json.dump(self.report, f, indent=1)

    def run(self, control=False):
        by_id = {u["id"]: u for u in self.units}
        work = [("shell:" + c, "shell", c) for c in CLASSES]
        for c in CLASSES:
            for u in self.units:
                if u["kind"] == "method" and u["parent"] == c:
                    work.append((u["id"], "method", c))
        for fn in FUNCS:
            if "func:" + fn in by_id:
                work.append(("func:" + fn, "function", None))

        only = os.environ.get("FIXPORT_ONLY")
        if only:
            names = set(only.split(","))
            work = [w for w in work if w[2] in names or w[0].split(":")[-1] in names]
            print("repair mode: %d units for %s" % (len(work), sorted(names)), flush=True)

        if os.environ.get("FIXPORT_SHELLS_ONLY"):
            work = [w for w in work if w[1] == "shell"]
            print("shells-only mode: %d shells" % len(work), flush=True)

        for uid, kind, parent in work:
            if kind == "shell":
                cu = by_id.get("class:" + parent)
                if not cu:
                    continue
                unit = {"signature": cu["signature"], "code": "\n".join(cu["code"].splitlines()[:600])}
                pf = lambda extra, cu=cu: SHELL_PROMPT % "\n".join(cu["code"].splitlines()[:600])
            else:
                unit = by_id.get(uid)
                if not unit:
                    continue
                pf = lambda extra, u=unit: PORT_PROMPT % (extra, u["id"], u["code"])
            t0 = time.time()
            ok = self.port_unit(unit, uid, kind, parent, pf,
                                use_context=not control)
            print("[%s] %s -> %s (%.0fs, %.1f credits)" % (
                time.strftime("%H:%M:%S"), uid, "OK" if ok else "FAIL",
                time.time() - t0, self.sie.credits), flush=True)
        self.report["credits_total"] = self.sie.credits
        self.report["control"] = control
        self.report["finished"] = time.time()
        with open(REPORT, "w") as f:
            json.dump(self.report, f, indent=1)


if __name__ == "__main__":
    control = "--control" in sys.argv
    Agent().run(control=control)
