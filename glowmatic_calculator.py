#!/usr/bin/env python3
"""
GLOWMATIC — a scientific calculator with a glassy neon look.

Run:  python glowmatic_calculator.py        (needs only Python 3 + Tkinter)

Features
  * Safe expression engine (AST based, no eval) with implicit multiplication
  * sin cos tan, inverse trig (2nd), ln log, e^x, 10^x, sqrt, x^2, x^3, x^y, n!, 1/x, |x|, %
  * DEG / RAD switch, Ans memory, +/- toggle, live result preview while you type
  * Animated accent bar, hover/press animations, glow-bordered display
  * Full keyboard support:  0-9 . + - * / ^ ( ) %   Enter = Backspace Esc p(pi)
"""
import ast
import colorsys
import math
import re
import tkinter as tk
import tkinter.font as tkfont

# ───────────────────────────── palette ──────────────────────────────
BG = "#0a0c1a"
PANEL = "#0e1230"
CYAN = "#5ef2ff"
VIOLET = "#a66bff"
PINK = "#ff5fa2"
TEXT = "#f2f4ff"
MUTED = "#6b73b5"

STYLES = {
    #          fill       hover      text     outline
    "num":   ("#1b2147", "#27305f", TEXT,    "#2c3570"),
    "fn":    ("#12163a", "#1d2452", CYAN,    "#262e66"),
    "op":    ("#2b1e60", "#3b2a84", "#cdb0ff", "#4a3a9a"),
    "eq":    (PINK,      "#ff86b9", "#1b0a16", "#ffb3d3"),
    "clear": ("#3a1530", "#56204a", "#ff7aa8", "#6a2a58"),
    "mode":  ("#101433", "#1b2150", "#8d96d9", "#252d64"),
}
ACTIVE = (CYAN, "#8ff7ff", "#06121a", "#c4fbff")


# ───────────────────────────── helpers ──────────────────────────────
def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp_color(a, b, t):
    ra, rb = hex_to_rgb(a), hex_to_rgb(b)
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(ra, rb))


def rrect(c, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


# ──────────────────────────── math engine ───────────────────────────
TOKEN = re.compile(
    r"\d+\.?\d*|\.\d+|sin⁻¹|cos⁻¹|tan⁻¹|sin|cos|tan|ln|log|√|abs|fact|Ans|π|e"
    r"|[-−+×÷*/^%()]"
)
FUNCS = {"sin", "cos", "tan", "sin⁻¹", "cos⁻¹", "tan⁻¹", "ln", "log", "√", "abs", "fact"}
CONSTS = {"π", "e", "Ans"}
PYNAME = {"sin⁻¹": "asin", "cos⁻¹": "acos", "tan⁻¹": "atan", "√": "sqrt", "π": "pi",
          "Ans": "ans", "×": "*", "÷": "/", "−": "-", "^": "**", "%": "*0.01"}


class CalcError(Exception):
    pass


def to_python(expr):
    """Turn the pretty display string into a Python expression string."""
    expr = expr.replace(" ", "")
    toks = TOKEN.findall(expr)
    if "".join(toks) != expr:
        raise CalcError("syntax")
    out, prev = [], None  # prev: 'val' (ends a value) or other
    for t in toks:
        is_num = t[0].isdigit() or t[0] == "."
        starts_val = is_num or t in CONSTS or t in FUNCS or t == "("
        if prev == "val" and starts_val:
            out.append("*")                       # implicit multiplication
        out.append(PYNAME.get(t, t))
        if is_num or t in CONSTS or t in (")", "%"):
            prev = "val"
        else:
            prev = None
    return "".join(out)


def _fact(x):
    if x < 0 or x != int(x) or x > 170:
        raise CalcError("domain")
    return float(math.factorial(int(x)))


def evaluate(expr, ans=0.0, deg=True):
    """Safely evaluate a display expression and return a float."""
    open_p = expr.count("(") - expr.count(")")
    src = to_python(expr + ")" * max(open_p, 0))
    to_rad = (lambda x: math.radians(x)) if deg else (lambda x: x)
    from_rad = (lambda x: math.degrees(x)) if deg else (lambda x: x)

    def asin(x): return from_rad(math.asin(x))
    def acos(x): return from_rad(math.acos(x))
    def atan(x): return from_rad(math.atan(x))

    funcs = {
        "sin": lambda x: math.sin(to_rad(x)), "cos": lambda x: math.cos(to_rad(x)),
        "tan": lambda x: math.tan(to_rad(x)), "asin": asin, "acos": acos, "atan": atan,
        "ln": math.log, "log": math.log10, "sqrt": math.sqrt, "abs": abs, "fact": _fact,
    }
    names = {"pi": math.pi, "e": math.e, "ans": float(ans)}

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id in names:
            return names[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add): return a + b
            if isinstance(n.op, ast.Sub): return a - b
            if isinstance(n.op, ast.Mult): return a * b
            if isinstance(n.op, ast.Div): return a / b
            if isinstance(n.op, ast.Pow): return a ** b
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                and n.func.id in funcs and len(n.args) == 1 and not n.keywords):
            return funcs[n.func.id](ev(n.args[0]))
        raise CalcError("syntax")

    try:
        val = ev(ast.parse(src, mode="eval"))
    except CalcError:
        raise
    except (ValueError, ZeroDivisionError, OverflowError, SyntaxError, TypeError):
        raise CalcError("math")
    if isinstance(val, complex) or val != val or val in (math.inf, -math.inf):
        raise CalcError("math")
    return val


def fmt(x):
    if abs(x) < 1e-14:
        return "0"
    if x == int(x) and abs(x) < 1e15:
        return str(int(x))
    s = f"{x:.12g}"
    if "e" in s:
        m, e = s.split("e")
        return f"{m}×10^{int(e)}"
    return s


# ─────────────────────────────── widgets ────────────────────────────
class Btn(tk.Canvas):
    def __init__(self, master, text, w, h, kind, command, font):
        super().__init__(master, width=w, height=h, bg=BG, highlightthickness=0, bd=0, cursor="hand2")
        self.w, self.h, self.command = w, h, command
        self.kind, self.active = kind, False
        self._t, self._target = 0.0, 0.0
        self.shape = rrect(self, 4, 4, w - 4, h - 4, 18, fill="", outline="", width=1.5)
        self.label = self.create_text(w / 2, h / 2, text=text, font=font)
        self._paint()
        self.bind("<Enter>", lambda e: self._hover(1.0))
        self.bind("<Leave>", lambda e: self._hover(0.0))
        self.bind("<ButtonPress-1>", self._down)
        self.bind("<ButtonRelease-1>", self._up)

    def _style(self):
        return ACTIVE if self.active else STYLES[self.kind]

    def _paint(self, pressed=False):
        fill, hov, fg, edge = self._style()
        col = lerp_color(fill, hov, self._t)
        if pressed:
            col = lerp_color(col, "#000000", 0.25)
        self.itemconfig(self.shape, fill=col, outline=lerp_color(edge, "#ffffff", self._t * 0.25))
        self.itemconfig(self.label, fill=fg)

    def _hover(self, target):
        self._target = target
        self._step()

    def _step(self):
        if abs(self._t - self._target) < 0.01:
            self._t = self._target
            self._paint()
            return
        self._t += (self._target - self._t) * 0.45
        self._paint()
        self.after(16, self._step)

    def _down(self, _):
        self._paint(pressed=True)
        self.coords(self.label, self.w / 2, self.h / 2 + 1)

    def _up(self, e):
        self.coords(self.label, self.w / 2, self.h / 2)
        self._paint()
        if 0 <= e.x <= self.w and 0 <= e.y <= self.h:
            self.command()

    def set_text(self, t):
        self.itemconfig(self.label, text=t)

    def set_active(self, on):
        self.active = on
        self._paint()


# ───────────────────────────────── app ──────────────────────────────
CELL_W, CELL_H, PAD = 82, 56, 14
DISP_W, DISP_H = CELL_W * 5, 176

SECOND = {"sin": ("sin⁻¹", "sin⁻¹("), "cos": ("cos⁻¹", "cos⁻¹("), "tan": ("tan⁻¹", "tan⁻¹("),
          "ln": ("eˣ", "e^("), "log": ("10ˣ", "10^("), "x²": ("x³", "^3")}
FIRST = {"sin": "sin(", "cos": "cos(", "tan": "tan(", "ln": "ln(", "log": "log(", "x²": "^2"}


class Glowmatic(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GLOWMATIC · Scientific Calculator")
        self.configure(bg=BG)
        self.resizable(False, False)

        fams = set(tkfont.families())
        pick = lambda *n: next((x for x in n if x in fams), "Helvetica")
        self.ui = pick("Segoe UI", "SF Pro Display", "Helvetica Neue", "Inter", "Ubuntu", "DejaVu Sans")
        self.mono = pick("JetBrains Mono", "Cascadia Code", "Consolas", "Menlo", "DejaVu Sans Mono", "Courier")

        self.expr, self.ans, self.deg = "", 0.0, True
        self.second, self.done, self.error = False, False, False
        self.last_line = ""
        self.phase = 0.0

        self._build_display()
        self._build_keys()
        self._bind_keys()
        self._animate()
        self._refresh()
        self.update_idletasks()
        x = (self.winfo_screenwidth() - self.winfo_width()) // 2
        y = max((self.winfo_screenheight() - self.winfo_height()) // 3, 0)
        self.geometry(f"+{x}+{y}")

    # ── display ──
    def _build_display(self):
        top = tk.Frame(self, bg=BG)
        top.pack(padx=PAD, pady=(PAD, 0))
        c = self.disp = tk.Canvas(top, width=DISP_W, height=DISP_H, bg=BG, highlightthickness=0)
        c.pack()
        # glow border: stacked outlines fading outward
        for i, t in enumerate((0.9, 0.55, 0.3, 0.12)):
            rrect(c, 2 + i, 2 + i, DISP_W - 2 - i, DISP_H - 2 - i, 26 - i,
                  fill="", outline=lerp_color(BG, VIOLET if i % 2 else CYAN, t), width=1)
        rrect(c, 7, 7, DISP_W - 7, DISP_H - 7, 22, fill=PANEL, outline="")
        c.create_text(24, 24, text="◆  GLOWMATIC", anchor="w", fill=MUTED, font=(self.ui, 9, "bold"))
        self.mode_txt = c.create_text(DISP_W - 24, 24, anchor="e", fill=CYAN, font=(self.ui, 9, "bold"))
        self.hist_txt = c.create_text(DISP_W - 24, 56, anchor="e", fill=MUTED, font=(self.mono, 11))
        self.expr_txt = c.create_text(DISP_W - 24, 98, anchor="e", fill="#c9cdf5", font=(self.mono, 20))
        self.res_txt = c.create_text(DISP_W - 24, 142, anchor="e", fill=TEXT, font=(self.ui, 38, "bold"))
        # animated accent bar
        self.bar = tk.Canvas(self, width=DISP_W, height=4, bg=BG, highlightthickness=0)
        self.bar.pack(padx=PAD, pady=(10, 0))
        self.segs = [self.bar.create_rectangle(i * DISP_W / 50, 0, (i + 1) * DISP_W / 50 + 1, 4,
                                               fill=CYAN, width=0) for i in range(50)]

    def _fit(self, item, text, family, weight, sizes, max_w):
        for s in sizes:
            f = tkfont.Font(family=family, size=s, weight=weight)
            if f.measure(text) <= max_w:
                break
        if f.measure(text) > max_w:
            text = "…" + text
            while len(text) > 2 and f.measure(text) > max_w:
                text = "…" + text[2:]
        self.disp.itemconfig(item, text=text, font=f)

    def _refresh(self):
        c = self.disp
        c.itemconfig(self.mode_txt, text=("2nd   " if self.second else "") + ("DEG" if self.deg else "RAD"))
        self._fit(self.hist_txt, self.last_line, self.mono, "normal", (11, 10, 9), DISP_W - 48)
        self._fit(self.expr_txt, self.expr or "0", self.mono, "normal", (20, 17, 14, 12), DISP_W - 48)
        if self.error:
            self._fit(self.res_txt, "Error", self.ui, "bold", (38,), DISP_W - 48)
            c.itemconfig(self.res_txt, fill=PINK)
            return
        text, color = "", MUTED
        if self.done:
            text, color = fmt(self.ans), TEXT
        elif self.expr:
            try:
                text = fmt(evaluate(self.expr, self.ans, self.deg))
            except CalcError:
                text = ""
        else:
            text, color = "0", MUTED
        self._fit(self.res_txt, text, self.ui, "bold", (38, 32, 26, 21, 17), DISP_W - 48)
        c.itemconfig(self.res_txt, fill=color if not self.done else MUTED)
        if self.done:
            self._fade(0)

    def _fade(self, i):
        if i > 8 or not self.done:
            return
        self.disp.itemconfig(self.res_txt, fill=lerp_color(MUTED, TEXT, i / 8))
        self.after(22, lambda: self._fade(i + 1))

    def _animate(self):
        self.phase += 0.012
        for i, s in enumerate(self.segs):
            k = 0.5 + 0.5 * math.sin(2 * math.pi * (i / 50 + self.phase))
            r, g, b = colorsys.hsv_to_rgb(0.48 + 0.44 * k, 0.62, 1.0)
            self.bar.itemconfig(s, fill="#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255)))
        self.after(50, self._animate)

    # ── keypad ──
    def _build_keys(self):
        grid = tk.Frame(self, bg=BG)
        grid.pack(padx=PAD - 4, pady=(8, PAD - 4))
        bf = tkfont.Font(family=self.ui, size=13, weight="bold")
        bf_small = tkfont.Font(family=self.ui, size=12, weight="bold")
        self.keys = {}
        L = [
            [("2nd", "mode"), ("DEG", "mode"), ("π", "fn"), ("e", "fn"), ("⌫", "clear")],
            [("sin", "fn"), ("cos", "fn"), ("tan", "fn"), ("ln", "fn"), ("log", "fn")],
            [("x²", "fn"), ("√", "fn"), ("xʸ", "fn"), ("n!", "fn"), ("1/x", "fn")],
            [("(", "fn"), (")", "fn"), ("%", "fn"), ("|x|", "fn"), ("AC", "clear")],
            [("7", "num"), ("8", "num"), ("9", "num"), ("÷", "op"), ("Ans", "fn")],
            [("4", "num"), ("5", "num"), ("6", "num"), ("×", "op"), ("±", "fn")],
            [("1", "num"), ("2", "num"), ("3", "num"), ("−", "op")],
            [("0", "num", 2), (".", "num"), ("+", "op")],
        ]
        for r, row in enumerate(L):
            col = 0
            for item in row:
                label, kind = item[0], item[1]
                span = item[2] if len(item) > 2 else 1
                font = bf if label in "0123456789.+−×÷=" else bf_small
                b = Btn(grid, label, CELL_W * span, CELL_H, kind, lambda l=label: self.press(l), font)
                b.grid(row=r, column=col, columnspan=span)
                self.keys[label] = b
                col += span
        eq = Btn(grid, "=", CELL_W, CELL_H * 2, "eq", lambda: self.press("="),
                 tkfont.Font(family=self.ui, size=22, weight="bold"))
        eq.grid(row=6, column=4, rowspan=2)
        self.keys["="] = eq

    def _bind_keys(self):
        km = {"*": "×", "/": "÷", "-": "−", "+": "+", "^": "xʸ", "%": "%", "(": "(", ")": ")", ".": "."}
        def on_key(e):
            ch = e.char
            if ch and ch in "0123456789":
                self.press(ch)
            elif ch in km:
                self.press(km[ch])
            elif ch == "p":
                self.press("π")
            elif ch == "=":
                self.press("=")
        self.bind("<Key>", on_key)
        self.bind("<Return>", lambda e: self.press("="))
        self.bind("<KP_Enter>", lambda e: self.press("="))
        self.bind("<BackSpace>", lambda e: self.press("⌫"))
        self.bind("<Escape>", lambda e: self.press("AC"))

    # ── behaviour ──
    def _put(self, text):
        starts_op = text in ("+", "−", "×", "÷", "^2", "^3", "^", "%")
        if self.error:
            self.expr, self.error, self.done = "", False, False
        if self.done:
            self.expr = "Ans" if starts_op else ""
            self.done = False
        self.expr += text

    def press(self, k):
        if k == "AC":
            self.expr, self.done, self.error, self.second = "", False, False, False
            self.keys["2nd"].set_active(False)
        elif k == "⌫":
            if self.error or self.done:
                self.expr, self.done, self.error = "", False, False
            else:
                self.expr = re.sub(r"(sin⁻¹\(|cos⁻¹\(|tan⁻¹\(|sin\(|cos\(|tan\(|ln\(|log\(|√\(|abs\(|fact\(|e\^\(|Ans|.)$",
                                   "", self.expr)
        elif k == "2nd":
            self.second = not self.second
            self.keys["2nd"].set_active(self.second)
            for base, (alt, _) in SECOND.items():
                self.keys[base].set_text(alt if self.second else base)
        elif k == "DEG":
            self.deg = not self.deg
            self.keys["DEG"].set_text("DEG" if self.deg else "RAD")
            self.keys["DEG"].set_active(not self.deg)
        elif k == "=":
            self._equals()
            return
        elif k in SECOND:
            self._put(SECOND[k][1] if self.second else FIRST[k])
            if self.second:
                self.press("2nd")
        elif k == "xʸ":
            self._put("^")
        elif k == "√":
            self._put("√(")
        elif k == "n!":
            self._put("fact(")
        elif k == "|x|":
            self._put("abs(")
        elif k == "1/x":
            self._put("1÷(")
        elif k == "±":
            if not self.expr or self.error:
                self._put("−")
            elif self.expr.startswith("−(") and self.expr.endswith(")"):
                self.expr = self.expr[2:-1]
            else:
                self.expr = "−(" + self.expr + ")"
            if self.done:
                self.done = False
        elif k in ("π", "e", "Ans", "(", ")", "%", ".", "+", "−", "×", "÷") or k.isdigit():
            if k == "(" and self.done:
                self.done, self.expr = False, ""
            self._put(k)
        self._refresh()

    def _equals(self):
        if not self.expr or self.done:
            return
        try:
            val = evaluate(self.expr, self.ans, self.deg)
        except CalcError:
            self.error = True
            self._refresh()
            return
        closed = self.expr + ")" * max(self.expr.count("(") - self.expr.count(")"), 0)
        self.expr = closed
        self.last_line = f"{closed} = {fmt(val)}"
        self.ans, self.done = val, True
        self._refresh()


if __name__ == "__main__":
    Glowmatic().mainloop()
