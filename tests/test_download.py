"""Download logic without the internet: every reply below is faked."""
import io
import json
import zipfile

import pytest

from src import download
from src.common import Context
from src.download import DownloadError


class Reply:
    def __init__(self, status=200, content=b""):
        self.status_code, self.content, self.text = status, content, content.decode("utf-8", "replace")


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    ctx = Context(demo=True)
    ctx.demo, ctx.raw, ctx.manifest = False, tmp_path, tmp_path / "MANIFEST.csv"
    ctx.cfg["contact_email"] = "team@university.example"
    ctx.waits = []
    monkeypatch.setattr(download.time, "sleep", ctx.waits.append)
    return ctx


def fake_site(monkeypatch, osm_replies=None, robots=b"User-agent: *\nDisallow: /w/\n"):
    calls = []
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("EG.txt", "a\nb\n")

    def request(method, url, headers, timeout, **kwargs):
        calls.append((url, headers["User-Agent"]))
        assert timeout
        if "interpreter" in url:
            return (osm_replies.pop(0) if osm_replies else
                    Reply(content=json.dumps({"elements": [{"type": "node", "id": len(calls)}]}).encode()))
        if "robots" in url:
            return Reply(content=robots)
        return Reply(content=archive.getvalue() if url.endswith(".zip") else b"<ul><li>x</li></ul>")
    monkeypatch.setattr(download.requests, "request", request)
    return calls


def test_downloads_once_then_uses_the_cache(ctx, monkeypatch):
    calls = fake_site(monkeypatch)
    download.download_all(ctx)
    assert download.verify_manifest(ctx) == []
    assert len(download.latest_files(ctx, "osm")) == 4
    assert all("team@university.example" in agent for _, agent in calls)
    before = len(calls)
    download.download_all(ctx)
    assert len(calls) == before


def test_busy_server_waits_30_seconds_then_retries(ctx, monkeypatch):
    fake_site(monkeypatch, [Reply(429), Reply(content=b'{"elements": []}')])
    download.fetch_overpass(ctx, "query")
    assert ctx.waits == [30]


def test_incomplete_answer_moves_to_the_second_endpoint(ctx, monkeypatch):
    calls = fake_site(monkeypatch, [Reply(content=b'{"elements": [], "remark": "runtime error: timed out"}'),
                                    Reply(content=b'{"elements": []}')])
    endpoint, _, _ = download.fetch_overpass(ctx, "query")
    assert endpoint == ctx.cfg["sources"]["overpass"]["endpoints"][1] and len(calls) == 2


def test_robots_txt_is_respected(ctx, monkeypatch):
    fake_site(monkeypatch, robots=b"User-agent: *\nDisallow: /wiki/\n")
    with pytest.raises(DownloadError, match="robots"):
        download.download_wikipedia(ctx)


def test_changed_raw_file_is_detected(ctx, monkeypatch):
    fake_site(monkeypatch)
    download.download_all(ctx)
    download.latest_files(ctx, "wikipedia")[0].write_bytes(b"edited")
    assert len(download.verify_manifest(ctx)) == 1


def test_contact_email_is_required(ctx):
    ctx.cfg["contact_email"] = "CHANGE_ME@example.com"
    with pytest.raises(DownloadError, match="contact_email"):
        download.download_all(ctx)
