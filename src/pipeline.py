"""One command for everything.

python -m src.pipeline --download        first run: fetch the 3 sources, then run all stages
python -m src.pipeline                   offline: check hashes, then run all stages from saved raw data
python -m src.pipeline --from clean      re-run from one stage onwards (after a settings change)
python -m src.pipeline --only clean      re-run one stage only
python -m src.pipeline --sample 10       live 10-record API call for the defense
python -m src.pipeline --demo            run on the invented sample, into demo_output/

Owner: member 6 (validation and publishing lead)
"""
import argparse
import sys

from . import clean, ingest, integrate, publish, transform, validate
from .common import Context
from .download import DownloadError, download_all, download_sample, verify_manifest

STAGES = {"ingest": ingest, "clean": clean, "integrate": integrate, "transform": transform,
          "validate": validate, "publish": publish}


def run(ctx, names=None):
    problems = verify_manifest(ctx)
    if problems:
        raise RuntimeError("raw data check failed: " + "; ".join(problems))
    ctx.log.info("raw files match the manifest")
    for name in names or STAGES:
        ctx.log.info("---- stage: %s ----", name)
        STAGES[name].run(ctx)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--download", action="store_true", help="fetch missing raw data first")
    parser.add_argument("--refresh", action="store_true", help="with --download: take a new dated snapshot")
    parser.add_argument("--sample", type=int, metavar="N", help="only fetch N live records, for the defense")
    parser.add_argument("--demo", action="store_true", help="use the invented sample")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--from", dest="start", choices=STAGES)
    group.add_argument("--only", choices=STAGES)
    options = parser.parse_args(argv)
    ctx = Context(demo=options.demo)
    try:
        if options.sample:
            download_sample(ctx, options.sample)
            return 0
        if options.download:
            download_all(ctx, options.refresh)
        order = list(STAGES)
        names = [options.only] if options.only else order[order.index(options.start):] if options.start else order
        run(ctx, names)
    except (RuntimeError, DownloadError, FileNotFoundError) as exc:
        ctx.log.error("%s", exc)
        return 1
    ctx.log.info("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
