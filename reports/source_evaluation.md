# Source evaluation

| source | reliability | readability | cleanliness | longevity |
|---|---|---|---|---|
| OpenStreetMap (Overpass API) | Medium: volunteer edits, each with a date | High: JSON, documented tags | Low: 76% have no phone, 69% no specialty tag | High for the data; the public servers are sometimes busy, so there are two endpoints and retries |
| GeoNames EG.zip | Medium: points can be imprecise | Medium: no header row, names packed in one cell | Medium: consistent layout, but no phones or specialties | High: long-running dump with a stable layout |
| Wikipedia list | Low: few citations; some entries sit under the wrong city | Medium: free text in bullets | Low: no coordinates, mixed spellings, one section grouped by disease | Medium: the layout can change at any edit |

## Snapshots used
| file | source_url | retrieved_at_utc | rows |
|---|---|---|---|
| osm_tile1_20261223T175118Z.json | https://overpass-api.de/api/interpreter | 2026-12-23T17:51:18Z | 119 |
| osm_tile2_20261223T175118Z.json | https://overpass.private.coffee/api/interpreter | 2026-12-23T17:51:18Z | 24 |
| osm_tile3_20261223T175118Z.json | https://overpass-api.de/api/interpreter | 2026-12-23T17:51:18Z | 202 |
| osm_tile4_20261223T175118Z.json | https://overpass-api.de/api/interpreter | 2026-12-23T17:51:18Z | 167 |
| geonames_EG_20261223T175534Z.zip | https://download.geonames.org/export/dump/EG.zip | 2026-12-23T17:55:34Z | 35031 |
| geonames_readme_20261223T175534Z.txt | https://download.geonames.org/export/dump/readme.txt | 2026-12-23T17:55:34Z | 141 |
| wikipedia_hospitals_20261223T175546Z.html | https://en.wikipedia.org/wiki/List_of_hospitals_in_Egypt | 2026-12-23T17:55:46Z | 555 |

## Licences
OpenStreetMap: ODbL, credit "OpenStreetMap contributors". GeoNames: CC BY 4.0. Wikipedia: CC BY-SA 4.0.

## Ethics
One request per page, at least 1 second apart, robots.txt checked for the scraped page, a User-Agent with a contact
email, and every later run reads the saved copy. Editor names in the OSM metadata are left in the raw file only.
