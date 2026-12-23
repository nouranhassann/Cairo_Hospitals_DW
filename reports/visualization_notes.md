# Visualization notes

## Facilities per district
`figures/1_facilities_per_district.png`

Unassigned has the most listed facilities (69 of 648); the top three districts hold 26% of the directory. 78% of districts were estimated from the nearest district centre, so neighbouring districts may trade a few facilities.

## Top 15 specialties
`figures/2_top_specialties.png`

Ophthalmology is the most listed specialty (32 facilities). 412 of 648 facilities list no specialty at all, so these bars count what is written down, not what is offered.

## Facilities by number of sources
`figures/3_source_overlap.png`

600 of 648 facilities (93%) appear in one source only (osm 399, geonames 122, wikipedia 79). They cannot be cross-checked here, so they deserve a call before the NGO relies on them.

## Missing values before and after cleaning
`figures/4_missing_values.png`

The biggest improvement is in district: 92% missing before, 11% after. Phone is still missing for 87% of facilities, because unknown values are never guessed.

## Main numeric column: distance to central Cairo
`figures/5_distance_before_after.png`

The largest distance fell from 309 km to 58 km once records outside Greater Cairo were rejected; the median is 9.1 km.

## Rows matched in the main merges
`figures/6_merge_match.png`

32 of 155 GeoNames records and 21 of 133 Wikipedia records were matched to an existing facility. The rest are a coverage finding or a spelling the rules could not match: see the fuzzy review file.
