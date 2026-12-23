# Validation report

| check | passed | failing_rows |
|---|---|---|
| raw files match the manifest hashes | PASS | 0 |
| raw rows = rejected + merged + final, per source | PASS | 0 |
| facility_id is present and unique | PASS | 0 |
| every facility has a name | PASS | 0 |
| every phone is a valid +20 number | PASS | 0 |
| no phone is shared by two facilities | PASS | 0 |
| coordinates are inside Greater Cairo | PASS | 0 |
| every facility from a map source has coordinates | PASS | 0 |
| district is in the reference list | PASS | 0 |
| each source record belongs to one facility | PASS | 0 |
| every link points to a facility | PASS | 0 |
| every specialty is in the vocabulary | PASS | 0 |
| facility-specialty pairs are unique | PASS | 0 |
| dates are valid UTC and not after the download | PASS | 0 |

## Row reconciliation
| source | raw_rows | rejected | merged_as_duplicate | final_rows | difference |
|---|---|---|---|---|---|
| osm | 512 | 27 | 39 | 446 | 0 |
| geonames | 35031 | 34874 | 34 | 123 | 0 |
| wikipedia | 282 | 161 | 42 | 79 | 0 |
| TOTAL | 35825 | 35062 | 115 | 648 | 0 |

`merged_as_duplicate` rows are saved in `data/rejected/` too, so raw = rejected files + final.

## Coverage notes (not failures)
- Facilities without coordinates (known only from Wikipedia): 79 of 648 (12.2%).
- Facilities without a phone of their own: 561 (86.6%).
- Facilities with no specialty listed anywhere: 412.
