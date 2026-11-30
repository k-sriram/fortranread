"""Only successful qualification of the selected release may reach publishing."""

import argparse
import io
import json
from copy import deepcopy
from urllib.error import HTTPError

import pytest

from tools import check_publishing as publishing

REPOSITORY = "k-sriram/fortranread"
SOURCE = dict(commit="a" * 40, expected_tag="v1.0.0", tag_verified=True)


@pytest.fixture
def run():
    return dict(
        id=123,
        repository=dict(full_name=REPOSITORY),
        head_repository=dict(full_name=REPOSITORY),
        path=".github/workflows/runtime.yml",
        event="push",
        head_sha=SOURCE["commit"],
        status="completed",
        conclusion="success",
    )


@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
def test_successful_qualification_from_this_source_is_accepted(run, event):
    run["event"] = event
    publishing.validate_run(
        run, expected_run_id="123", repository=REPOSITORY, source=SOURCE
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", 456),
        ("repository", dict(full_name="another/project")),
        ("head_repository", dict(full_name="someone/fortranread")),
        ("path", ".github/workflows/formatting.yml"),
        ("event", "pull_request"),
        ("event", "pull_request_target"),
        ("head_sha", "b" * 40),
        ("status", "in_progress"),
        ("conclusion", "failure"),
        ("conclusion", "cancelled"),
        ("conclusion", "skipped"),
        ("conclusion", None),
    ],
)
def test_unqualified_or_unrelated_run_is_rejected(run, field, value):
    run[field] = value
    with pytest.raises(ValueError):
        publishing.validate_run(
            run, expected_run_id="123", repository=REPOSITORY, source=SOURCE
        )


@pytest.mark.parametrize("value", ["", "0", "01", "-1", "1.0", "1/other", "１２３"])
def test_run_id_cannot_change_the_api_path(value):
    with pytest.raises(argparse.ArgumentTypeError):
        publishing.run_id(value)


@pytest.fixture
def environment(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", REPOSITORY)
    monkeypatch.setenv("GITHUB_REF", "refs/tags/v1.0.0")
    monkeypatch.setenv("GITHUB_TOKEN", "test-token-not-a-secret")
    monkeypatch.setattr(
        publishing.release.distribution,
        "project_metadata",
        lambda: ({"name": "fortranread"}, "1.0.0"),
    )
    monkeypatch.setattr(
        publishing.release,
        "source_identity",
        lambda version, *, require_tag: deepcopy(SOURCE),
    )


def test_preflight_queries_selected_run_and_preserves_provenance(
    environment, run, monkeypatch, tmp_path
):
    def request_run(request, *, timeout):
        assert request.full_url == (
            "https://api.github.com/repos/k-sriram/fortranread/actions/runs/123"
        )
        assert request.get_header("Authorization") == "Bearer test-token-not-a-secret"
        assert timeout == 30
        return io.BytesIO(json.dumps(run).encode())

    monkeypatch.setattr(publishing, "urlopen", request_run)
    output = tmp_path / "record/source-run.json"
    assert publishing.main(["--run-id", "123", "--output", str(output)]) == 0
    report = json.loads(output.read_text())
    assert report["status"] == "passed"
    assert report["source"] == SOURCE
    assert report["qualification_run_id"] == "123"
    assert "test-token" not in output.read_text()


@pytest.mark.parametrize("ref", ["refs/heads/main", "refs/tags/v2.0.0"])
def test_wrong_ref_fails_before_requesting_artifacts(
    environment, monkeypatch, tmp_path, ref
):
    monkeypatch.setenv("GITHUB_REF", ref)
    monkeypatch.setattr(
        publishing,
        "urlopen",
        lambda *args, **kwargs: pytest.fail("unexpected API call"),
    )
    output = tmp_path / "source-run.json"
    assert publishing.main(["--run-id", "123", "--output", str(output)]) == 1
    assert "select the release tag" in json.loads(output.read_text())["error"]


def test_api_failure_preserves_diagnostic_record(environment, monkeypatch, tmp_path):
    def failed_request(request, *, timeout):
        raise HTTPError(request.full_url, 404, "Not Found", {}, None)

    monkeypatch.setattr(publishing, "urlopen", failed_request)
    output = tmp_path / "source-run.json"
    assert publishing.main(["--run-id", "123", "--output", str(output)]) == 1
    report = json.loads(output.read_text())
    assert report["status"] == "failed" and "404" in report["error"]
    assert "test-token" not in output.read_text()
