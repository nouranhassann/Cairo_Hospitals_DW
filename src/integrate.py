"""Stage 3, integrate: OpenStreetMap + GeoNames + Wikipedia -> one row per facility.

Owner: member 2 (API and integration lead)

There is no shared key between the sources, so we first build a crosswalk (which record is
which) from names and distance, check it is one-to-one, and only then merge on it.
"""
import hashlib

import pandas as pd

from .common import md_table, read_csv, split_list, write_csv
from .dedupe import (REVIEW_COLUMNS, gap_m, load_overrides, merge_into, move_shared_phones, names_of, review_row)
from .text_features import best_name_match


def candidate_decision(ctx, a, b, gap, score, method, conflict, lead):
    """Rule for one pair. lead = how far this score is ahead of the next best candidate."""
    conf = ctx.cfg["matching"]
    if score < conf["review"]:
        return None, ""
    if conflict:
        return "pending", "qualifier_words_differ"
    if lead < conf["min_gap_to_second"]:
        return "pending", "two_candidates_too_close"
    if gap is None:
        if a["district"] != b["district"] and b["district_method"] in ("text_after_name", "words_in_name"):
            return "pending", "district_differs"
        if method == "arabic_vs_latin":
            return "pending", "arabic_to_latin_without_distance"
        return ("accept", "name_only") if score >= conf["accept_without_coords"] else ("pending", "name_only")
    if method == "arabic_vs_latin" and gap > ctx.cfg["dedupe"]["name_radius_m"]:
        return "pending", "arabic_to_latin_far"
    return ("accept", "name_and_distance") if score >= conf["accept"] else ("pending", "name_and_distance")


def build_crosswalk(ctx, left, right, stage):
    """Compare all pairs, decide, then keep at most one partner per record (best score first)."""
    overrides, radius = load_overrides(ctx), ctx.cfg["matching"]["geo_radius_m"]
    lefts, rights = left.to_dict("records"), right.to_dict("records")
    left_names = [names_of(r) for r in lefts]
    accepted, reviews = [], []
    for b in rights:
        names_b, scored = names_of(b), []
        for a, names_a in zip(lefts, left_names):
            gap = gap_m(a, b)
            human = overrides.get(frozenset((a["record_id"], b["record_id"])))
            if gap is not None and gap > radius and not human:
                continue
            scored.append((best_name_match(names_a, names_b), gap, a, human))
        # clean matches first, then score, then distance
        scored.sort(key=lambda s: (-s[0][0], s[0][2], s[1] if s[1] is not None else 0))
        for rank, ((score, method, conflict), gap, a, human) in enumerate(scored):
            rivals = [s[0][0] for k, s in enumerate(scored) if k != rank and not s[0][2]]
            lead = score - max(rivals, default=0)
            decision, reason = candidate_decision(ctx, a, b, gap, score, method, conflict, lead)
            by = "rule"
            if human and human[0] in ("accept", "reject"):
                decision, by, reason = human[0], human[1] or "reviewer", "reviewer_decision"
            if decision is None or (decision == "pending" and rank >= 3):
                continue
            if decision == "accept":
                accepted.append((by == "rule", -score, gap or 0, a["record_id"], b["record_id"], len(reviews)))
            reviews.append(review_row(stage, a, b, score, method, gap, reason, decision, by))
    used_a, used_b, pairs = set(), set(), []
    for _, _, _, id_a, id_b, position in sorted(accepted):
        if id_a in used_a or id_b in used_b:
            reviews[position].update(decision="pending", reason="partner_already_matched")
            continue
        used_a.add(id_a)
        used_b.add(id_b)
        pairs.append((id_a, id_b))
    return pd.DataFrame(pairs, columns=["left_id", "right_id"]), pd.DataFrame(reviews, columns=REVIEW_COLUMNS)


def merge_sources(ctx, left, right, crosswalk, name):
    """Outer merge on the crosswalk. pandas itself checks the cardinality."""
    keyed = right.merge(crosswalk, left_on="record_id", right_on="right_id", how="left", validate="one_to_one")
    keyed["left_id"] = keyed["left_id"].fillna(keyed["record_id"])      # unmatched rows keep their own id
    merged = left.merge(keyed, left_on="record_id", right_on="left_id", how="outer", validate="one_to_one",
                        indicator=True, suffixes=("", "_right"))
    counts = merged["_merge"].value_counts()
    stats = {"merge": name, "cardinality": "one-to-one (validated by pandas)",
             "left_rows": len(left), "right_rows": len(right), "matched": int(counts["both"]),
             "left_only": int(counts["left_only"]), "right_only": int(counts["right_only"]), "rows_after": len(merged)}
    ctx.log.info("integrate: %s", stats)

    left_rows = {r["record_id"]: r for r in left.to_dict("records")}
    right_rows = {r["record_id"]: r for r in right.to_dict("records")}
    partner = dict(zip(crosswalk["left_id"], crosswalk["right_id"]))
    result = []
    for id_a, a in left_rows.items():
        if id_a in partner:
            b = right_rows.pop(partner[id_a])
            ctx.reject(b, "merged_with_other_source", f"merged into {id_a} ({a['name']})")
            ctx.change("integration", "record", f"{name} match", id_a, b["record_id"], id_a)
            a = merge_into(a, b)
        result.append(a)
    result += list(right_rows.values())
    assert len(result) == len(merged), "row count changed between merge and coalesce"
    return pd.DataFrame(result, columns=left.columns), stats


def apply_twist(ctx, df):
    twist = ctx.cfg["twist"]
    keep = pd.Series(True, index=df.index)
    if twist["governorates"]:
        keep &= df["governorate"].isin(twist["governorates"])
    if twist["districts"]:
        keep &= df["district"].isin(twist["districts"])
    for row in df[~keep].to_dict("records"):
        ctx.reject(row, "outside_team_twist", f"{row['district']}, {row['governorate']}")
    return df[keep]


def write_report(ctx, stats, facilities, reviews):
    combos = facilities["sources"].value_counts().rename_axis("sources").reset_index(name="facilities")
    decisions = reviews.groupby(["stage", "decision"]).size().reset_index(name="pairs")
    text = f"""# Integration report

The sources share no key. We build a crosswalk from name similarity and distance, then merge on it.

## Merges
{md_table(pd.DataFrame(stats))}

Rows after each outer merge = matched + left only + right only.

## Which sources know each facility
{md_table(combos)}

Facilities found in one source only are listed in `data/final/single_source_facilities.csv`.

## Fuzzy pairs
{md_table(decisions)}

Every pair is in `data/interim/fuzzy_review.csv`. A **pending** pair is not merged until a person writes
`accept` or `reject` in `config/match_overrides.csv` (the Review page of the GUI does this).

## Known limits of the matching
- Wikipedia has no coordinates, so its matches rest on the name alone and need a score of
  {ctx.cfg['matching']['accept_without_coords']} or more.
- A translated name (not a transliteration) cannot be matched by spelling.
"""
    (ctx.reports / "integration_report.md").write_text(text, encoding="utf-8")


def run(ctx):
    tables = {s: read_csv(ctx.interim / f"2_{s}_clean.csv") for s in ("osm", "geonames", "wikipedia")}
    walk1, review1 = build_crosswalk(ctx, tables["osm"], tables["geonames"], "osm_geonames")
    combined, stats1 = merge_sources(ctx, tables["osm"], tables["geonames"], walk1, "OSM + GeoNames")
    walk2, review2 = build_crosswalk(ctx, combined, tables["wikipedia"], "map_wikipedia")
    combined, stats2 = merge_sources(ctx, combined, tables["wikipedia"], walk2, "Map data + Wikipedia")
    write_csv(pd.DataFrame([stats1, stats2]), ctx.interim / "merge_stats.csv")

    # Disease-section entries whose city nobody could confirm
    unknown = combined["governorate"].eq("Unknown") & combined["source_records"].str.startswith("wikipedia")
    for row in combined[unknown].to_dict("records"):
        ctx.reject(row, "city_unknown_and_unmatched", "no city on the page and no match on the map")
    combined = apply_twist(ctx, combined[~unknown])

    combined = move_shared_phones(ctx, combined.reset_index(drop=True))
    order = ["osm", "geonames", "wikipedia"]
    combined["sources"] = [
        "+".join(s for s in order if any(r.startswith(s + ":") for r in split_list(ids))) for ids in combined["source_records"]]
    # The id comes from the first source record, so it survives a re-run.
    combined["facility_id"] = ["F-" + hashlib.sha1(r.encode()).hexdigest()[:8].upper() for r in combined["record_id"]]
    combined = combined.sort_values("facility_id").reset_index(drop=True)
    write_csv(combined, ctx.interim / "3_facilities_integrated.csv")

    within = [read_csv(ctx.interim / f"review_within_{s}.csv") for s in tables]
    reviews = pd.concat([review1, review2, *within], ignore_index=True).astype(str)
    write_csv(reviews, ctx.interim / "fuzzy_review.csv")
    write_report(ctx, [stats1, stats2], combined, reviews)
    ctx.save_stage_logs("integrate")
