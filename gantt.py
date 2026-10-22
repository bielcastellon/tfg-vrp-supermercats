"""
Calendari d'execucio del TFG, en format Gantt (elaboracio propia, matplotlib).
Genera gantt_tfg.png a partir de les 5 fases i la data de lliurament del
Project Charter. Sense marques d'aigua ni eines comercials (Instagantt,
GanttPro, etc.), tal com demana la normativa.
"""
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import FancyBboxPatch
from matplotlib.lines import Line2D
from datetime import date, timedelta

# --- Dades ---------------------------------------------------------------

fases = [
    ("Fase 1 + Project Charter",          date(2026, 9, 22), date(2026, 10, 19)),
    ("Fase 2 - Extraccio de dades",        date(2026, 10, 20), date(2026, 11, 9)),
    ("Fase 3 - Formulacio i programacio",  date(2026, 11, 10), date(2026, 11, 30)),
    ("Fase 4 - Resolucio i analisi",       date(2026, 12, 1), date(2026, 12, 14)),
    ("Fase 5 - Memoria i lliurament",      date(2026, 12, 15), date(2027, 1, 11)),
]
fita_charter = date(2026, 10, 17)
inici_proj, final_proj = fases[0][1], fases[-1][2]

# --- Paleta (anthropic-skills:dataviz, ordre categoric fix, validada) ----

COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
INK_PRIMARY = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRIDLINE = "#e1e0d9"
BASELINE = "#c3c2b7"
SURFACE = "#fcfcfb"
MILESTONE = "#d03b3b"

plt.rcParams["font.family"] = "DejaVu Sans"

fig, ax = plt.subplots(figsize=(11, 4.6), facecolor=SURFACE)
ax.set_facecolor(SURFACE)

# --- Gridlines setmanals, darrere de tot ---------------------------------

cursor = inici_proj - timedelta(days=inici_proj.weekday())  # dilluns anterior o igual
while cursor <= final_proj:
    ax.axvline(cursor, color=GRIDLINE, linewidth=0.8, zorder=0)
    cursor += timedelta(weeks=1)

# --- Barres amb extrems arrodonits ---------------------------------------

bar_height = 0.6
for i, (nom, inici, final) in enumerate(fases):
    y = len(fases) - 1 - i
    dur = (final - inici).days + 1
    x0 = mdates.date2num(inici)
    width = dur
    color = COLORS[i % len(COLORS)]
    box = FancyBboxPatch(
        (x0, y - bar_height / 2), width, bar_height,
        boxstyle=f"round,pad=0,rounding_size={bar_height / 2}",
        linewidth=0, facecolor=color, zorder=3,
    )
    ax.add_patch(box)
    # etiqueta directa amb les dates, a la dreta de la barra
    label = f"{inici.strftime('%d %b')} - {final.strftime('%d %b')}  ({dur} dies)"
    ax.text(x0 + width + 1.5, y, label, va="center", ha="left",
             fontsize=8.5, color=INK_SECONDARY, zorder=4)

ax.set_ylim(-0.8, len(fases) - 0.2)
ax.set_yticks(range(len(fases)))
ax.set_yticklabels([nom for nom, *_ in reversed(fases)], fontsize=9.5, color=INK_PRIMARY)

# --- Fita: lliurament del Project Charter --------------------------------

ax.axvline(fita_charter, color=MILESTONE, linestyle="--", linewidth=1.2, zorder=5)
ax.plot(fita_charter, len(fases) - 0.55, marker="D", markersize=6, color=MILESTONE, zorder=6, clip_on=False)
ax.text(fita_charter, len(fases) - 0.3, "Project Charter\n17 oct",
         ha="center", va="bottom", fontsize=8, color=MILESTONE, fontweight="bold")

# --- Eixos i marc ----------------------------------------------------------

ax.xaxis_date()
ax.xaxis.set_major_locator(mdates.MonthLocator())
ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
ax.tick_params(axis="x", colors=INK_MUTED, labelsize=9)
ax.set_xlim(inici_proj - timedelta(days=4), final_proj + timedelta(days=4))

for spine in ("top", "right", "left"):
    ax.spines[spine].set_visible(False)
ax.spines["bottom"].set_color(BASELINE)
ax.spines["bottom"].set_linewidth(1)
ax.tick_params(axis="y", length=0)

ax.set_title("Calendari d'execucio del TFG", fontsize=13, color=INK_PRIMARY,
              fontweight="bold", loc="left", pad=14)
ax.text(0, 1.11, "16 setmanes - 22 de setembre de 2026 a 11 de gener de 2027 (elaboracio propia)",
         transform=ax.transAxes, fontsize=9, color=INK_MUTED, ha="left")

plt.tight_layout()
plt.savefig("gantt_tfg.png", dpi=220, facecolor=SURFACE)
print("Fet: gantt_tfg.png")
