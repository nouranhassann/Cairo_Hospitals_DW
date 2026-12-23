# Data quality report

All numbers are computed by the pipeline from the raw snapshots.

## Records per source
| source | raw_rows |
|---|---|
| osm | 512 |
| geonames | 35031 |
| wikipedia | 282 |

GeoNames raw rows are the whole Egypt file; only hospital codes go on.

## Missing values per source, before cleaning (% of rows)
| column | osm | geonames | wikipedia |
|---|---|---|---|
| name | 6.1 | 0.0 | 0.0 |
| name_ar | 32.1 | 1.9 | 100.0 |
| name_en | 40.3 | 0.0 | 100.0 |
| alt_names | 88.6 | 1.4 | 100.0 |
| facility_type | 0.0 | 0.0 | 0.0 |
| lat | 0.0 | 0.0 | 100.0 |
| lon | 0.0 | 0.0 | 100.0 |
| phone | 76.3 | 100.0 | 100.0 |
| website | 93.0 | 100.0 | 100.0 |
| address | 73.6 | 100.0 | 100.0 |
| district | 84.5 | 100.0 | 100.0 |
| city | 84.5 | 100.0 | 0.0 |
| detail | 100.0 | 100.0 | 75.2 |
| specialty | 68.9 | 100.0 | 68.4 |
| emergency | 88.3 | 100.0 | 100.0 |
| updated | 0.0 | 0.0 | 0.0 |
| survey_date | 93.3 | 100.0 | 100.0 |

## Defects found
| defect | rows |
|---|---|
| OSM names with Arabic and Latin letters together | 7 |
| OSM phone cells with several numbers | 78 |
| OSM phone cells with Arabic digits | 0 |
| OSM specialty cells with several values | 54 |
| Same name repeated inside OSM | 16 |
| GeoNames hospitals with an Arabic name in the packed cell | 210 |

## Coordinate ranges before cleaning
| source | lat min | lat max | lon min | lon max |
|---|---|---|---|---|
| geonames | 30.005 | 31.313 | 29.873 | 34.17 |
| osm | 29.583 | 30.424 | 30.834 | 31.811 |

## Rows rejected or merged, with reasons
| source | reject_reason | rows |
|---|---|---|
| geonames | duplicate_similar_name_nearby | 2 |
| geonames | merged_with_other_source | 32 |
| geonames | not_a_hospital_code | 34817 |
| geonames | outside_greater_cairo | 57 |
| osm | duplicate_same_phone | 22 |
| osm | duplicate_similar_name_nearby | 17 |
| osm | no_name | 22 |
| osm | outside_greater_cairo | 4 |
| osm | same_osm_object_in_two_tiles | 1 |
| wikipedia | city_outside_greater_cairo | 111 |
| wikipedia | city_unknown_and_unmatched | 33 |
| wikipedia | duplicate_similar_name_nearby | 21 |
| wikipedia | merged_with_other_source | 21 |
| wikipedia | name_says_other_city | 17 |

## Missing values before and after (%)
| column | before | after |
|---|---|---|
| name_ar | 44.7 | 19.0 |
| name_en | 48.5 | 19.0 |
| phone | 88.0 | 86.6 |
| website | 96.4 | 94.6 |
| address | 86.6 | 80.6 |
| district | 92.2 | 10.6 |
| specialty | 75.4 | 63.6 |
| coordinates | 28.0 | 12.2 |
| last_updated | 0.0 | 0.0 |

![Missing values](figures/4_missing_values.png)
![Distance](figures/5_distance_before_after.png)

## Missing-value policy
1. An unknown value stays empty. Phones, specialties, websites and addresses are never guessed.
2. A map record without coordinates, or a record without any name, is rejected.
3. A missing district is estimated from the nearest district centre and marked `nearest_center`.
4. When two records are merged, empty cells are filled from the other record; filled cells are not overwritten.

## Check of the district reference table
The centres in `config/districts.csv` were typed by hand. This compares each one with a GeoNames place of the
same name. Correct any row above about 3 km before trusting the district counts.

| district | km_to_same_name_in_geonames |
|---|---|
| Zamalek | 0.4 |
| Downtown | 0.6 |
| Garden City | 0.4 |
| Sayeda Zeinab | 0.2 |
| Old Cairo | 0.8 |
| Manial | 0.3 |
| Maadi | 0.2 |
| Basatin | 0.8 |
| Dar El Salam | 1.2 |
| Mokattam | no place with this name |
| Helwan | 3.3 |
| Tebbin | no place with this name |
| 15th of May City | 3.3 |
| Nasr City | 1.3 |
| Heliopolis | 5.7 |
| El Nozha | 0.3 |
| Abbasia | 0.7 |
| Gabal Akhdar | 2.3 |
| Ain Shams | 1.2 |
| Matariya | 0.4 |
| El Marg | 0.5 |
| El Salam City | no place with this name |
| Zeitoun | 0.6 |
| Hadayek El Kobba | 0.6 |
| Shubra | 1.1 |
| Rod El Farag | 0.6 |
| El Sahel | no place with this name |
| Zawya El Hamra | 0.8 |
| Sharabiya | no place with this name |
| Bulaq | 0.3 |
| Bab El Sharia | 0.1 |
| El Gamaliya | 0.1 |
| El Darb El Ahmar | 0.3 |
| El Khalifa | 0.6 |
| New Cairo | 1.1 |
| El Rehab | no place with this name |
| Madinaty | 1.8 |
| El Shorouk | 0.6 |
| Badr City | no place with this name |
| Giza District | no place with this name |
| Dokki | 0.0 |
| Agouza | 0.3 |
| Mohandessin | 0.2 |
| Imbaba | 0.1 |
| Boulaq El Dakrour | 0.9 |
| Haram | no place with this name |
| Faisal | 3.4 |
| Omraniya | 0.8 |
| Warraq | no place with this name |
| 6th of October City | 1.5 |
| Sheikh Zayed City | 3.7 |
| Hawamdeya | no place with this name |
| Badrashein | 3.6 |
| Kerdasa | 0.4 |
| Ausim | 0.0 |
| Shubra El Kheima | 0.6 |
| El Khanka | 0.0 |
| El Obour | 0.2 |
| Qalyub | 0.0 |
| El Qanater | 0.1 |
