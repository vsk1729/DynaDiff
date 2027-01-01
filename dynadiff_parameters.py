"""Bounded numeric parameter interpreter for supported LS-DYNA input forms."""
import ast
from collections import Counter
import math
import operator
import re

from dynadiff_cards import RawCard, real, resolve

FUNCTIONS = {
    "ABS": abs, "SQRT": math.sqrt, "SIN": math.sin, "COS": math.cos,
    "TAN": math.tan, "ASIN": math.asin, "ACOS": math.acos, "ATAN": math.atan,
    "ATAN2": math.atan2, "EXP": math.exp, "LOG": math.log, "LOG10": math.log10,
    "INT": math.trunc, "MIN": min, "MAX": max,
}
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Pow: math.pow}
NAME = r"[A-Za-z][A-Za-z0-9_]*"
REF = re.compile(r"([+-]?)&(" + NAME + r")$")
DEFINITION = re.compile(r"([RI])\s*(" + NAME + r")$", re.I)
DIRECTIVES = {base + suffix for base in ("PARAMETER", "PARAMETER_EXPRESSION")
              for suffix in ("", "_LOCAL", "_MUTABLE", "_NOECHO")}


def calculate(text, lookup):
    """Parse arithmetic syntax only. Never compile or execute input as code."""
    if len(text) > 512 or not re.fullmatch(r"[a-zA-Z0-9_&.,+*/() \t-]+", text):
        raise ValueError("invalid or oversized expression")
    text = re.sub(r"(?<![\w.])&(?=[A-Za-z])", "", text)
    text = re.sub(r"(?<![\w.])(\d+(?:\.\d*)?|\.\d+)[dD]([+-]?\d+)\b", r"\1E\2", text)
    if "&" in text or re.search(r"\d_\d|\b0[xXbBoO]", text):
        raise ValueError("unsupported numeric syntax")

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (float, int):
            value = float(node.value)
        elif isinstance(node, ast.Name):
            value = lookup(node.id.upper())
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        elif isinstance(node, ast.BinOp) and type(node.op) in OPS:
            value = OPS[type(node.op)](visit(node.left), visit(node.right))
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
              and node.func.id.upper() in FUNCTIONS and not node.keywords):
            value = FUNCTIONS[node.func.id.upper()](*(visit(arg) for arg in node.args))
        else:
            raise ValueError("unsupported expression or function")
        if not math.isfinite(value):
            raise ValueError("non-finite expression result")
        return float(value)

    try:
        tree = ast.parse(text.strip().upper(), mode="eval")
        if sum(1 for _ in ast.walk(tree)) > 128:
            raise ValueError("expression too complex")
        return visit(tree.body)
    except (SyntaxError, ArithmeticError, TypeError, RecursionError) as exc:
        raise ValueError(f"invalid numeric expression ({exc})") from exc


def declarations(line, expression):
    if expression:
        match = re.match(r"^\s*([RIri]\s*" + NAME + r")\s*[,=]\s*(.+)$", line)
        if match:
            return [match.groups()]
        if len(line) > 10 and DEFINITION.fullmatch(line[:10].strip()):
            return [(line[:10].strip(), line[10:].strip())]
        raise ValueError("expected a typed name and expression")
    values = line.split(",") if "," in line else [line[i:i+10] for i in range(0, len(line), 10)]
    while values and not values[-1].strip():
        values.pop()
    if not values or len(values) % 2:
        raise ValueError("expected numeric parameter name/value pairs")
    return [(a.strip(), b.strip()) for a,b in zip(values[::2], values[1::2]) if a.strip() or b.strip()]


def split_values(line):
    """Keep commas in function arguments within an inline expression."""
    depth = start = 0
    result = []
    for i, ch in enumerate(line):
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
        elif ch == "," and depth == 0:
            result.append(line[start:i])
            start = i+1
        if depth not in (0, 1):
            raise ValueError("invalid inline expression brackets")
    if depth:
        raise ValueError("missing > in inline expression")
    return result + [line[start:]]


def fixed_values(card, line, index, pending):
    if card == "NODE":
        widths = [8,16,16,16,8,8]
    elif card.startswith("ELEMENT_SHELL") or card == "ELEMENT_SOLID":
        widths = [16]*5 if card == "ELEMENT_SHELL_THICKNESS" and pending else [8]*10
    elif card.startswith("DEFINE_CURVE") and index > int(card.endswith("_TITLE")):
        widths = [20,20]
    elif card == "PART" or card.startswith(("MAT_", "SECTION_", "CONSTRAINED_SPOTWELD")) or card == "ELEMENT_BEAM":
        widths = [10]*8
    else:
        _, layout, title, with_id, _ = resolve(card)
        slots = layout[min(max(0, index-int(title or with_id)), len(layout)-1)]
        widths = [slot[2] for slot in slots]
        if not widths or any(slot[1] != sum(widths[:i]) for i,slot in enumerate(slots)):
            raise ValueError("use comma-separated fields for this parameterized card")
    parts, start = [], 0
    for width in widths:
        parts.append(line[start:start+width].strip())
        start += width
    if line[start:].strip() or any(len(s.split()) > 1 for s in parts):
        return line.split()
    while parts and not parts[-1]:
        parts.pop()
    return parts


class Parameters:
    def __init__(self):
        self.scopes = [{}]
        self.records = {}
        self.counts = Counter()

    def find(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        raise ValueError(f"undefined or forward parameter &{name}")

    def define(self, card, line, source, path):
        if card not in DIRECTIVES:
            raise ValueError(f"unsupported parameter directive *{card}")
        expression = card.startswith("PARAMETER_EXPRESSION")
        local = card.endswith("_LOCAL")
        scope = self.scopes[-1] if local else self.scopes[0]
        for token, raw in declarations(line, expression):
            match = DEFINITION.fullmatch(token.upper())
            if not match:
                raise ValueError(f"expected an R or I parameter, got {token}")
            dtype, name = match.groups()
            if name in scope and not (scope[name]["mutable"] or card.endswith("_MUTABLE")):
                raise ValueError(f"duplicate parameter {name}")
            refs = {}
            def lookup(key):
                row = self.find(key)
                refs[row["key"]] = row
                return row["value"]
            if expression:
                value = calculate(raw, lookup)
            elif REF.fullmatch(raw):
                value = calculate(raw, lookup)
            else:
                value = real(raw)
            if dtype == "I":
                if not float(value).is_integer() or abs(value) >= 2**53:
                    raise ValueError(f"expected exact integer for {name}")
                value = int(value)
            base = f"{path}::{name}" if local else name
            self.counts[base] += 1
            key = base if self.counts[base] == 1 else f"{base} #{self.counts[base]}"
            record = dict(key=key, name=name, dtype=dtype, raw=raw, value=value,
                          source=source, directive=card, local=local, mutable=card.endswith("_MUTABLE"),
                          inputs=list(refs), uses=0, examples=[])
            for parent in refs.values():
                self.note(parent, f"{source} · defines {key}")
            scope[name] = self.records[key] = record
            yield key, dict(value=value, expression=raw, dtype=dtype)

    @staticmethod
    def note(row, example):
        row["uses"] += 1
        if len(row["examples"]) < 5:
            row["examples"].append(example)

    def substitute(self, card, line, source, index, pending):
        if card == "TITLE" or (not index and (card == "PART" or card.endswith("_TITLE"))):
            return line
        if not index and card.endswith("_ID") and card != "CONSTRAINED_SPOTWELD_ID":
            head = line.split(",", 1)[0] if "," in line else line[:10]
            if "&" not in head and "<" not in head:
                return line
            if "," not in line:
                line = head + "," + line[10:]
        if card.startswith("INCLUDE"):
            raise ValueError("parameterized include paths are unsupported")
        if "," in line or "<" in line:
            parts = split_values(line)
        else:
            try:
                parts = fixed_values(card, line, index, pending)
            except RawCard as exc:
                raise ValueError(f"unsupported parameterized card *{card}") from exc
        for i, part in enumerate(parts):
            if i and not index and card.endswith("_ID") and card != "CONSTRAINED_SPOTWELD_ID":
                break
            field = part.strip()
            if "&" not in field and "<" not in field:
                continue
            refs = {}
            def lookup(key):
                row = self.find(key)
                refs[row["key"]] = row
                return row["value"]
            match = REF.fullmatch(field)
            if match:
                value = lookup(match[2].upper()) * (-1 if match[1] == "-" else 1)
            elif field.startswith("<") and field.endswith(">"):
                value = calculate(field[1:-1], lookup)
            else:
                raise ValueError(f"unsupported parameter field {field}")
            parts[i] = str(int(value)) if float(value).is_integer() and abs(value) < 2**53 else str(value)
            for row in refs.values():
                self.note(row, f"{source} · {card} field {i+1} · {field} → {parts[i]}")
        return ",".join(parts)


def compare_parameters(a, b):
    rows, counts = [], Counter()
    for key in sorted(a.records.keys() | b.records.keys()):
        x, y = a.records.get(key), b.records.get(key)
        if not x or not y:
            status = "added" if y else "removed"
        elif any(x[k] != y[k] for k in ("raw","dtype","directive","inputs")):
            status = "modified"
        elif x["value"] != y["value"]:
            status = "indirect"
        else:
            status = "unchanged"
        counts[status] += 1
        rows.append(dict(key=key, status=status, baseline=x, candidate=y))
    return dict(counts=dict(counts), records=rows)


def print_parameters(report):
    print("Numeric parameters ·", report["counts"])
    for row in report["records"]:
        if row["status"] == "unchanged":
            continue
        print(" ", row["key"], row["status"])
        for side in ("baseline", "candidate"):
            info = row[side]
            if info:
                print(f"    {side} · {info['source']} · {info['raw']} → {info['value']} · {info['uses']} uses")
                for example in info["examples"]:
                    print("      ", example)
