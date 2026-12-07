"""Split a Python 2 source file into portable units (classes, methods, functions).

Py2 source cannot be parsed by py3 ast, so this is a line/indentation splitter.
Each unit: {id, kind, name, parent, signature, code, start, end}
"""
import re


def split_units(path):
    lines = open(path).read().splitlines()
    units = []
    i = 0
    n = len(lines)

    def block_end(start, indent):
        j = start + 1
        while j < n:
            ln = lines[j]
            stripped = ln.strip()
            if stripped and not stripped.startswith("#"):
                cur = len(ln) - len(ln.lstrip())
                if cur <= indent:
                    break
            j += 1
        return j

    while i < n:
        ln = lines[i]
        m = re.match(r"^(class\s+\w+.*?):\s*$", ln)
        f = re.match(r"^(def\s+\w+\s*\(.*)", ln)
        if m:
            j = block_end(i, 0)
            name = re.match(r"^class\s+(\w+)", ln).group(1)
            units.append({"id": "class:%s" % name, "kind": "class", "name": name,
                          "parent": None, "signature": ln.strip(),
                          "code": "\n".join(lines[i:j]), "start": i, "end": j})
            # methods inside the class
            for k in range(i + 1, j):
                lm = re.match(r"^    def\s+(\w+)\s*\((.*)", lines[k])
                if lm:
                    e = block_end(k, 4)
                    units.append({"id": "method:%s.%s" % (name, lm.group(1)),
                                  "kind": "method", "name": lm.group(1),
                                  "parent": name, "signature": lines[k].strip(),
                                  "code": "\n".join(lines[k:e]), "start": k, "end": e})
            i = j
        elif f:
            j = block_end(i, 0)
            name = re.match(r"^def\s+(\w+)", ln).group(1)
            units.append({"id": "func:%s" % name, "kind": "function", "name": name,
                          "parent": None, "signature": ln.strip(),
                          "code": "\n".join(lines[i:j]), "start": i, "end": j})
            i = j
        else:
            i += 1
    return units


def module_header(path):
    """Everything before the first class/def (imports, constants)."""
    lines = open(path).read().splitlines()
    out = []
    for ln in lines:
        if re.match(r"^(class |def )", ln):
            break
        out.append(ln)
    return "\n".join(out)


if __name__ == "__main__":
    import json, sys
    us = split_units(sys.argv[1])
    print(json.dumps([{k: u[k] for k in ("id", "kind", "name", "parent")} for u in us], indent=1))
    print("units:", len(us))
