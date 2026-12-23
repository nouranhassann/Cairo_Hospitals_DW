"""Duplicates inside one source, and the shared rules for fuzzy pairs.

Owner: member 4 (cleaning lead)

Rule: two records are the same facility when
  a) they share a phone number and are at most phone_max_distance_m apart, or
  b) their names are very similar and they are at most name_radius_m apart.
A phone shared by places far apart is a chain's switchboard: both rows stay, and the
number moves to the column shared_phones so that `phone` still points to one facility.
"""
import pandas as pd

from .common import distance_m, read_csv, split_list, to_float, union, write_csv
from .text_features import best_name_match

REVIEW_COLUMNS = ["stage", "record_a", "name_a", "record_b", "name_b", "score", "method", "distance_m",
                  "reason", "decision", "decided_by"]


def load_overrides(ctx):
    """Human decisions: {frozenset(record ids): 'accept' or 'reject'}."""
    if not ctx.overrides_path.exists():
        return {}
    table = read_csv(ctx.overrides_path)
    return {frozenset((r.record_a, r.record_b)): (r.decision.strip().lower(), r.reviewer) for r in table.itertuples()}


def names_of(row):
    names = [row["name_ar"], row["name_en"], row["name"], *split_list(row["alt_names"])]
    return tuple(dict.fromkeys(n for n in names if n))


def gap_m(a, b):
    points = [to_float(a["lat"]), to_float(a["lon"]), to_float(b["lat"]), to_float(b["lon"])]
    return None if None in points else distance_m(*points)


def review_row(stage, a, b, score, method, gap, reason, decision, by):
    return dict(zip(REVIEW_COLUMNS, [stage, a["record_id"], a["name"], b["record_id"], b["name"], score, method,
                                     "" if gap is None else round(gap), reason, decision, by]))


def merge_into(keep, other):
    """Fill the empty cells of `keep` from `other`; join the list columns."""
    merged = dict(keep)
    for column in keep:
        if column in ("phones", "hotlines", "shared_phones", "specialties", "alt_names", "specialty_origin", "source_records"):
            merged[column] = union(keep[column], other[column])
        elif column == "last_updated_utc":
            merged[column] = max(keep[column], other[column])
        elif not keep[column]:
            merged[column] = other[column]
    if keep["name"] != other["name"]:
        merged["alt_names"] = union(merged["alt_names"], other["name"])
    return merged


def completeness(row):
    return sum(bool(row[c]) for c in ("name_ar", "name_en", "phones", "specialties", "website", "address"))


def find_pairs(ctx, rows, source):
    """Compare every pair once. Returns accepted links and the review table."""
    conf, overrides = ctx.cfg["dedupe"], load_overrides(ctx)
    links, reviews = [], []
    phone_limit = conf["phone_max_distance_m"]
    names = [names_of(r) for r in rows]
    for i, a in enumerate(rows):
        for j in range(i + 1, len(rows)):
            b = rows[j]
            gap = gap_m(a, b)
            shared = set(split_list(a["phones"])) & set(split_list(b["phones"]))
            by_phone = bool(shared) and (phone_limit is None or gap is None or gap <= phone_limit)
            near = gap <= conf["name_radius_m"] if gap is not None else (
                a["city"] == b["city"] or "Unknown" in (a["city"], b["city"]))
            if not (shared or near):
                continue
            score, method, conflict = best_name_match(names[i], names[j])
            # Wikipedia rows have no distance to check, so only the stricter score counts there.
            accept_at = conf["name_accept"] if gap is not None else ctx.cfg["matching"]["accept_without_coords"]
            if by_phone:
                decision, reason = "accept", "duplicate_same_phone"
            elif shared:
                decision, reason = "keep_both", "shared_phone_far_apart"
            elif score >= accept_at and not conflict:
                decision, reason = "accept", "duplicate_similar_name_nearby"
            elif score >= conf["name_review"]:
                decision, reason = "pending", "qualifier_words_differ" if conflict else "similar_name_nearby"
            else:
                continue
            by = "rule"
            human = overrides.get(frozenset((a["record_id"], b["record_id"])))
            if human and human[0] in ("accept", "reject"):
                decision, by = human[0], human[1] or "reviewer"
                reason = "duplicate_confirmed_by_reviewer" if human[0] == "accept" else reason
            if decision == "accept":
                links.append((i, j, reason))
            if decision != "accept" or score < 100:
                reviews.append(review_row(f"within_{source}", a, b, score, method, gap, reason, decision, by))
    return links, reviews


def within_source(ctx, df, source):
    df["shared_phones"] = ""
    rows = df.to_dict("records")
    links, reviews = find_pairs(ctx, rows, source)

    # Union-find: if A=B and B=C then A, B and C form one group.
    parent = list(range(len(rows)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    reason_of = {}
    for i, j, reason in links:
        parent[root(j)] = root(i)
        reason_of.setdefault(i, reason)
        reason_of.setdefault(j, reason)
    groups = {}
    for i in range(len(rows)):
        groups.setdefault(root(i), []).append(i)

    result = []
    for members in groups.values():
        members.sort(key=lambda i: (-completeness(rows[i]), rows[i]["record_id"]))
        keep = rows[members[0]]
        if len(members) > 4:
            ctx.log.warning("large duplicate group (%d records) around %s: check it", len(members), keep["name"])
        for i in members[1:]:
            ctx.reject(rows[i], reason_of[i], f"merged into {keep['record_id']} ({keep['name']})")
            ctx.change("duplicates", "record", reason_of[i], keep["record_id"], rows[i]["record_id"], keep["record_id"])
            keep = merge_into(keep, rows[i])
        result.append(keep)
    out = move_shared_phones(ctx, pd.DataFrame(result, columns=df.columns))
    write_csv(pd.DataFrame(reviews, columns=REVIEW_COLUMNS), ctx.interim / f"review_within_{source}.csv")
    return out.sort_values("record_id").reset_index(drop=True)


def move_shared_phones(ctx, df):
    """A number still held by two rows is a shared line, not a facility's own phone."""
    owners = {}
    for i, phones in df["phones"].items():
        for phone in split_list(phones):
            owners.setdefault(phone, []).append(i)
    for phone, holders in owners.items():
        if len(holders) > 1:
            for i in holders:
                own = [p for p in split_list(df.at[i, "phones"]) if p != phone]
                df.at[i, "phones"] = ";".join(own)
                df.at[i, "shared_phones"] = union(df.at[i, "shared_phones"], phone)
                ctx.change("phones", "phone", "number used by several facilities moved to shared_phones",
                           df.at[i, "record_id"], phone, "")
    return df
