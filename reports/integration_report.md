# Integration report

The sources share no key. We build a crosswalk from name similarity and distance, then merge on it.

## Merges
| merge | cardinality | left_rows | right_rows | matched | left_only | right_only | rows_after |
|---|---|---|---|---|---|---|---|
| OSM + GeoNames | one-to-one (validated by pandas) | 446 | 155 | 32 | 414 | 123 | 569 |
| Map data + Wikipedia | one-to-one (validated by pandas) | 569 | 133 | 21 | 548 | 112 | 681 |

Rows after each outer merge = matched + left only + right only.

## Which sources know each facility
| sources | facilities |
|---|---|
| osm | 399 |
| geonames | 122 |
| wikipedia | 79 |
| osm+geonames | 27 |
| osm+wikipedia | 15 |
| osm+geonames+wikipedia | 5 |
| geonames+wikipedia | 1 |

Facilities found in one source only are listed in `data/final/single_source_facilities.csv`.

## Fuzzy pairs
| stage | decision | pairs |
|---|---|---|
| map_wikipedia | accept | 21 |
| map_wikipedia | pending | 114 |
| osm_geonames | accept | 32 |
| osm_geonames | pending | 27 |
| within_geonames | accept | 1 |
| within_geonames | pending | 2 |
| within_osm | accept | 37 |
| within_osm | pending | 20 |
| within_wikipedia | pending | 52 |

Every pair is in `data/interim/fuzzy_review.csv`. A **pending** pair is not merged until a person writes
`accept` or `reject` in `config/match_overrides.csv` (the Review page of the GUI does this).

## Known limits of the matching
- Wikipedia has no coordinates, so its matches rest on the name alone and need a score of
  92 or more.
- A translated name (not a transliteration) cannot be matched by spelling.
