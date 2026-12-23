# Schedule and retry plan

**How often.** Monthly, on the 1st at 03:00 Cairo time. Hospitals change slowly and the public servers ask for light use.

**Linux or Mac (cron)**
```
CRON_TZ=Africa/Cairo
0 3 1 * * cd /path/to/team_XX_cairo_hospitals && .venv/bin/python -m src.pipeline --download --refresh
```

**Windows (Task Scheduler), one line in a Command Prompt**
```
schtasks /Create /TN "Cairo hospitals" /SC MONTHLY /D 1 /ST 03:00 /TR "cmd /c cd /d C:\path\to\team_XX_cairo_hospitals && .venv\Scripts\python -m src.pipeline --download --refresh"
```

**Retries inside one run.** Up to 4 attempts per request, waiting 5, 10 and 20 seconds. After HTTP 429 or 406 the wait is at least
30 seconds. If one Overpass server fails, the second one is tried.

**If the run still fails.** The exit code is 1 and the reason is in `logs/pipeline.log`. Without `--refresh`, run
`python -m src.pipeline --download` again: sources already saved are not downloaded twice. If a refresh fails halfway, the
sources that did succeed use their new snapshot and the others keep the previous one. The pipeline does not publish if any
validation check fails, so the last good dataset stays in `data/final/`.

**After a refresh.** Check that the row counts did not fall by more than about 10%, then look at new pairs on the Review page.
