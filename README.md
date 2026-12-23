# Greater Cairo Hospital & Clinic Directory

Team XX: replace XX here and in the folder name.

## 1. Question
Which hospitals and clinics exist in Greater Cairo, where are they, how can they be called, and what do they treat?
Which of them can be confirmed by more than one public source?

## 2. Sources
| Source | How we get it | What it gives | Main defects |
|---|---|---|---|
| OpenStreetMap, [Overpass API](https://wiki.openstreetmap.org/wiki/Overpass_API) | API, 4 map tiles | names, coordinates, phones, specialties, edit date | Arabic and English mixed, packed cells, many phone formats, missing specialties |
| [GeoNames](https://download.geonames.org/export/dump/) `EG.zip` | file download | hospital points | no header row, hospitals marked only by a code, Arabic names inside a packed cell |
| Wikipedia, [List of hospitals in Egypt](https://en.wikipedia.org/wiki/List_of_hospitals_in_Egypt) | scraped once, then cached | names, city, some districts | no coordinates, different spellings, some entries under the wrong city, one section grouped by disease |

Full evaluation: [reports/source_evaluation.md](reports/source_evaluation.md).

## 3. How to run
Python 3.11 or newer. No API key is needed. On Windows, double-click `START.bat`: it installs, downloads and opens the GUI.
By hand:

```
python -m venv .venv
.venv\Scripts\activate            (Windows)      source .venv/bin/activate   (Mac, Linux)
pip install -r requirements.txt
```
Put the team's email in `contact_email` in `config.yaml`, and the instructor's personal twist under `twist`. Then:

| Command | What it does |
|---|---|
| `python -m src.pipeline --download` | first run: downloads the 3 sources, then runs every stage |
| `python -m src.pipeline` | **the one command**: offline, checks the hashes, then runs every stage |
| `python -m src.pipeline --from clean` | re-runs from one stage after a settings change (`--only clean` runs just that stage) |
| `python -m src.pipeline --sample 10` | live 10-record API call for the defense |
| `python -m src.trace F-XXXXXXXX` | traces a final row to its raw records and every change |
| `python -m app.app` | opens the GUI at http://127.0.0.1:5000 |
| `python -m pytest -q` | runs the tests |

Add `--demo` to the pipeline, trace or GUI command to use `sample_data/`. Those facilities are **invented** and exist only
to test the code. Their output goes to `demo_output/` and never mixes with the real data.

## 4. Row counts
<!-- AUTO:COUNTS -->
| source | raw_rows | rejected | merged_as_duplicate | final_rows | difference |
|---|---|---|---|---|---|
| osm | 512 | 27 | 39 | 446 | 0 |
| geonames | 35031 | 34874 | 34 | 123 | 0 |
| wikipedia | 282 | 161 | 42 | 79 | 0 |
| TOTAL | 35825 | 35062 | 115 | 648 | 0 |

Final dataset: **648 rows, 25 columns** in `data/final/facilities.csv`; 362 facility-specialty pairs in `facility_specialty_links.csv`.
raw = rejected + merged_as_duplicate + final, so `difference` must be 0.
<!-- /AUTO:COUNTS -->

## 5. Key cleaning decisions
1. **Unknown stays empty.** A wrong hospital phone number is worse than none, so no value is guessed.
2. **Phones become `+20...`.** Arabic digits are converted first; eight-digit Cairo numbers get the area code 2. Five-digit
   short numbers have no international form, so they go to `hotlines`.
3. **A shared phone means a duplicate only within 1,000 m.** Hospital chains print one switchboard for every branch. Farther
   apart, both rows stay and the number moves to `shared_phones`. Set `phone_max_distance_m: null` to merge on any shared phone.
4. **Similar names merge at a score of 88 or more within 200 m.** Scores from 75 to 88 wait for a person. A pair whose words
   disagree ("University" and "Specialized") always waits.
5. **Wikipedia matches need 92 or more** and a clear lead over the second candidate, because there is no distance to check.
6. **Generic words are ignored when comparing names** (hospital, clinic, El, مستشفى), otherwise every hospital looks alike.
7. **"General Hospital" is not a specialty.** It describes the hospital type, so it adds nothing to the link table.
8. **Districts come from the address first, then from the nearest district centre.** `district_method` says which.

## 6. Figures
<!-- AUTO:FIGURES -->
**Facilities per district.** Unassigned has the most listed facilities (69 of 648); the top three districts hold 26% of the directory. 78% of districts were estimated from the nearest district centre, so neighbouring districts may trade a few facilities.

![Facilities per district](reports/figures/1_facilities_per_district.png)

**Top 15 specialties.** Ophthalmology is the most listed specialty (32 facilities). 412 of 648 facilities list no specialty at all, so these bars count what is written down, not what is offered.

![Top 15 specialties](reports/figures/2_top_specialties.png)

**Facilities by number of sources.** 600 of 648 facilities (93%) appear in one source only (osm 399, geonames 122, wikipedia 79). They cannot be cross-checked here, so they deserve a call before the NGO relies on them.

![Facilities by number of sources](reports/figures/3_source_overlap.png)

**Missing values before and after cleaning.** The biggest improvement is in district: 92% missing before, 11% after. Phone is still missing for 87% of facilities, because unknown values are never guessed.

![Missing values before and after cleaning](reports/figures/4_missing_values.png)

**Main numeric column: distance to central Cairo.** The largest distance fell from 309 km to 58 km once records outside Greater Cairo were rejected; the median is 9.1 km.

![Main numeric column: distance to central Cairo](reports/figures/5_distance_before_after.png)

**Rows matched in the main merges.** 32 of 155 GeoNames records and 21 of 133 Wikipedia records were matched to an existing facility. The rest are a coverage finding or a spelling the rules could not match: see the fuzzy review file.

![Rows matched in the main merges](reports/figures/6_merge_match.png)
<!-- /AUTO:FIGURES -->

## 7. Limitations
- The directory shows what volunteers wrote down. A district with few facilities may simply be poorly mapped.
- An empty specialty means "not listed", not "not offered".
- Nearest-centre districts are estimates near borders. The centres in `config/districts.csv` were typed by hand; the data
  quality report compares them with GeoNames.
- Facilities known only from Wikipedia have no coordinates or phone.
- Matching compares spelling and sound. It cannot match a translated name with its original.
- Phones are checked for format only. Nobody called them.

## 8. Team roles
| Role | Member | Files |
|---|---|---|
| 1. Files and profiling | _name_ | `src/ingest.py` (GeoNames), manifest in `src/download.py`, quality report in `src/publish.py` |
| 2. API and integration | _name_ | Overpass part of `src/download.py`, `src/integrate.py` |
| 3. Scraping and text | _name_ | Wikipedia part of `src/ingest.py` and `src/download.py`, `src/text_features.py`, `src/phones.py`, `config/specialty_vocab.csv` |
| 4. Cleaning | _name_ | `src/clean.py`, `src/dedupe.py`, fuzzy review |
| 5. Dates and transformation | _name_ | `src/dates.py`, `src/transform.py`, `src/figures.py` |
| 6. Validation and publishing | _name_ | `src/common.py`, `src/validate.py`, `src/publish.py`, `src/pipeline.py`, `app/`, `schedule.md` |
