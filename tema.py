"""Estilos compartidos del panel de Router IA."""
import tkinter as tk
from tkinter import ttk

PAPER = "#f6f8fa"
INK = "#172b39"
ACCENT = "#08695f"
SIDE = "#142635"
MINT = "#73e0bd"
MUTED = "#53697a"
FONT = "Helvetica Neue"


def apply(root):
    # El tema nativo Aqua puede pintar texto blanco sobre botones blancos en macOS.
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(bg=PAPER)
    style.configure(".", background=PAPER, foreground=INK, font=(FONT,14),
                    fieldbackground="white", selectbackground=ACCENT, selectforeground="white",
                    arrowcolor=INK, bordercolor="#cdd8de", focuscolor=ACCENT)
    for name, bg, fg, hover in [
        ("TButton","#e6edf1",INK,"#d9e5eb"),
        ("Primary.TButton",ACCENT,"white","#07584f"),
        ("New.TButton",MINT,SIDE,"#94ebd1"),
        ("Side.TButton","#223b4d","white","#31546a"),
        ("Tool.TButton","white","#354d5f","#eaf1f4"),
    ]:
        style.configure(name,background=bg,foreground=fg,lightcolor=bg,darkcolor=bg,bordercolor=bg,
                        padding=(12,8),width=0,relief="flat",font=(FONT,14,"bold"))
        style.map(name,background=[("disabled","#e3eaee"),("pressed",hover),("active",hover)],
                  foreground=[("disabled","#536674"),("!disabled",fg)],
                  bordercolor=[("focus",ACCENT),("!focus",bg)])
    style.configure("TNotebook.Tab",padding=(18,8),font=(FONT,14,"bold"))
    style.map("TNotebook.Tab",padding=[("selected",(18,8))],background=[("selected",ACCENT),("!selected","#e0e9f0")],
              foreground=[("selected","white"),("!selected",INK)])
    for control in ("TEntry","TCombobox","TSpinbox"):
        style.configure(control,padding=4)
        style.map(control,fieldbackground=[("disabled","#e8edf1"),("!disabled","white")],
                  foreground=[("disabled","#596875"),("!disabled",INK)])
    style.configure("Side.Treeview",rowheight=36,background=SIDE,fieldbackground=SIDE,foreground="#e2ebf1",
                    borderwidth=0,bordercolor=SIDE,lightcolor=SIDE,darkcolor=SIDE, font=(FONT,14))
    style.map("Side.Treeview",background=[("selected","#27485a")],foreground=[("selected","white")])
    style.configure("Side.TCheckbutton",background=SIDE,foreground="white",padding=3)
    style.map("Side.TCheckbutton",background=[("active","#27485a")],
              foreground=[("selected",MINT),("!selected","#d9e4ec")])
    style.configure("Composer.TCheckbutton",background="white",foreground=MUTED)
    style.configure("Vertical.TScrollbar",arrowsize=12,background="#dae3e9",troughcolor=PAPER,
                    bordercolor=PAPER,lightcolor=PAPER,darkcolor=PAPER)
    for widget in ("Text","Listbox"):
        for option,value in (("background","white"),("foreground",INK),("selectBackground",ACCENT),
                             ("selectForeground","white"),("font",(FONT,14))):
            root.option_add(f"*{widget}.{option}",value)
    root.option_add("*Text.insertBackground",INK)


def mark(parent, size, bg, color):
    icon=tk.Canvas(parent,width=size,height=size,bg=bg,highlightthickness=0)
    center=size/2
    for x,y in ((.2,.24),(.8,.24),(.5,.86)):
        x,y=x*size,y*size
        icon.create_line(center,center,x,y,width=size*.072,fill=color)
        r=size*.115
        icon.create_oval(x-r,y-r,x+r,y+r,fill=color,outline="")
    r=size*.15
    icon.create_oval(center-r,center-r,center+r,center+r,fill=bg,outline=color,width=size*.065)
    return icon
