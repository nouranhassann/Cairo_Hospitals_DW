"""The 6 required figures, drawn with pandas plotting from pipeline tables.

Owner: member 5 (dates and transformation lead)
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .common import SOURCES, distance_m, read_csv, to_float  # noqa: E402

BLUE, ORANGE, INK, MUTED = "#257de0", "#f47230", "#191919", "#666666"
MISSING_COLUMNS = ["name_ar", "name_en", "phone", "website", "address", "district", "specialty", "coordinates", "last_updated"]


def style():
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": "#cccccc", "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK,
        "axes.titlesize": 13, "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.titlecolor": INK,
        "axes.grid": True, "grid.color": "#ececec", "axes.axisbelow": True, "figure.facecolor": "white"})


def save(ctx, ax, name):
    if ctx.demo:
        ax.figure.text(0.99, 0.005, "INVENTED SAMPLE DATA - not real facilities", ha="right", color="#dc3c3d", fontsize=9)
    ax.figure.tight_layout(rect=(0, 0.02, 1, 1))
    ax.figure.savefig(ctx.figures / name, dpi=150)
    plt.close(ax.figure)


def label_bars(ax, fmt="{:.0f}"):
    if ax.patches and ax.patches[0].get_x() != 0:      # vertical bars: leave room for the label
        ax.margins(y=0.1)
    for bars in ax.containers:
        ax.bar_label(bars, fmt=fmt, padding=3, fontsize=9, color=INK)


def ingested(ctx):
    return pd.concat([read_csv(ctx.interim / f"1_{s}_ingested.csv") for s in SOURCES], ignore_index=True)


def missing_share(ctx):
    """Percent of empty cells per column, before cleaning (all hospital records) and after (facilities)."""
    before, after = ingested(ctx), read_csv(ctx.interim / "4_facilities.csv")
    before = before.assign(coordinates=before["lat"], last_updated=before["updated"])
    after = after.assign(coordinates=after["lat"], last_updated=after["last_updated_utc"],
                         specialty=after["n_specialties"].replace("0", ""),
                         district=after["district"].replace("Unassigned", ""))
    return pd.DataFrame({"before": before[MISSING_COLUMNS].eq("").mean() * 100,
                         "after": after[MISSING_COLUMNS].eq("").mean() * 100}).round(1)


def center_distances(ctx):
    """Main numeric column: distance to central Cairo in km, before and after cleaning."""
    points = ingested(ctx)[["lat", "lon"]].apply(lambda c: c.map(to_float)).dropna()
    before = pd.Series([distance_m(a, b, *ctx.cfg["center"]) / 1000 for a, b in points.itertuples(index=False)], dtype=float)
    after = read_csv(ctx.interim / "4_facilities.csv")["distance_to_center_km"].map(to_float).dropna().astype(float)
    return before, after.reset_index(drop=True)


def draw_all(ctx):
    """Draw and save every figure; return [(file, title, finding)] built from the same numbers."""
    style()
    f, links = read_csv(ctx.interim / "4_facilities.csv"), read_csv(ctx.interim / "4_links.csv")
    n, notes = len(f), []

    per_district = f["district"].value_counts().sort_values()
    ax = per_district.plot.barh(figsize=(8, max(4, 0.27 * len(per_district) + 1.2)), color=BLUE, width=0.72)
    ax.set(title="Facilities per district", xlabel="Number of facilities", ylabel="District")
    ax.grid(axis="y", visible=False)
    label_bars(ax)
    save(ctx, ax, "1_facilities_per_district.png")
    top = per_district.iloc[::-1]
    estimated = f["district_method"].eq("nearest_center").mean() * 100
    notes.append(("1_facilities_per_district.png", "Facilities per district",
                  f"{top.index[0]} has the most listed facilities ({top.iloc[0]} of {n}); the top three districts hold "
                  f"{100 * top.head(3).sum() / n:.0f}% of the directory. {estimated:.0f}% of districts were estimated "
                  "from the nearest district centre, so neighbouring districts may trade a few facilities."))

    top15 = links["label_en"].value_counts().head(15)
    if len(top15):
        ax = top15.plot.bar(figsize=(9, 5.2), color=BLUE, width=0.72)
        ax.set(title="Top 15 specialties", xlabel="Specialty", ylabel="Number of facilities")
        ax.grid(axis="x", visible=False)
        plt.setp(ax.get_xticklabels(), rotation=40, ha="right")
        label_bars(ax)
        save(ctx, ax, "2_top_specialties.png")
        none = int(f["n_specialties"].eq("0").sum())
        notes.append(("2_top_specialties.png", "Top 15 specialties",
                      f"{top15.index[0]} is the most listed specialty ({top15.iloc[0]} facilities). {none} of {n} facilities "
                      "list no specialty at all, so these bars count what is written down, not what is offered."))

    by_source = f["n_sources"].astype(int).value_counts().reindex([1, 2, 3], fill_value=0)
    by_source.index = ["One source only", "Two sources", "All three sources"]
    ax = by_source.plot.bar(figsize=(7, 4.6), color=BLUE, width=0.55, rot=0)
    ax.set(title="In how many sources is each facility found?", xlabel="Sources that list the facility", ylabel="Number of facilities")
    ax.grid(axis="x", visible=False)
    label_bars(ax)
    save(ctx, ax, "3_source_overlap.png")
    only = f.loc[f["n_sources"].eq("1"), "sources"].value_counts()
    detail = ", ".join(f"{k} {v}" for k, v in only.items())
    notes.append(("3_source_overlap.png", "Facilities by number of sources",
                  f"{by_source.iloc[0]} of {n} facilities ({100 * by_source.iloc[0] / n:.0f}%) appear in one source only ({detail}). "
                  "They cannot be cross-checked here, so they deserve a call before the NGO relies on them."))

    missing = missing_share(ctx).sort_values("before")
    ax = missing[["after", "before"]].plot.barh(figsize=(8, 5.6), color=[BLUE, ORANGE], width=0.76)
    ax.set(title="Share of missing values, before and after cleaning", xlabel="Missing values (% of rows)", ylabel="Column",
           xlim=(0, 112))
    ax.grid(axis="y", visible=False)
    label_bars(ax, "{:.0f}")
    handles, _ = ax.get_legend_handles_labels()
    ax.legend(handles[::-1], ["Before (ingested records)", "After (final facilities)"], loc="lower right", frameon=True)
    save(ctx, ax, "4_missing_values.png")
    gain = (missing["before"] - missing["after"]).idxmax()
    notes.append(("4_missing_values.png", "Missing values before and after cleaning",
                  f"The biggest improvement is in {gain}: {missing.at[gain, 'before']:.0f}% missing before, "
                  f"{missing.at[gain, 'after']:.0f}% after. Phone is still missing for {missing.at['phone', 'after']:.0f}% of "
                  "facilities, because unknown values are never guessed."))

    before, after = center_distances(ctx)
    ax = pd.DataFrame({"After": after, "Before": before}).plot.box(
        vert=False, figsize=(8, 3.8), logx=True, widths=0.5, patch_artist=True,
        color={"boxes": BLUE, "whiskers": MUTED, "caps": MUTED, "medians": "white"}, medianprops={"linewidth": 2},
        flierprops={"marker": "o", "markersize": 4, "markerfacecolor": ORANGE, "markeredgecolor": "none", "alpha": 0.6})
    ax.set(title="Distance to central Cairo, before and after cleaning", xlabel="Distance to Tahrir Square (km, log scale)",
           ylabel="Cleaning")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
    save(ctx, ax, "5_distance_before_after.png")
    notes.append(("5_distance_before_after.png", "Main numeric column: distance to central Cairo",
                  f"The largest distance fell from {before.max():.0f} km to {after.max():.0f} km once records outside Greater "
                  f"Cairo were rejected; the median is {after.median():.1f} km."))

    stats = read_csv(ctx.interim / "merge_stats.csv").set_index("merge")[["matched", "left_only", "right_only"]].astype(int)
    parts = pd.DataFrame({
        "OSM + GeoNames": [stats.iloc[0]["matched"], stats.iloc[0]["left_only"], stats.iloc[0]["right_only"]],
        "Map data + Wikipedia": [stats.iloc[1]["matched"], stats.iloc[1]["left_only"], stats.iloc[1]["right_only"]]},
        index=["Matched", "Left source only", "Right source only"])
    ax = parts.plot.bar(figsize=(8, 4.8), color=[BLUE, ORANGE], width=0.7, rot=0)
    ax.set(title="Rows matched in each merge", xlabel="Result of the merge (left + right)", ylabel="Number of rows")
    ax.grid(axis="x", visible=False)
    ax.legend(frameon=False)
    label_bars(ax)
    save(ctx, ax, "6_merge_match.png")
    first, second = stats.iloc[0], stats.iloc[1]
    notes.append(("6_merge_match.png", "Rows matched in the main merges",
                  f"{first['matched']} of {first['matched'] + first['right_only']} GeoNames records and {second['matched']} of "
                  f"{second['matched'] + second['right_only']} Wikipedia records were matched to an existing facility. The rest "
                  "are a coverage finding or a spelling the rules could not match: see the fuzzy review file."))
    return notes
