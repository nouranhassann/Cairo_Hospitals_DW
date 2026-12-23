"""The whole pipeline on the invented sample."""
import hashlib

from src.common import Context, read_csv
from src.pipeline import main
from src.trace import trace
from src.validate import reconcile


def test_sample_run_reconciles_and_repeats():
    assert main(["--demo"]) == 0
    ctx = Context(demo=True)
    final = ctx.final / "facilities.csv"
    first = hashlib.sha256(final.read_bytes()).hexdigest()
    assert reconcile(ctx)["difference"].eq(0).all()
    assert len(list(ctx.figures.glob("*.png"))) == 6
    assert main(["--demo", "--from", "clean"]) == 0
    assert hashlib.sha256(final.read_bytes()).hexdigest() == first
    facility = read_csv(final).query("n_sources == '2'").iloc[0]
    story = trace(ctx, facility["facility_id"])
    assert len(story["raw"]) >= 2 and story["changes"] and story["merged"]
