"""Современное оформление для окон tkinter: светлая тема, плоские кнопки, крупные отступы."""
import sys

BG = "#f4f5f9"
CARD = "#ffffff"
INK = "#1a1c25"
MUTED = "#6a6f80"
LINE = "#e2e5ee"
OK = "#1f9d55"
BAD = "#d93025"
FONT = "Segoe UI"


def shade(color, k):
    """Чуть темнее (k<1) или светлее (k>1) цвета #rrggbb."""
    c = color.lstrip("#")
    rgb = [max(0, min(255, int(int(c[i:i + 2], 16) * k))) for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(rgb)


def apply_theme(root, accent="#3b6cf6"):
    """Подключает единый стиль. Безопасно вызывать на любой платформе."""
    try:
        if sys.platform.startswith("win"):
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # чёткий текст на экранах с масштабом
    except Exception:
        pass
    from tkinter import ttk
    s = ttk.Style(root)
    try:
        s.theme_use("clam")
    except Exception:
        pass
    dark = shade(accent, 0.85)
    root.configure(bg=BG)
    s.configure(".", background=CARD, foreground=INK, font=(FONT, 10), borderwidth=0, focuscolor=BG)
    s.configure("TFrame", background=CARD)
    s.configure("Bg.TFrame", background=BG)
    s.configure("Card.TFrame", background=CARD, relief="flat")
    s.configure("TLabel", background=CARD, foreground=INK)
    s.configure("Card.TLabel", background=CARD)
    s.configure("Muted.TLabel", background=CARD, foreground=MUTED)
    s.configure("CardMuted.TLabel", background=CARD, foreground=MUTED)
    s.configure("Title.TLabel", background=BG, font=(FONT, 20, "bold"))
    s.configure("Pill.TLabel", background=BG, font=(FONT, 11, "bold"))
    s.configure("H2.TLabel", font=(FONT, 12, "bold"))
    s.configure("CardH2.TLabel", background=CARD, font=(FONT, 12, "bold"))
    s.configure("Ok.TLabel", background=CARD, foreground=OK, font=(FONT, 13, "bold"))
    s.configure("Bad.TLabel", background=CARD, foreground=BAD, font=(FONT, 13, "bold"))
    s.configure("Link.TLabel", foreground=accent, background=CARD)
    s.configure("TButton", background=accent, foreground="#ffffff", padding=(16, 8), relief="flat", font=(FONT, 10, "bold"))
    s.map("TButton", background=[("disabled", "#c9ccd8"), ("pressed", dark), ("active", shade(accent, 0.93))],
          foreground=[("disabled", "#f4f5f9")])
    s.configure("Ghost.TButton", background=CARD, foreground=INK, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, borderwidth=1)
    s.map("Ghost.TButton", background=[("disabled", BG), ("pressed", LINE), ("active", BG)],
          foreground=[("disabled", "#a4a8b6")])
    s.configure("Danger.TButton", background=BAD)
    s.map("Danger.TButton", background=[("active", shade(BAD, 0.9))])
    s.configure("TEntry", fieldbackground=CARD, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, padding=7, borderwidth=1)
    s.map("TEntry", bordercolor=[("focus", accent)], lightcolor=[("focus", accent)], darkcolor=[("focus", accent)])
    s.configure("TCombobox", fieldbackground=CARD, background=CARD, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, padding=6, arrowcolor=MUTED)
    s.configure("TCheckbutton", background=CARD)
    s.configure("Card.TCheckbutton", background=CARD)
    s.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
    s.configure("TNotebook.Tab", background=BG, foreground=MUTED, padding=(20, 11), font=(FONT, 10, "bold"), borderwidth=0)
    s.map("TNotebook.Tab", background=[("selected", CARD)], foreground=[("selected", accent)])
    s.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=INK, rowheight=32, bordercolor=LINE, borderwidth=0)
    s.configure("Treeview.Heading", background=BG, foreground=MUTED, font=(FONT, 9, "bold"), padding=(8, 8), borderwidth=0)
    s.map("Treeview", background=[("selected", shade(accent, 1.0))], foreground=[("selected", "#ffffff")])
    s.configure("Vertical.TScrollbar", background=LINE, troughcolor=BG, arrowcolor=MUTED, borderwidth=0)
    # обычные виджеты tk: текстовые поля журналов
    root.option_add("*Text.background", CARD)
    root.option_add("*Text.foreground", INK)
    root.option_add("*Text.relief", "flat")
    root.option_add("*Text.borderWidth", 0)
    root.option_add("*Text.padX", 10)
    root.option_add("*Text.padY", 8)
    root.option_add("*Text.selectBackground", accent)
    root.option_add("*Text.highlightThickness", 1)
    root.option_add("*Text.highlightBackground", LINE)
    root.option_add("*Text.highlightColor", accent)
    return s
