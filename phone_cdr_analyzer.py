"""
╔══════════════════════════════════════════════════════════╗
║          📱 Phone CDR Analyzer  –  GUI Application       ║
║   Reads CSV | Shows table | Generates 5 charts           ║
╚══════════════════════════════════════════════════════════╝

HOW TO RUN:
    python phone_cdr_analyzer.py

CSV FORMAT EXPECTED (column names are flexible):
    Date, Time, Contact/Name, Number/Phone, Type/CallType, Duration
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import csv
import random
from datetime import datetime, timedelta
from collections import defaultdict
import os

import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches


# ══════════════════════  THEME  ═══════════════════════════
BG         = "#0F1923"
BG_CARD    = "#162032"
BG_CARD2   = "#1C2A40"
BG_ROW_ALT = "#192438"
TEAL       = "#00E5C3"
BLUE       = "#4DA8FF"
PINK       = "#FF5FA0"
GOLD       = "#FFB800"
PURPLE     = "#9B8AFF"
RED        = "#FF5252"
GREEN      = "#4DDB87"
FG         = "#DCE6F0"
FG_MUTED   = "#6E8099"
BORDER     = "#1E3050"

TYPE_COLORS = {
    "Incoming":  GREEN,
    "Outgoing":  BLUE,
    "Missed":    PINK,
    "Rejected":  RED,
}

MPL_BG   = "#0F1923"
MPL_CARD = "#162032"


# ══════════════════════  SAMPLE DATA  ═════════════════════
def make_sample_data(n=150):
    names = ["Mom","Dad","Rahul","Priya","Ankit","Sneha","Office",
             "Rohan","Bank HDFC","Zomato","Kiran","Meera","Vijay",
             "Pizza Place","Deepak","Neha"]
    phones = [f"+91-{random.randint(70000,99999)}-{random.randint(10000,99999)}"
              for _ in names]
    contact_book = list(zip(names, phones))
    types   = ["Incoming","Outgoing","Missed","Rejected"]
    weights = [0.35, 0.40, 0.15, 0.10]
    base    = datetime.now() - timedelta(days=45)
    rows = []
    for _ in range(n):
        name, num = random.choice(contact_book)
        ctype = random.choices(types, weights)[0]
        dur   = 0 if ctype in ("Missed","Rejected") else random.randint(5, 2400)
        dt    = base + timedelta(days=random.randint(0,44),
                                 hours=random.randint(6,23),
                                 minutes=random.randint(0,59),
                                 seconds=random.randint(0,59))
        rows.append({"Date": dt.strftime("%Y-%m-%d"),
                     "Time": dt.strftime("%H:%M:%S"),
                     "Contact": name, "Number": num,
                     "Type": ctype, "Duration": dur,
                     "_dt": dt})
    rows.sort(key=lambda r: r["_dt"], reverse=True)
    return rows


# ══════════════════════  HELPERS  ═════════════════════════
def fmt_dur(s):
    if s == 0: return "—"
    m, s = divmod(int(s), 60)
    h, m = divmod(m, 60)
    if h:   return f"{h}h {m}m {s}s"
    if m:   return f"{m}m {s}s"
    return f"{s}s"

def resolve_col(row, *candidates):
    for c in candidates:
        if c in row and row[c].strip(): return row[c].strip()
    return ""


# ══════════════════════  MAIN APP  ════════════════════════
class CDRApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("📱 Phone CDR Analyzer")
        self.geometry("1350x820")
        self.minsize(1100, 700)
        self.configure(bg=BG)
        self.option_add("*Font", "Consolas 9")

        self.all_records = []
        self.filtered    = []
        self.sort_col    = None
        self.sort_rev    = False
        self.filter_type = tk.StringVar(value="All")
        self.search_var  = tk.StringVar()
        self.search_var.trace("w", lambda *_: self._apply_filter())

        self._build_header()
        self._build_stats()
        self._build_body()
        self._build_statusbar()

        # Load sample on start
        self._load_sample_silent()

    # ── Header ────────────────────────────────────────────
    def _build_header(self):
        hdr = tk.Frame(self, bg=BG_CARD, height=58)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        tk.Label(hdr, text="📱  Phone CDR Analyzer",
                 bg=BG_CARD, fg=TEAL,
                 font=("Consolas", 17, "bold")).pack(side="left", padx=18, pady=10)

        tk.Label(hdr, text="Call Detail Records Dashboard",
                 bg=BG_CARD, fg=FG_MUTED,
                 font=("Consolas", 9)).pack(side="left", pady=10)

        # Buttons
        btn_cfg = [
            ("📂  Load CSV",     self._load_csv,     BLUE),
            ("📊  Sample Data",  self._load_sample,  GOLD),
            ("💾  Export CSV",   self._export_csv,   TEAL),
        ]
        for txt, cmd, col in reversed(btn_cfg):
            tk.Button(hdr, text=txt, command=cmd,
                      bg=col, fg=BG, font=("Consolas", 9, "bold"),
                      relief="flat", padx=14, pady=7,
                      activebackground=FG, cursor="hand2"
                      ).pack(side="right", padx=6, pady=10)

    # ── Stats Row ─────────────────────────────────────────
    def _build_stats(self):
        bar = tk.Frame(self, bg=BG, pady=6)
        bar.pack(fill="x", padx=14)

        self._stat_vals = {}
        specs = [
            ("total",    "📋 Total Calls",   TEAL),
            ("incoming", "📥 Incoming",       GREEN),
            ("outgoing", "📤 Outgoing",       BLUE),
            ("missed",   "📵 Missed",         PINK),
            ("rejected", "🚫 Rejected",       RED),
            ("duration", "⏱ Total Talk",     GOLD),
            ("contacts", "👤 Contacts",       PURPLE),
        ]
        for key, label, color in specs:
            card = tk.Frame(bar, bg=BG_CARD, padx=14, pady=8,
                            highlightthickness=1,
                            highlightbackground=BORDER)
            card.pack(side="left", fill="x", expand=True, padx=3)
            tk.Label(card, text=label, bg=BG_CARD, fg=FG_MUTED,
                     font=("Consolas", 8)).pack(anchor="w")
            v = tk.Label(card, text="—", bg=BG_CARD, fg=color,
                         font=("Consolas", 16, "bold"))
            v.pack(anchor="w")
            self._stat_vals[key] = v

    # ── Body: Filter + Table + Graphs ─────────────────────
    def _build_body(self):
        # Filter row
        fbar = tk.Frame(self, bg=BG, pady=5)
        fbar.pack(fill="x", padx=14)

        tk.Label(fbar, text="Filter:", bg=BG, fg=FG_MUTED,
                 font=("Consolas", 9)).pack(side="left", padx=(0,6))

        for label in ["All","Incoming","Outgoing","Missed","Rejected"]:
            col = TYPE_COLORS.get(label, TEAL)
            rb = tk.Radiobutton(fbar, text=f" {label} ",
                                variable=self.filter_type, value=label,
                                command=self._apply_filter,
                                bg=BG, fg=FG, selectcolor=BG_CARD2,
                                activebackground=BG, activeforeground=col,
                                font=("Consolas", 9, "bold"),
                                indicatoron=False, relief="flat",
                                padx=10, pady=4, cursor="hand2")
            rb.pack(side="left", padx=2)

        tk.Label(fbar, text="🔍", bg=BG, fg=FG_MUTED).pack(side="left", padx=(20,3))
        tk.Entry(fbar, textvariable=self.search_var,
                 bg=BG_CARD2, fg=FG, insertbackground=TEAL,
                 font=("Consolas", 9), relief="flat", width=24,
                 ).pack(side="left")

        self.count_lbl = tk.Label(fbar, text="", bg=BG, fg=FG_MUTED,
                                  font=("Consolas", 8))
        self.count_lbl.pack(side="right", padx=8)

        # Main paned
        paned = tk.PanedWindow(self, orient="horizontal", bg=BG,
                               sashwidth=5, sashrelief="flat")
        paned.pack(fill="both", expand=True, padx=14, pady=(0,6))

        # Left: Table
        left = tk.Frame(paned, bg=BG_CARD,
                        highlightthickness=1, highlightbackground=BORDER)
        paned.add(left, minsize=380)

        tk.Label(left, text="  📋  Call Log",
                 bg=BG_CARD, fg=TEAL,
                 font=("Consolas", 10, "bold")).pack(anchor="w", pady=(8,2))

        self._build_table(left)

        # Right: Notebooks with graphs
        right = tk.Frame(paned, bg=BG)
        paned.add(right, minsize=440)

        self._build_graphs(right)

        # give a nice starting split
        self.after(100, lambda: paned.sash_place(0, 520, 0))

    def _build_table(self, parent):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("CDR.Treeview",
                        background=BG_CARD2, foreground=FG,
                        rowheight=28, fieldbackground=BG_CARD2,
                        borderwidth=0, font=("Consolas", 9))
        style.configure("CDR.Treeview.Heading",
                        background=BG, foreground=TEAL,
                        font=("Consolas", 9, "bold"), relief="flat",
                        borderwidth=0)
        style.map("CDR.Treeview",
                  background=[("selected", TEAL)],
                  foreground=[("selected", BG)])
        style.configure("Vertical.TScrollbar",
                        background=BG_CARD, troughcolor=BG,
                        borderwidth=0, relief="flat", arrowcolor=FG_MUTED)

        cols = ("Date","Time","Contact","Number","Type","Duration")
        self.tree = ttk.Treeview(parent, columns=cols, show="headings",
                                 style="CDR.Treeview", selectmode="browse")

        widths = [90, 70, 115, 140, 82, 88]
        for col, w in zip(cols, widths):
            self.tree.heading(col, text=col,
                              command=lambda c=col: self._sort(c))
            self.tree.column(col, width=w, anchor="center", minwidth=50)

        vsb = ttk.Scrollbar(parent, orient="vertical",
                            command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y", padx=(0,4), pady=(0,6))
        self.tree.pack(fill="both", expand=True, padx=(6,0), pady=(0,6))

        for t, c in TYPE_COLORS.items():
            self.tree.tag_configure(t, foreground=c)
        self.tree.tag_configure("alt", background=BG_ROW_ALT)

    # ── Graphs Panel ──────────────────────────────────────
    def _build_graphs(self, parent):
        nb = ttk.Notebook(parent)
        nb.pack(fill="both", expand=True)

        style = ttk.Style()
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab",
                        background=BG_CARD, foreground=FG_MUTED,
                        padding=[14,6], font=("Consolas", 9, "bold"))
        style.map("TNotebook.Tab",
                  background=[("selected", BG_CARD2)],
                  foreground=[("selected", TEAL)])

        tabs = [
            "📊 Call Types",
            "🕐 Hourly",
            "👥 Top Contacts",
            "📅 Daily Trend",
            "⏱ Duration",
        ]
        self._tab_frames = {}
        for name in tabs:
            f = tk.Frame(nb, bg=BG)
            nb.add(f, text=f"  {name}  ")
            self._tab_frames[name] = f

        self._canvases = {}
        self._figures  = {}

    def _make_fig(self, tab_key, nrows=1, ncols=1):
        """Create or replace a matplotlib figure inside a tab frame."""
        frame = self._tab_frames[tab_key]
        # destroy old canvas
        for w in frame.winfo_children():
            w.destroy()

        fig = Figure(figsize=(5, 4), dpi=96,
                     facecolor=MPL_BG, edgecolor=MPL_BG)
        canvas = FigureCanvasTkAgg(fig, master=frame)
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=4, pady=4)
        self._figures[tab_key]  = fig
        self._canvases[tab_key] = canvas
        return fig

    # ── Data Loading ──────────────────────────────────────
    def _load_sample_silent(self):
        self.all_records = make_sample_data(150)
        self._apply_filter()

    def _load_sample(self):
        self._load_sample_silent()
        messagebox.showinfo("Sample Data",
                            "✅  150 sample phone CDR records loaded!\n\n"
                            "Load your own CSV via  📂 Load CSV.")

    def _load_csv(self):
        path = filedialog.askopenfilename(
            title="Open Phone CDR CSV",
            filetypes=[("CSV files","*.csv"),("All files","*.*")])
        if not path:
            return
        try:
            records = []
            with open(path, newline="", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    date  = resolve_col(row,"Date","date","DATE")
                    time_ = resolve_col(row,"Time","time","TIME")
                    name  = resolve_col(row,"Contact","contact","Name",
                                        "name","Caller","caller")
                    num   = resolve_col(row,"Number","number","Phone",
                                        "phone","PhoneNumber")
                    ctype = resolve_col(row,"Type","type","CallType",
                                        "calltype","Call Type")
                    dur   = resolve_col(row,"Duration","duration","Seconds")

                    try:
                        dt = datetime.strptime(f"{date} {time_}",
                                               "%Y-%m-%d %H:%M:%S")
                    except:
                        try:
                            dt = datetime.strptime(date, "%Y-%m-%d")
                        except:
                            dt = datetime.now()

                    records.append({
                        "Date": date, "Time": time_,
                        "Contact": name or "Unknown",
                        "Number":  num  or "—",
                        "Type":    ctype or "Unknown",
                        "Duration": int(dur) if dur.isdigit() else 0,
                        "_dt": dt,
                    })

            self.all_records = records
            self._apply_filter()
            messagebox.showinfo("Loaded ✅",
                f"{len(records)} records loaded from:\n{os.path.basename(path)}")
        except Exception as e:
            messagebox.showerror("Error", f"Could not read CSV:\n{e}")

    def _export_csv(self):
        if not self.filtered:
            messagebox.showwarning("No Data","Nothing to export.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV","*.csv")],
            title="Save filtered CDR")
        if not path:
            return
        try:
            with open(path,"w",newline="",encoding="utf-8") as f:
                w = csv.DictWriter(f,
                    fieldnames=["Date","Time","Contact","Number","Type","Duration"])
                w.writeheader()
                for r in self.filtered:
                    w.writerow({k:r[k] for k in
                                ["Date","Time","Contact","Number","Type","Duration"]})
            messagebox.showinfo("Exported ✅",
                f"{len(self.filtered)} records saved to:\n{os.path.basename(path)}")
        except Exception as e:
            messagebox.showerror("Error",str(e))

    # ── Filter & Display ──────────────────────────────────
    def _apply_filter(self):
        ftype = self.filter_type.get()
        query = self.search_var.get().strip().lower()

        self.filtered = [
            r for r in self.all_records
            if (ftype == "All" or r["Type"] == ftype)
            and (not query or query in r["Contact"].lower()
                 or query in r["Number"].lower()
                 or query in r["Date"].lower())
        ]
        self._refresh_table()
        self._refresh_stats()
        self._refresh_graphs()

    def _refresh_table(self):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.filtered):
            tags = (r["Type"],)
            if i % 2 == 1:
                tags = tags + ("alt",)
            self.tree.insert("", "end", values=(
                r["Date"], r["Time"], r["Contact"],
                r["Number"], r["Type"], fmt_dur(r["Duration"])
            ), tags=tags)
        self.count_lbl.config(
            text=f"Showing {len(self.filtered)} of {len(self.all_records)} records")

    def _refresh_stats(self):
        data = self.filtered
        total    = len(data)
        incoming = sum(1 for r in data if r["Type"]=="Incoming")
        outgoing = sum(1 for r in data if r["Type"]=="Outgoing")
        missed   = sum(1 for r in data if r["Type"]=="Missed")
        rejected = sum(1 for r in data if r["Type"]=="Rejected")
        talk_sec = sum(r["Duration"] for r in data)
        contacts = len({r["Contact"] for r in data})

        self._stat_vals["total"   ].config(text=str(total))
        self._stat_vals["incoming"].config(text=str(incoming))
        self._stat_vals["outgoing"].config(text=str(outgoing))
        self._stat_vals["missed"  ].config(text=str(missed))
        self._stat_vals["rejected"].config(text=str(rejected))
        self._stat_vals["duration"].config(text=fmt_dur(talk_sec))
        self._stat_vals["contacts"].config(text=str(contacts))

    # ── Sort ──────────────────────────────────────────────
    def _sort(self, col):
        if self.sort_col == col:
            self.sort_rev = not self.sort_rev
        else:
            self.sort_col = col
            self.sort_rev = False
        key = (lambda r: r["Duration"]) if col=="Duration" \
              else (lambda r: r["_dt"]) if col in ("Date","Time") \
              else (lambda r: r[col].lower())
        self.filtered.sort(key=key, reverse=self.sort_rev)
        self._refresh_table()

    # ── Status bar ────────────────────────────────────────
    def _build_statusbar(self):
        bar = tk.Frame(self, bg=BG_CARD, height=22)
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)
        tk.Label(bar,
                 text="  📱 Phone CDR Analyzer  •  Load your CSV or use Sample Data  •  Click column headers to sort",
                 bg=BG_CARD, fg=FG_MUTED,
                 font=("Consolas", 8)).pack(side="left", padx=8)

    # ══════════════════  GRAPHS  ══════════════════════════
    def _refresh_graphs(self):
        if not self.filtered:
            return
        self._graph_call_types()
        self._graph_hourly()
        self._graph_top_contacts()
        self._graph_daily_trend()
        self._graph_duration()

    # ── 1. Call Type Pie ──────────────────────────────────
    def _graph_call_types(self):
        key = "📊 Call Types"
        fig = self._make_fig(key)
        ax  = fig.add_subplot(111)
        ax.set_facecolor(MPL_CARD)
        fig.patch.set_facecolor(MPL_BG)

        counts = defaultdict(int)
        for r in self.filtered:
            counts[r["Type"]] += 1

        labels = [k for k in ["Incoming","Outgoing","Missed","Rejected"] if k in counts]
        sizes  = [counts[k] for k in labels]
        colors = [TYPE_COLORS[k] for k in labels]

        wedges, texts, autotexts = ax.pie(
            sizes, labels=labels, colors=colors,
            autopct="%1.1f%%", startangle=140,
            pctdistance=0.75,
            wedgeprops=dict(width=0.55, edgecolor=MPL_BG, linewidth=2),
            textprops=dict(color=FG, fontsize=9, fontfamily="monospace"),
        )
        for at in autotexts:
            at.set_color(BG)
            at.set_fontweight("bold")
            at.set_fontsize(9)

        ax.set_title("Call Type Distribution", color=TEAL,
                     fontsize=11, fontfamily="monospace", pad=12)

        # Centre total
        total = sum(sizes)
        ax.text(0, 0, f"{total}\ncalls", ha="center", va="center",
                color=FG, fontsize=11, fontfamily="monospace",
                fontweight="bold")

        self._canvases[key].draw()

    # ── 2. Hourly Bar ─────────────────────────────────────
    def _graph_hourly(self):
        key = "🕐 Hourly"
        fig = self._make_fig(key)
        ax  = fig.add_subplot(111)
        ax.set_facecolor(MPL_CARD)
        fig.patch.set_facecolor(MPL_BG)
        fig.subplots_adjust(bottom=0.15, top=0.88)

        hour_counts = defaultdict(int)
        for r in self.filtered:
            try:
                h = int(r["Time"].split(":")[0])
                hour_counts[h] += 1
            except:
                pass

        hours  = list(range(24))
        counts = [hour_counts[h] for h in hours]
        colors_bar = [TEAL if c == max(counts) else BLUE for c in counts]

        bars = ax.bar(hours, counts, color=colors_bar, width=0.7,
                      edgecolor=MPL_BG, linewidth=0.5)
        ax.set_xlabel("Hour of Day (24h)", color=FG_MUTED,
                      fontsize=8, fontfamily="monospace")
        ax.set_ylabel("Number of Calls", color=FG_MUTED,
                      fontsize=8, fontfamily="monospace")
        ax.set_title("Calls by Hour of Day", color=TEAL,
                     fontsize=11, fontfamily="monospace", pad=10)
        ax.set_xticks(hours)
        ax.set_xticklabels([f"{h}" for h in hours],
                           color=FG_MUTED, fontsize=7, fontfamily="monospace")
        ax.tick_params(axis="y", colors=FG_MUTED, labelsize=8)
        ax.spines[:].set_color(BORDER)
        ax.set_facecolor(MPL_CARD)
        ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))

        # Peak label
        if counts:
            peak_h = hours[counts.index(max(counts))]
            ax.annotate(f"Peak: {peak_h:02d}:00",
                        xy=(peak_h, max(counts)),
                        xytext=(peak_h, max(counts)+0.6),
                        color=GOLD, fontsize=8, ha="center",
                        fontfamily="monospace")

        self._canvases[key].draw()

    # ── 3. Top Contacts Bar ───────────────────────────────
    def _graph_top_contacts(self):
        key = "👥 Top Contacts"
        fig = self._make_fig(key)
        ax  = fig.add_subplot(111)
        ax.set_facecolor(MPL_CARD)
        fig.patch.set_facecolor(MPL_BG)
        fig.subplots_adjust(left=0.22, right=0.95, top=0.88, bottom=0.12)

        cnt = defaultdict(int)
        for r in self.filtered:
            cnt[r["Contact"]] += 1

        top10  = sorted(cnt.items(), key=lambda x: x[1], reverse=True)[:10]
        if not top10:
            return
        names  = [t[0] for t in reversed(top10)]
        values = [t[1] for t in reversed(top10)]

        cmap   = [TEAL, BLUE, GREEN, PURPLE, GOLD,
                  PINK, RED, "#FF9800","#00BCD4","#8BC34A"]
        colors_bar = [cmap[i % len(cmap)] for i in range(len(names))]

        ax.barh(names, values, color=colors_bar,
                edgecolor=MPL_BG, linewidth=0.5, height=0.65)

        for i, v in enumerate(values):
            ax.text(v + 0.2, i, str(v), va="center",
                    color=FG, fontsize=8, fontfamily="monospace")

        ax.set_xlabel("Number of Calls", color=FG_MUTED,
                      fontsize=8, fontfamily="monospace")
        ax.set_title("Top 10 Contacts", color=TEAL,
                     fontsize=11, fontfamily="monospace", pad=10)
        ax.tick_params(axis="both", colors=FG_MUTED, labelsize=8)
        ax.spines[:].set_color(BORDER)
        ax.set_facecolor(MPL_CARD)

        self._canvases[key].draw()

    # ── 4. Daily Trend Line ───────────────────────────────
    def _graph_daily_trend(self):
        key = "📅 Daily Trend"
        fig = self._make_fig(key)
        ax  = fig.add_subplot(111)
        ax.set_facecolor(MPL_CARD)
        fig.patch.set_facecolor(MPL_BG)
        fig.subplots_adjust(bottom=0.22, top=0.88)

        daily = defaultdict(lambda: defaultdict(int))
        for r in self.filtered:
            daily[r["Date"]][r["Type"]] += 1

        dates = sorted(daily.keys())
        if not dates:
            return

        def day_vals(t):
            return [daily[d][t] for d in dates]

        x = range(len(dates))
        ax.plot(x, day_vals("Incoming"), color=GREEN,  lw=2,
                label="Incoming", marker="o", markersize=3)
        ax.plot(x, day_vals("Outgoing"), color=BLUE,   lw=2,
                label="Outgoing", marker="s", markersize=3)
        ax.plot(x, day_vals("Missed"),   color=PINK,   lw=2,
                label="Missed",   marker="^", markersize=3)

        ax.fill_between(x, day_vals("Incoming"), alpha=0.08, color=GREEN)
        ax.fill_between(x, day_vals("Outgoing"), alpha=0.08, color=BLUE)

        # X-axis: show every Nth label
        step = max(1, len(dates)//10)
        ax.set_xticks(range(0, len(dates), step))
        ax.set_xticklabels(
            [dates[i][5:] for i in range(0, len(dates), step)],
            rotation=45, ha="right",
            color=FG_MUTED, fontsize=7, fontfamily="monospace")

        ax.set_title("Daily Call Trend", color=TEAL,
                     fontsize=11, fontfamily="monospace", pad=10)
        ax.set_ylabel("Calls per Day", color=FG_MUTED,
                      fontsize=8, fontfamily="monospace")
        ax.tick_params(axis="y", colors=FG_MUTED, labelsize=8)
        ax.spines[:].set_color(BORDER)
        ax.legend(facecolor=MPL_BG, edgecolor=BORDER,
                  labelcolor=FG, fontsize=8)
        ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))

        self._canvases[key].draw()

    # ── 5. Duration Distribution ──────────────────────────
    def _graph_duration(self):
        key = "⏱ Duration"
        fig = self._make_fig(key)
        ax  = fig.add_subplot(111)
        ax.set_facecolor(MPL_CARD)
        fig.patch.set_facecolor(MPL_BG)
        fig.subplots_adjust(bottom=0.15, top=0.88)

        # Bucket durations
        buckets = {"0s\n(No Answer)":0, "< 1 min":0, "1–5 min":0,
                   "5–15 min":0, "15–30 min":0, "> 30 min":0}
        for r in self.filtered:
            d = r["Duration"]
            if d == 0:              buckets["0s\n(No Answer)"] += 1
            elif d < 60:            buckets["< 1 min"]         += 1
            elif d < 300:           buckets["1–5 min"]         += 1
            elif d < 900:           buckets["5–15 min"]        += 1
            elif d < 1800:          buckets["15–30 min"]       += 1
            else:                   buckets["> 30 min"]        += 1

        labels = list(buckets.keys())
        values = list(buckets.values())
        colors_b = [PINK, BLUE, TEAL, GREEN, GOLD, PURPLE]

        bars = ax.bar(labels, values, color=colors_b,
                      edgecolor=MPL_BG, linewidth=0.5, width=0.6)

        for bar, v in zip(bars, values):
            if v:
                ax.text(bar.get_x() + bar.get_width()/2, v + 0.3,
                        str(v), ha="center", va="bottom",
                        color=FG, fontsize=9, fontfamily="monospace",
                        fontweight="bold")

        ax.set_title("Call Duration Distribution", color=TEAL,
                     fontsize=11, fontfamily="monospace", pad=10)
        ax.set_ylabel("Number of Calls", color=FG_MUTED,
                      fontsize=8, fontfamily="monospace")
        ax.tick_params(axis="x", colors=FG_MUTED, labelsize=8)
        ax.tick_params(axis="y", colors=FG_MUTED, labelsize=8)
        ax.spines[:].set_color(BORDER)
        ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))

        self._canvases[key].draw()


# ══════════════════════  ENTRY POINT  ═════════════════════
if __name__ == "__main__":
    app = CDRApp()
    app.mainloop()
