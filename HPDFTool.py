# -*- coding: utf-8 -*-
# Copyright (c) 2026 HIUWAHWONG
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This program is free software: you can redistribute it and/or modify it under
# the terms of the GNU Affero General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option) any
# later version. It is distributed WITHOUT ANY WARRANTY; see the LICENSE file.
#
# HPDFTool uses PyMuPDF, which is licensed under the GNU AGPL v3.0.
"""
HPDFTool - a lightweight, offline PDF utility.

Tools: merge, split and extract, rotate and delete pages, compress,
preview with text extraction, and open-password protection.

All PDF work runs on one background worker thread. Results return to the
Tk thread through a queue, so the window never blocks on large files.
Dependencies: pip install pymupdf pillow
Optional: pip install tkinterdnd2 (enables drag-and-drop).
"""
import os
import platform
import ctypes
import queue
import re
import threading
import webbrowser

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk, simpledialog

try:
    import pymupdf as fitz  # Current PyMuPDF package name
except ImportError:  # Legacy package name
    import fitz
from PIL import Image, ImageTk

try:  # Optional drag-and-drop; the app works without it.
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except ImportError:
    TkinterDnD = None
    DND_FILES = None
    HAS_DND = False

APP_NAME = "HPDFTool"
REPO_URL = "https://github.com/HIUWAHWONG/HPDFTool"
PDF_TYPES = [("PDF files", "*.pdf")]
ROTATIONS = {"90° clockwise": 90, "180°": 180, "270° clockwise": 270}

# Warm off-white sidebar, white workspace, dark controls, hairline dividers.
C = dict(
    bg="#FFFFFF", side="#F8F9FA", side_hover="#EEF0F3", side_active="#111827",
    side_text="#4B5563", text="#111827", sub="#6B7280", border="#E5E7EB",
    canvas="#EEF0F3", accent="#111827", accent_h="#374151", disabled="#D1D5DB",
)
FAMILY = "Arial"  # Replaced with a system UI font when the window is created


def font(size, bold=False):
    return (FAMILY, size, "bold") if bold else (FAMILY, size)


def pick_family(root):
    try:
        families = set(tkfont.families(root))
    except Exception:
        return FAMILY
    for name in ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Noto Sans", "DejaVu Sans", "Arial"):
        if name in families:
            return name
    return FAMILY


# ============================================================
#  PDF engine (runs on the worker thread only; no Tk calls)
# ============================================================
def parse_ranges(text, n):
    """Parse a 1-based page list such as '1-3, 5, 8-' into 0-based indexes."""
    pages = []
    for part in re.split(r"[,\s]+", text.strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)?\s*-\s*(\d+)?", part)
        if m:
            a, b = int(m.group(1) or 1), int(m.group(2) or n)
        elif part.isdigit():
            a = b = int(part)
        else:
            raise ValueError(f"Invalid page range: {part}")
        if a < 1 or b > n or a > b:
            raise ValueError(f"Page range out of bounds: {part} (the document has {n} pages)")
        pages.extend(range(a - 1, b))
    if not pages:
        raise ValueError("Enter a page range such as 1-3, 5, 8-.")
    return sorted(set(pages))


def open_document(path, password=None):
    """Open a PDF for processing, raising ValueError with a readable message on failure."""
    name = os.path.basename(path)
    try:
        doc = fitz.open(path)
    except Exception:
        raise ValueError(f"{name} could not be read. It may be corrupted or not a PDF.") from None
    try:
        if doc.needs_pass and not (password and doc.authenticate(password)):
            raise ValueError(f"Incorrect or missing password for {name}.")
        if doc.page_count == 0:
            raise ValueError(f"{name} has no pages.")
    except ValueError:
        doc.close()
        raise
    except Exception:
        doc.close()
        raise ValueError(f"{name} is damaged and cannot be processed.") from None
    return doc


def file_locked(path):
    try:
        with fitz.open(path) as doc:
            return bool(doc.needs_pass)
    except Exception:
        return False  # Invalid files are reported when the job opens them.


def merge_job(files, passwords, out):
    """Copy pages natively (links, annotations, form widgets) and rebuild bookmarks."""
    result = fitz.open()
    toc, prev_level = [], 0
    try:
        for path in files:
            with open_document(path, passwords.get(path)) as src:
                offset = result.page_count
                result.insert_pdf(src, links=True, annots=True, widgets=True)
                for level, title, page in src.get_toc(simple=True):
                    level = max(1, min(level, prev_level + 1))  # Keep outline levels valid.
                    prev_level = level
                    toc.append([level, title, page + offset])
        if toc:
            result.set_toc(toc)
        result.save(out, garbage=3, deflate=True)
    finally:
        result.close()
    return f"Merged {len(files)} files: {out}"


def split_job(path, password, text, mode, dest):
    base = os.path.splitext(os.path.basename(path))[0]
    with open_document(path, password) as src:
        pages = parse_ranges(text, src.page_count)
        if mode == "one":
            src.select(pages)
            src.save(dest, garbage=3, deflate=True)
            return f"Extracted {len(pages)} pages: {dest}"
        for p in pages:
            with fitz.open() as one:
                one.insert_pdf(src, from_page=p, to_page=p, links=True, annots=True, widgets=True)
                one.save(os.path.join(dest, f"{base}_page{p + 1}.pdf"), garbage=3, deflate=True)
    return f"Saved {len(pages)} single-page files: {dest}"


def edit_pages_job(path, password, text, degrees, delete, out):
    with open_document(path, password) as doc:
        pages = parse_ranges(text, doc.page_count)
        if delete:
            if len(pages) >= doc.page_count:
                raise ValueError("Cannot delete every page in the document.")
            for p in sorted(pages, reverse=True):
                doc.delete_page(p)
        else:
            for p in pages:
                page = doc[p]
                page.set_rotation((page.rotation + degrees) % 360)
        doc.save(out, garbage=3, deflate=True)
    action = f"Deleted {len(pages)} pages" if delete else f"Rotated {len(pages)} pages"
    return f"{action}: {out}"


def compress_job(path, password, out, downsample):
    before = os.path.getsize(path)
    with open_document(path, password) as doc:
        if downsample:  # Opt-in: only raster images above 200 DPI are resampled.
            doc.rewrite_images(dpi_threshold=200, dpi_target=150, quality=75)
        doc.save(out, garbage=4, deflate=True)
    after = os.path.getsize(out)
    return f"Compressed {before / 1024:.0f} KB to {after / 1024:.0f} KB: {out}"


def protect_job(path, source_password, out, new_password):
    with open_document(path, source_password) as doc:
        doc.save(out, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw=new_password,
                 owner_pw=new_password, garbage=3, deflate=True)
    return f"Password set (AES-256): {out}"


def unlock_job(path, source_password, out):
    with open_document(path, source_password) as doc:
        doc.save(out, encryption=fitz.PDF_ENCRYPT_NONE, garbage=3, deflate=True)
    return f"Saved an unlocked copy: {out}"


def open_preview_job(path, password):
    return open_document(path, password)


def preview_page_job(doc, index, max_w, max_h):
    page = doc[index]
    zoom = max(0.2, min(max_w / page.rect.width, max_h / page.rect.height, 3.0))
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    return image, page.get_text()


def export_text_job(doc, out):
    parts = [f"--- Page {i + 1} ---\n{page.get_text()}" for i, page in enumerate(doc)]
    with open(out, "w", encoding="utf-8") as handle:
        handle.write("\n\n".join(parts))
    return f"Exported text from {doc.page_count} pages: {out}"


# ============================================================
#  UI helpers
# ============================================================
def make_card(parent, title=None):
    card = tk.Frame(parent, bg="#FFFFFF", highlightbackground=C["border"], highlightthickness=1)
    if title:
        tk.Label(card, text=title, bg="#FFFFFF", fg=C["text"], font=font(11, True)).pack(
            anchor="w", padx=16, pady=(12, 4))
    return card


def caption(parent, text, **kw):
    opts = dict(bg="#FFFFFF", fg=C["sub"], font=font(9), anchor="w", justify="left", wraplength=640)
    opts.update(kw)
    return tk.Label(parent, text=text, **opts)


def fail(title):
    """Build an error handler that shows the message in a popup."""
    return lambda ex: messagebox.showerror(title, str(ex))


class App:
    PAGE_TITLES = {"merge": "Merge PDFs", "split": "Split & extract", "pages": "Rotate & delete pages",
                   "compress": "Compress", "preview": "Preview & text", "security": "Password protection"}
    HINTS = {"merge": "Combine PDFs in the order shown. Drag rows or use Move up and Move down.",
             "split": "Extract page ranges such as 1-3, 5, 8- into one PDF, or save each page separately.",
             "pages": "Rotate or delete pages. Pages are copied natively; their content is not re-rendered.",
             "compress": "Remove redundant objects. Text and vector graphics are left untouched.",
             "preview": "Browse pages, then copy their text or export the whole document as .txt.",
             "security": "Set an AES-256 open password, or save an unlocked copy of a protected PDF."}

    def __init__(self, root):
        global FAMILY
        self.root = root
        FAMILY = pick_family(root)
        root.title(f"{APP_NAME} - PDF Tools")
        root.geometry("1080x700")
        root.minsize(900, 600)
        root.configure(bg=C["bg"])

        self.status = tk.StringVar(value="Ready")
        self.activity = tk.StringVar(value="")
        self.file_vars = {k: tk.StringVar() for k in ("split", "pages", "compress", "security", "preview")}
        self._ui_queue = queue.Queue()
        self._jobs = queue.Queue()
        self._active = 0
        self._drag_iid = None
        self._preview_gen = 0
        self._preview_after = None
        self.preview_doc = None
        self.preview_image = None
        self.preview_page = 0
        self.preview_count = 0
        self.pages = {}
        self.nav = {}
        self.cur = None

        self.setup_style()
        threading.Thread(target=self._worker_loop, daemon=True).start()
        self.build_shell()
        builders = (("merge", self.build_merge), ("split", self.build_split), ("pages", self.build_pages),
                    ("compress", self.build_compress), ("preview", self.build_preview),
                    ("security", self.build_security))
        for key, build in builders:
            build(self.page_frame(key))
        if HAS_DND:
            root.drop_target_register(DND_FILES)
            root.dnd_bind("<<Drop>>", self.on_drop)
        self.show_page("merge")
        self.root.after(50, self._pump)

    # ------------------------------------------------------------
    #  Background worker
    # ------------------------------------------------------------
    def _worker_loop(self):
        """Runs queued PDF jobs one at a time, so documents are never processed concurrently."""
        while True:
            work, on_done, on_error = self._jobs.get()
            try:
                result = work(self.post)
            except Exception as ex:
                self.post(lambda e=ex, f=on_error: self._job_failed(f, e))
            else:
                self.post(lambda r=result, f=on_done: self._job_done(f, r))

    def post(self, fn):
        """Queue a callable for the Tk thread. Safe to call from the worker."""
        self._ui_queue.put(fn)

    def _pump(self):
        while True:
            try:
                fn = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception as ex:  # Keep the event pump alive if one callback fails.
                self.set_status(f"Error: {ex}")
        self.root.after(50, self._pump)

    def run_task(self, label, work, on_done=None, on_error=None):
        """Queue work(post) on the worker. on_done(result) and on_error(ex) run on the Tk thread."""
        self._active += 1
        self.activity.set(label)
        self.progress.start(14)
        self.root.config(cursor="watch")
        self._jobs.put((work, on_done, on_error))

    def _job_done(self, on_done, result):
        self._job_end()
        if on_done:
            on_done(result)

    def _job_failed(self, on_error, ex):
        self._job_end()
        if on_error:
            on_error(ex)
        else:
            messagebox.showerror("Error", str(ex))

    def _job_end(self):
        self._active = max(0, self._active - 1)
        if self._active == 0:
            self.progress.stop()
            self.activity.set("")
            self.root.config(cursor="")

    def set_status(self, msg):
        self.status.set(msg)

    def ensure_passwords(self, paths, proceed):
        """Ask for passwords of locked inputs on the Tk thread, then call proceed({path: password})."""
        def probe(post):
            return [p for p in paths if file_locked(p)]

        def ask(locked):
            passwords = {}
            for path in locked:
                pw = simpledialog.askstring("Password required",
                                            f"Enter the password for {os.path.basename(path)}:",
                                            show="*", parent=self.root)
                if not pw:
                    self.set_status("Canceled. A password is required for a protected file.")
                    return
                passwords[path] = pw
            proceed(passwords)

        self.run_task("Checking files", probe, ask, fail("Error"))

    @staticmethod
    def output_path(src, suffix, ext=".pdf"):
        folder, name = os.path.split(src)
        return folder, f"{os.path.splitext(name)[0]}_{suffix}{ext}"

    def ask_save(self, src, suffix, ext=".pdf"):
        folder, name = self.output_path(src, suffix, ext)
        types = PDF_TYPES if ext == ".pdf" else [("Text files", "*.txt")]
        return filedialog.asksaveasfilename(defaultextension=ext, filetypes=types,
                                            initialdir=folder, initialfile=name)

    def notice(self, text):
        messagebox.showinfo("Notice", text)

    # ------------------------------------------------------------
    #  Styling and shell
    # ------------------------------------------------------------
    def setup_style(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure(".", font=font(10), background=C["bg"], foreground=C["text"])
        s.configure("TFrame", background=C["bg"])
        s.configure("TButton", padding=(12, 6), background="#FFFFFF", foreground=C["text"],
                    bordercolor=C["border"], lightcolor="#FFFFFF", darkcolor="#FFFFFF", relief="solid", borderwidth=1)
        s.map("TButton", background=[("active", "#F3F4F6"), ("disabled", "#F9FAFB")],
              foreground=[("disabled", "#9CA3AF")])
        s.configure("Accent.TButton", background=C["accent"], foreground="#FFFFFF", bordercolor=C["accent"],
                    lightcolor=C["accent"], darkcolor=C["accent"], font=font(10, True), padding=(14, 7))
        s.map("Accent.TButton", background=[("active", C["accent_h"]), ("disabled", C["disabled"])],
              foreground=[("disabled", "#FFFFFF")])
        s.configure("TEntry", fieldbackground="#FFFFFF", bordercolor=C["border"],
                    lightcolor="#FFFFFF", darkcolor="#FFFFFF", padding=5)
        s.configure("TCombobox", fieldbackground="#FFFFFF", bordercolor=C["border"], padding=4)
        for w in ("TCheckbutton", "TRadiobutton"):
            s.configure(w, background="#FFFFFF")
            s.map(w, background=[("active", "#FFFFFF")])
        s.configure("Treeview", rowheight=26, background="#FFFFFF", fieldbackground="#FFFFFF",
                    bordercolor=C["border"], borderwidth=0)
        s.configure("Treeview.Heading", background="#F8F9FA", foreground=C["text"], relief="flat", padding=5)
        s.map("Treeview", background=[("selected", "#E5E7EB")], foreground=[("selected", C["text"])])
        s.configure("Vertical.TScrollbar", background="#C4CAD4", troughcolor="#FFFFFF",
                    bordercolor="#FFFFFF", arrowsize=12, relief="flat")
        s.configure("Activity.Horizontal.TProgressbar", background=C["accent"], troughcolor="#FFFFFF",
                    bordercolor="#FFFFFF", lightcolor=C["accent"], darkcolor=C["accent"])

    def build_shell(self):
        # Status bar. Right-hand items are packed first so the status text yields space to them.
        bar = tk.Frame(self.root, bg="#FFFFFF", highlightbackground=C["border"], highlightthickness=1)
        bar.pack(side="bottom", fill="x")
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=110,
                                        style="Activity.Horizontal.TProgressbar")
        self.progress.pack(side="right", padx=14, pady=8)
        tk.Label(bar, textvariable=self.activity, bg="#FFFFFF", fg=C["sub"], font=font(9)).pack(
            side="right", padx=10)
        tk.Label(bar, textvariable=self.status, bg="#FFFFFF", fg=C["sub"], font=font(9), anchor="w").pack(
            side="left", fill="x", expand=True, padx=14, pady=5)

        side = tk.Frame(self.root, bg=C["side"], width=200)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Frame(self.root, bg=C["border"], width=1).pack(side="left", fill="y")
        tk.Label(side, text=APP_NAME, bg=C["side"], fg=C["text"], font=font(14, True)).pack(
            anchor="w", padx=18, pady=(22, 2))
        tk.Label(side, text="Offline PDF tools", bg=C["side"], fg=C["sub"], font=font(9)).pack(
            anchor="w", padx=18, pady=(0, 18))
        items = [("merge", "Merge PDFs"), ("split", "Split & extract"), ("pages", "Rotate & delete"),
                 ("compress", "Compress"), ("preview", "Preview & text"), ("security", "Password")]
        for key, label in items:
            lb = tk.Label(side, text=label, bg=C["side"], fg=C["side_text"], anchor="w",
                          font=font(10), padx=16, pady=10, cursor="hand2")
            lb.pack(fill="x", padx=10, pady=2)
            lb.bind("<Button-1>", lambda e, k=key: self.show_page(k))
            lb.bind("<Enter>", lambda e, w=lb, k=key: w.config(bg=C["side_hover"]) if self.cur != k else None)
            lb.bind("<Leave>", lambda e, w=lb, k=key: w.config(bg=C["side"]) if self.cur != k else None)
            self.nav[key] = lb
        tk.Button(side, text="About & licenses", command=self.show_about, bg=C["side"], fg=C["side_text"],
                  activebackground=C["side_hover"], relief="flat", bd=0, font=font(9), cursor="hand2").pack(
            side="bottom", anchor="w", padx=18, pady=18)

        right = tk.Frame(self.root, bg=C["bg"])
        right.pack(side="left", fill="both", expand=True)
        self.header = tk.Label(right, text="", bg=C["bg"], fg=C["text"], font=font(18, True), anchor="w")
        self.header.pack(fill="x", padx=24, pady=(20, 2))
        self.hint = tk.Label(right, text="", bg=C["bg"], fg=C["sub"], font=font(10), anchor="w", justify="left")
        self.hint.pack(fill="x", padx=24, pady=(0, 14))
        self.container = tk.Frame(right, bg=C["bg"])
        self.container.pack(fill="both", expand=True, padx=24, pady=(0, 18))

    def page_frame(self, key):
        frame = tk.Frame(self.container, bg=C["bg"])
        frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.pages[key] = frame
        return frame

    def show_page(self, key):
        self.cur = key
        for k, lb in self.nav.items():
            lb.config(bg=C["side_active"] if k == key else C["side"],
                      fg="#FFFFFF" if k == key else C["side_text"])
        self.pages[key].tkraise()
        self.header.config(text=self.PAGE_TITLES[key])
        hint = self.HINTS[key]
        if HAS_DND:
            hint += " Drop PDF files anywhere in the window to load them."
        self.hint.config(text=hint)

    def file_row(self, parent, var, browse):
        row = tk.Frame(parent, bg="#FFFFFF")
        row.pack(fill="x", padx=16, pady=(4, 12))
        ttk.Entry(row, textvariable=var, state="readonly").pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse...", command=browse).pack(side="left", padx=(8, 0))

    def pick_into(self, key, after=None):
        path = filedialog.askopenfilename(title="Choose PDF", filetypes=PDF_TYPES)
        if path:
            self.file_vars[key].set(path)
            if after:
                after(path)

    def on_drop(self, event):
        paths = [p for p in self.root.tk.splitlist(event.data) if p.lower().endswith(".pdf")]
        if not paths:
            self.set_status("Only PDF files can be loaded. Drop a .pdf file to continue.")
            return event.action
        if self.cur == "merge":
            self.merge_add_paths(paths)
        elif self.cur == "preview":
            self.open_preview(paths[0])
        elif self.cur in self.file_vars:
            self.file_vars[self.cur].set(paths[0])
            if len(paths) > 1:
                self.set_status("Loaded the first PDF. This tool works on one file at a time.")
        return event.action

    def show_about(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("About & Open-Source Licenses")
        dlg.configure(bg="#FFFFFF")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        body = tk.Frame(dlg, bg="#FFFFFF")
        body.pack(padx=24, pady=20)
        tk.Label(body, text=APP_NAME, bg="#FFFFFF", fg=C["text"], font=font(14, True)).pack(anchor="w")
        text = ("HPDFTool is free software licensed under the GNU Affero General Public License v3.0 "
                "or later (AGPL-3.0-or-later). See the LICENSE file for the full terms.\n\n"
                "Built on open-source software:\n"
                "  • PyMuPDF (fitz): GNU AGPL-3.0\n"
                "  • Python and tkinter: Python Software Foundation License\n"
                "  • Pillow: HPND license\n"
                "  • tkinterdnd2 (optional drag-and-drop): MIT license\n\n"
                "All files are processed locally. No network access is used.")
        caption(body, text, font=font(10), wraplength=470).pack(anchor="w", pady=(8, 10))
        link = tk.Label(body, text=REPO_URL, bg="#FFFFFF", fg=C["accent"], font=font(10), cursor="hand2")
        link.pack(anchor="w")
        link.bind("<Button-1>", lambda e: webbrowser.open(REPO_URL))
        ttk.Button(body, text="Close", command=dlg.destroy).pack(anchor="e", pady=(14, 0))

    # ============================================================
    #  1. Merge
    # ============================================================
    def build_merge(self, page):
        card = make_card(page, "Files in merge order")
        card.pack(fill="both", expand=True)
        tb = tk.Frame(card, bg="#FFFFFF")
        tb.pack(fill="x", padx=14, pady=(4, 8))
        ttk.Button(tb, text="Add files", command=self.merge_add).pack(side="left")
        ttk.Button(tb, text="Move up", command=lambda: self.merge_move(-1)).pack(side="left", padx=(12, 4))
        ttk.Button(tb, text="Move down", command=lambda: self.merge_move(1)).pack(side="left", padx=4)
        ttk.Button(tb, text="Remove", command=self.merge_remove).pack(side="left", padx=4)
        ttk.Button(tb, text="Clear", command=lambda: self.merge_tree.delete(*self.merge_tree.get_children())).pack(
            side="left", padx=4)
        ttk.Button(tb, text="Merge PDFs", style="Accent.TButton", command=self.merge_run).pack(side="right")
        table = tk.Frame(card, bg="#FFFFFF")
        table.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self.merge_tree = ttk.Treeview(table, columns=("name", "path"), show="headings", selectmode="extended")
        self.merge_tree.heading("name", text="File name")
        self.merge_tree.heading("path", text="Path")
        self.merge_tree.column("name", width=240, minwidth=120)
        self.merge_tree.column("path", width=560, minwidth=180)
        vbar = ttk.Scrollbar(table, orient="vertical", command=self.merge_tree.yview)
        vbar.pack(side="right", fill="y")
        self.merge_tree.configure(yscrollcommand=vbar.set)
        self.merge_tree.pack(side="left", fill="both", expand=True)
        self.merge_tree.bind("<ButtonPress-1>", self.merge_drag_start)
        self.merge_tree.bind("<B1-Motion>", self.merge_drag_motion)
        self.merge_tree.bind("<ButtonRelease-1>", self.merge_drag_end)

    def merge_files(self):
        return [self.merge_tree.item(i, "values")[1] for i in self.merge_tree.get_children()]

    def merge_add(self):
        self.merge_add_paths(filedialog.askopenfilenames(title="Choose PDF files", filetypes=PDF_TYPES))

    def merge_add_paths(self, paths):
        listed = set(self.merge_files())
        for p in paths:
            if p and p not in listed:
                listed.add(p)
                self.merge_tree.insert("", "end", values=(os.path.basename(p), p))
        self.set_status(f"{len(listed)} file(s) in the merge list.")

    def merge_move(self, step):
        sel = list(self.merge_tree.selection())
        if step > 0:
            sel.reverse()
        for iid in sel:
            self.merge_tree.move(iid, "", self.merge_tree.index(iid) + step)

    def merge_remove(self):
        for iid in self.merge_tree.selection():
            self.merge_tree.delete(iid)

    def merge_drag_start(self, ev):
        self._drag_iid = self.merge_tree.identify_row(ev.y) or None

    def merge_drag_motion(self, ev):
        if not self._drag_iid:
            return
        target = self.merge_tree.identify_row(ev.y)
        if target and target != self._drag_iid:
            self.merge_tree.move(self._drag_iid, "", self.merge_tree.index(target))

    def merge_drag_end(self, ev):
        self._drag_iid = None

    def merge_run(self):
        files = self.merge_files()
        if len(files) < 2:
            self.notice("Add at least two PDF files.")
            return
        out = self.ask_save(files[0], "merged")
        if not out:
            return
        self.ensure_passwords(files, lambda pws: self.run_task(
            "Merging PDFs", lambda post: merge_job(files, pws, out),
            lambda msg: self.set_status(msg), fail("Merge failed")))

    # ============================================================
    #  2. Split & extract
    # ============================================================
    def build_split(self, page):
        card = make_card(page, "PDF file")
        card.pack(fill="x")
        self.file_row(card, self.file_vars["split"], lambda: self.pick_into("split"))
        opts = make_card(page, "Pages")
        opts.pack(fill="x", pady=(12, 0))
        caption(opts, "Page ranges, for example 1-3, 5, 8-. An open end includes the last page.").pack(
            fill="x", padx=16)
        self.split_range = ttk.Entry(opts)
        self.split_range.insert(0, "1-")
        self.split_range.pack(fill="x", padx=16, pady=(6, 10))
        self.split_mode = tk.StringVar(value="one")
        row = tk.Frame(opts, bg="#FFFFFF")
        row.pack(anchor="w", padx=12, pady=(0, 14))
        ttk.Radiobutton(row, text="Extract to one PDF", value="one", variable=self.split_mode).pack(
            side="left", padx=4)
        ttk.Radiobutton(row, text="Save each page separately", value="each", variable=self.split_mode).pack(
            side="left", padx=14)
        ttk.Button(page, text="Split PDF", style="Accent.TButton", command=self.split_run).pack(anchor="e", pady=14)

    def split_run(self):
        src = self.file_vars["split"].get()
        if not src:
            self.notice("Choose a PDF file first.")
            return
        text, mode = self.split_range.get(), self.split_mode.get()
        if mode == "one":
            dest = self.ask_save(src, "split")
        else:
            dest = filedialog.askdirectory(title="Choose output folder", initialdir=os.path.dirname(src))
        if not dest:
            return
        self.ensure_passwords([src], lambda pws: self.run_task(
            "Splitting PDF", lambda post: split_job(src, pws.get(src), text, mode, dest),
            lambda msg: self.set_status(msg), fail("Split failed")))

    # ============================================================
    #  3. Rotate & delete pages
    # ============================================================
    def build_pages(self, page):
        card = make_card(page, "PDF file")
        card.pack(fill="x")
        self.file_row(card, self.file_vars["pages"], lambda: self.pick_into("pages"))
        opts = make_card(page, "Pages")
        opts.pack(fill="x", pady=(12, 0))
        caption(opts, "Pages to change, for example 2, 4-6. Rotation is clockwise.").pack(fill="x", padx=16)
        self.pages_range = ttk.Entry(opts)
        self.pages_range.insert(0, "1-")
        self.pages_range.pack(fill="x", padx=16, pady=(6, 10))
        row = tk.Frame(opts, bg="#FFFFFF")
        row.pack(anchor="w", padx=16, pady=(0, 14))
        tk.Label(row, text="Rotation", bg="#FFFFFF", fg=C["text"]).pack(side="left", padx=(0, 10))
        self.rotation = tk.StringVar(value="90° clockwise")
        ttk.Combobox(row, textvariable=self.rotation, values=list(ROTATIONS), state="readonly", width=16).pack(
            side="left")
        btns = tk.Frame(page, bg=C["bg"])
        btns.pack(anchor="e", pady=14)
        ttk.Button(btns, text="Delete pages", command=lambda: self.pages_run(delete=True)).pack(side="left", padx=8)
        ttk.Button(btns, text="Rotate pages", style="Accent.TButton",
                   command=lambda: self.pages_run(delete=False)).pack(side="left")

    def pages_run(self, delete):
        src = self.file_vars["pages"].get()
        if not src:
            self.notice("Choose a PDF file first.")
            return
        text, degrees = self.pages_range.get(), ROTATIONS[self.rotation.get()]
        out = self.ask_save(src, "deleted" if delete else "rotated")
        if not out:
            return
        self.ensure_passwords([src], lambda pws: self.run_task(
            "Editing pages", lambda post: edit_pages_job(src, pws.get(src), text, degrees, delete, out),
            lambda msg: self.set_status(msg), fail("Page edit failed")))

    # ============================================================
    #  4. Compress
    # ============================================================
    def build_compress(self, page):
        card = make_card(page, "PDF file")
        card.pack(fill="x")
        self.file_row(card, self.file_vars["compress"], lambda: self.pick_into("compress"))
        opts = make_card(page, "Options")
        opts.pack(fill="x", pady=(12, 0))
        self.downsample = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Downsample very large images to 150 DPI (lossy, optional)",
                        variable=self.downsample).pack(anchor="w", padx=16, pady=(4, 6))
        caption(opts, "Text, vector graphics, fonts and page sizes are always kept. "
                      "Without this option only redundant objects are removed, so the result is lossless.").pack(
            fill="x", padx=16, pady=(0, 14))
        ttk.Button(page, text="Compress PDF", style="Accent.TButton", command=self.compress_run).pack(
            anchor="e", pady=14)

    def compress_run(self):
        src = self.file_vars["compress"].get()
        if not src:
            self.notice("Choose a PDF file first.")
            return
        out = self.ask_save(src, "compressed")
        if not out:
            return
        downsample = self.downsample.get()
        self.ensure_passwords([src], lambda pws: self.run_task(
            "Compressing PDF", lambda post: compress_job(src, pws.get(src), out, downsample),
            lambda msg: self.set_status(msg), fail("Compression failed")))

    # ============================================================
    #  5. Preview & text
    # ============================================================
    def build_preview(self, page):
        card = make_card(page, "PDF file")
        card.pack(fill="x")
        self.file_row(card, self.file_vars["preview"], lambda: self.pick_into("preview", self.open_preview))
        body = tk.Frame(page, bg=C["bg"])
        body.pack(fill="both", expand=True, pady=(12, 0))
        body.columnconfigure(0, weight=3, uniform="pv")
        body.columnconfigure(1, weight=2, uniform="pv")
        body.rowconfigure(0, weight=1)

        left = make_card(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        nav = tk.Frame(left, bg="#FFFFFF")
        nav.pack(fill="x", padx=10, pady=8)
        ttk.Button(nav, text="Previous", command=lambda: self.preview_goto(self.preview_page - 1)).pack(side="left")
        self.preview_label = tk.Label(nav, text="No file", bg="#FFFFFF", fg=C["sub"], font=font(10))
        self.preview_label.pack(side="left", padx=12)
        ttk.Button(nav, text="Next", command=lambda: self.preview_goto(self.preview_page + 1)).pack(side="left")
        self.preview_canvas = tk.Canvas(left, bg=C["canvas"], highlightthickness=0)
        self.preview_canvas.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.preview_canvas.bind("<Configure>", lambda e: self.schedule_preview())

        right = make_card(body)
        right.grid(row=0, column=1, sticky="nsew")
        caption(right, "Plain text of the current page").pack(fill="x", padx=14, pady=(10, 4))
        self.preview_text = tk.Text(right, wrap="word", relief="flat", bg="#F8F9FA", fg=C["text"],
                                    font=font(10), highlightthickness=1, highlightbackground=C["border"],
                                    padx=8, pady=6, height=12)
        self.preview_text.pack(fill="both", expand=True, padx=12)
        row = tk.Frame(right, bg="#FFFFFF")
        row.pack(fill="x", padx=12, pady=12)
        ttk.Button(row, text="Copy page text", style="Accent.TButton", command=self.copy_page_text).pack(
            side="left")
        ttk.Button(row, text="Export all text (.txt)", command=self.export_text).pack(side="left", padx=8)

    def open_preview(self, path):
        self.file_vars["preview"].set(path)

        def opened(doc):
            self.preview_doc = doc
            self.preview_page = 0
            self.preview_count = doc.page_count
            self.show_preview()
            self.set_status(f"Opened {os.path.basename(path)} ({doc.page_count} pages)")

        self.ensure_passwords([path], lambda pws: self.run_task(
            "Opening PDF", lambda post: open_document(path, pws.get(path)), opened, fail("Cannot open PDF")))

    def preview_goto(self, index):
        if self.preview_doc is None:
            return
        self.preview_page = max(0, min(index, self.preview_count - 1))
        self.show_preview()

    def schedule_preview(self):
        if self._preview_after is not None:
            self.root.after_cancel(self._preview_after)
        self._preview_after = self.root.after(150, self.show_preview)

    def show_preview(self):
        self._preview_after = None
        doc = self.preview_doc
        if doc is None:
            return
        self._preview_gen += 1
        gen = self._preview_gen
        index = self.preview_page
        max_w = max(self.preview_canvas.winfo_width() - 24, 100)
        max_h = max(self.preview_canvas.winfo_height() - 24, 100)

        def done(result):
            if gen != self._preview_gen:  # A newer render superseded this one.
                return
            image, text = result
            self.preview_image = ImageTk.PhotoImage(image, master=self.root)
            canvas = self.preview_canvas
            canvas.delete("all")
            canvas.create_image(canvas.winfo_width() / 2, canvas.winfo_height() / 2,
                                image=self.preview_image, anchor="center")
            self.preview_text.delete("1.0", tk.END)
            self.preview_text.insert("1.0", text)
            self.preview_label.config(text=f"Page {index + 1} / {self.preview_count}")

        self.run_task("Rendering page", lambda post: preview_page_job(doc, index, max_w, max_h), done,
                      fail("Preview failed"))

    def copy_page_text(self):
        text = self.preview_text.get("1.0", "end-1c")
        if not text.strip():
            self.set_status("This page has no text to copy.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.set_status(f"Copied {len(text)} characters from page {self.preview_page + 1}.")

    def export_text(self):
        doc = self.preview_doc
        if doc is None:
            self.notice("Open a PDF first.")
            return
        src = self.file_vars["preview"].get()
        out = self.ask_save(src, "text", ".txt")
        if not out:
            return
        self.run_task("Exporting text", lambda post: export_text_job(doc, out),
                      lambda msg: self.set_status(msg), fail("Export failed"))

    # ============================================================
    #  6. Password protection
    # ============================================================
    def build_security(self, page):
        card = make_card(page, "PDF file")
        card.pack(fill="x")
        self.file_row(card, self.file_vars["security"], lambda: self.pick_into("security"))
        opts = make_card(page, "Open password")
        opts.pack(fill="x", pady=(12, 0))
        self.pwd = ttk.Entry(opts, show="●")
        self.pwd.pack(fill="x", padx=16, pady=(4, 6))
        caption(opts, "Set password: encrypts the file with AES-256; the entry becomes the open password. "
                      "Remove password: saves an unlocked copy. Enter the current password if the file is locked."
                ).pack(fill="x", padx=16, pady=(0, 14))
        btns = tk.Frame(page, bg=C["bg"])
        btns.pack(anchor="e", pady=14)
        ttk.Button(btns, text="Remove password", command=self.unlock_run).pack(side="left", padx=8)
        ttk.Button(btns, text="Set password", style="Accent.TButton", command=self.protect_run).pack(side="left")

    def protect_run(self):
        src, new_pw = self.file_vars["security"].get(), self.pwd.get()
        if not src or not new_pw:
            self.notice("Choose a PDF file and enter a password.")
            return
        out = self.ask_save(src, "protected")
        if not out:
            return
        self.ensure_passwords([src], lambda pws: self.run_task(
            "Setting password", lambda post: protect_job(src, pws.get(src), out, new_pw),
            lambda msg: self.set_status(msg), fail("Password failed")))

    def unlock_run(self):
        src, entered = self.file_vars["security"].get(), self.pwd.get()
        if not src:
            self.notice("Choose a PDF file first.")
            return
        out = self.ask_save(src, "unlocked")
        if not out:
            return
        self.ensure_passwords([src], lambda pws: self.run_task(
            "Removing password", lambda post: unlock_job(src, entered or pws.get(src), out),
            lambda msg: self.set_status(msg), fail("Password removal failed")))


def main():
    if platform.system() == "Windows":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # Crisp rendering on high-DPI displays.
        except Exception:
            pass
    root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
