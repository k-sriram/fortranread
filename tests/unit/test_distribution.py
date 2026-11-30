"""Archive corruption and metadata changes must fail before installation."""

import base64
import csv
import hashlib
import io
import json
import tarfile
import zipfile

import pytest

from tools import check_distribution as distribution


@pytest.fixture
def project(tmp_path, monkeypatch):
    original = distribution.ROOT
    required = distribution.required_source_files()
    root = tmp_path / "source"
    for name in required:
        if name == "PKG-INFO":
            continue
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"# source fixture\n")
    for name in (
        "pyproject.toml",
        "MANIFEST.in",
        "LICENSE",
        "tests/fixtures/corpus/lapack/LICENSE",
        "src/fortranread/__init__.py",
    ):
        (root / name).write_bytes((original / name).read_bytes())
    monkeypatch.setattr(distribution, "ROOT", root)
    return root


def metadata():
    project, version = distribution.project_metadata()
    lines = [
        "Metadata-Version: 2.4",
        "Name: " + project["name"],
        "Version: " + version,
        "Requires-Python: " + project["requires-python"],
        "License-Expression: " + project["license"],
    ]
    lines.extend("Classifier: " + classifier for classifier in project["classifiers"])
    lines.extend(
        "Project-URL: " + label + ", " + url for label, url in project["urls"].items()
    )
    lines.extend("License-File: " + name for name in project["license-files"])
    for extra, requirements in project["optional-dependencies"].items():
        lines.append("Provides-Extra: " + extra)
        lines.extend(
            f'Requires-Dist: {requirement}; extra == "{extra}"'
            for requirement in requirements
        )
    return ("\n".join(lines) + "\n\nFixture\n").encode()


def wheel_payload():
    project, version = distribution.project_metadata()
    info = project["name"] + "-" + version + ".dist-info"
    files = distribution.runtime_files()
    files[info + "/METADATA"] = metadata()
    files[info + "/WHEEL"] = (
        b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    )
    files[info + "/licenses/LICENSE"] = (distribution.ROOT / "LICENSE").read_bytes()
    return files


def write_wheel(directory, files=None, *, record_mutation=None, compressed=True):
    directory.mkdir(parents=True, exist_ok=True)
    project, version = distribution.project_metadata()
    path = directory / f"{project['name']}-{version}-py3-none-any.whl"
    files = dict(wheel_payload() if files is None else files)
    record = project["name"] + "-" + version + ".dist-info/RECORD"
    rows = [
        [
            name,
            "sha256="
            + base64.urlsafe_b64encode(hashlib.sha256(content).digest())
            .decode()
            .rstrip("="),
            str(len(content)),
        ]
        for name, content in files.items()
    ]
    rows.append([record, "", ""])
    if record_mutation:
        record_mutation(rows)
    buffer = io.StringIO()
    csv.writer(buffer).writerows(rows)
    files[record] = buffer.getvalue().encode()
    with zipfile.ZipFile(
        path,
        "w",
        compression=zipfile.ZIP_DEFLATED if compressed else zipfile.ZIP_STORED,
    ) as package:
        for name, content in files.items():
            package.writestr(name, content)
    return path


def write_source(directory, *, missing=None, changed=None, extra=None):
    directory.mkdir(parents=True, exist_ok=True)
    project, version = distribution.project_metadata()
    prefix = project["name"] + "-" + version
    files = {
        name: (distribution.ROOT / name).read_bytes()
        for name in distribution.required_source_files()
        if name != "PKG-INFO"
    }
    files["PKG-INFO"] = metadata()
    if missing:
        del files[missing]
    if changed:
        files.update(changed)
    if extra:
        files.update(extra)
    path = directory / (prefix + ".tar.gz")
    with tarfile.open(path, "w:gz") as package:
        for name, content in files.items():
            info = tarfile.TarInfo(prefix + "/" + name)
            info.size = len(content)
            package.addfile(info, io.BytesIO(content))
    return path


def test_complete_archives_and_member_comparison(project, tmp_path):
    original, rebuilt = tmp_path / "original", tmp_path / "rebuilt"
    one = write_wheel(original)
    write_source(original)
    two = write_wheel(rebuilt, compressed=False)
    write_source(rebuilt)
    result = distribution.inspect_distribution(original)
    assert result["runtime_dependencies"] == [] and result["runtime_checked"] is False
    assert result["wheel_inspection"]["metadata"]["license_expression"] == "MIT"
    assert set(result["source_inspection"]["licenses"]) == {
        "LICENSE",
        "tests/fixtures/corpus/lapack/LICENSE",
    }
    assert one.read_bytes() != two.read_bytes()
    assert distribution.compare_distributions(original, rebuilt)["status"] == "passed"


@pytest.mark.parametrize(
    "name",
    [
        "fortranread/_real.py",
        "fortranread/py.typed",
        "fortranread/data/profiles/gfortran-15.1.0-x86_64-linux-gnu.json",
        "fortranread/data/supplements/gnu-15.1.0-mingw32-v1-complex.json",
    ],
)
def test_missing_runtime_resources_fail(project, tmp_path, name):
    files = wheel_payload()
    del files[name]
    with pytest.raises(ValueError, match="wheel resource missing"):
        distribution.inspect_wheel(write_wheel(tmp_path / "dist", files))


def test_changed_runtime_resource_fails_even_with_valid_record(project, tmp_path):
    files = wheel_payload()
    files["fortranread/_real.py"] += b"# changed\n"
    with pytest.raises(ValueError, match="content differs"):
        distribution.inspect_wheel(write_wheel(tmp_path / "dist", files))


@pytest.mark.parametrize(
    "name", ["tests/helper.py", "tools/probe.py", "fortranread/native.dll"]
)
def test_extra_runtime_or_development_files_fail(project, tmp_path, name):
    files = wheel_payload()
    files[name] = b"unexpected"
    with pytest.raises(ValueError, match="unexpected wheel files"):
        distribution.inspect_wheel(write_wheel(tmp_path / "dist", files))


@pytest.mark.parametrize("change", ["missing", "changed"])
def test_project_license_is_required_and_exact(project, tmp_path, change):
    files = wheel_payload()
    name = next(name for name in files if name.endswith("/licenses/LICENSE"))
    if change == "missing":
        del files[name]
    else:
        files[name] = b"different license"
    with pytest.raises(ValueError, match="license missing or changed"):
        distribution.inspect_wheel(write_wheel(tmp_path / "dist", files))


@pytest.mark.parametrize(
    "requirement",
    [
        "numpy",
        'numpy; python_version >= "3.11"',
        'numpy; extra == "dev" or python_version >= "3.11"',
    ],
)
def test_runtime_requirements_cannot_hide_behind_markers(
    project, tmp_path, requirement
):
    files = wheel_payload()
    name = next(name for name in files if name.endswith("/METADATA"))
    files[name] = files[name].replace(
        b"\n\n", ("\nRequires-Dist: " + requirement + "\n\n").encode(), 1
    )
    with pytest.raises(ValueError, match="unexpected runtime dependency"):
        distribution.inspect_wheel(write_wheel(tmp_path / "dist", files))


@pytest.mark.parametrize(
    "field,value",
    [
        ("License-Expression", "Apache-2.0"),
        ("Name", "other"),
        ("Version", "99.0"),
        ("Requires-Python", ">=3.15"),
    ],
)
def test_metadata_matches_the_project(project, tmp_path, field, value):
    files = wheel_payload()
    name = next(name for name in files if name.endswith("/METADATA"))
    lines = files[name].decode().splitlines()
    files[name] = "\n".join(
        field + ": " + value if line.startswith(field + ":") else line for line in lines
    ).encode()
    with pytest.raises(ValueError, match="distribution metadata"):
        distribution.inspect_wheel(write_wheel(tmp_path / "dist", files))


@pytest.mark.parametrize(
    "field,change",
    [
        ("Classifier", "missing"),
        ("Classifier", "changed"),
        ("Classifier", "duplicate"),
        ("Project-URL", "missing"),
        ("Project-URL", "changed"),
        ("Project-URL", "duplicate"),
    ],
)
def test_classifiers_and_urls_survive_distribution_builds(
    project, tmp_path, field, change
):
    files = wheel_payload()
    name = next(name for name in files if name.endswith("/METADATA"))
    lines = files[name].decode().splitlines()
    index = next(
        index for index, line in enumerate(lines) if line.startswith(field + ":")
    )
    if change == "missing":
        lines.pop(index)
    elif change == "changed":
        lines[index] = field + ": incorrect"
    else:
        lines.insert(index, lines[index])
    files[name] = "\n".join(lines).encode()
    with pytest.raises(ValueError, match="classifiers|project URLs"):
        distribution.inspect_wheel(write_wheel(tmp_path / "dist", files))


@pytest.mark.parametrize("mode", ["hash", "size", "missing", "duplicate"])
def test_record_hashes_sizes_and_coverage_are_verified(project, tmp_path, mode):
    def damage(rows):
        if mode == "hash":
            rows[0][1] = "sha256=incorrect"
        elif mode == "size":
            rows[0][2] = "999999"
        elif mode == "missing":
            rows.pop(0)
        else:
            rows.append(rows[0])

    with pytest.raises(ValueError, match="RECORD"):
        distribution.inspect_wheel(
            write_wheel(tmp_path / "dist", record_mutation=damage)
        )


@pytest.mark.parametrize(
    "name",
    [
        "LICENSE",
        "tests/fixtures/corpus/lapack/LICENSE",
        "PKG-INFO",
        "CHANGELOG.md",
        "docs/release-policy.md",
        "docs/migration.md",
        "src/fortranread/py.typed",
        "src/fortranread/_real.py",
    ],
)
def test_source_requires_licenses_metadata_and_runtime_resources(
    project, tmp_path, name
):
    with pytest.raises(ValueError, match="source archive resource missing"):
        distribution.inspect_source(write_source(tmp_path / "dist", missing=name))


@pytest.mark.parametrize("name", ["LICENSE", "tests/fixtures/corpus/lapack/LICENSE"])
def test_source_license_contents_are_preserved(project, tmp_path, name):
    with pytest.raises(ValueError, match="source license missing or changed"):
        distribution.inspect_source(
            write_source(tmp_path / "dist", changed={name: b"different license"})
        )


@pytest.mark.parametrize("name", ["pyproject.toml", "tools/check_typing.py"])
def test_source_build_configuration_and_helpers_are_preserved(project, tmp_path, name):
    with pytest.raises(ValueError, match="differs"):
        distribution.inspect_source(
            write_source(tmp_path / "dist", changed={name: b"changed"})
        )


def test_source_rejects_environment_leaks(project, tmp_path):
    with pytest.raises(ValueError, match="environment or cache"):
        distribution.inspect_source(
            write_source(tmp_path / "dist", extra={".venv/local": b"leak"})
        )


def test_archive_rejects_duplicate_members(project, tmp_path):
    path = write_wheel(tmp_path / "dist")
    with zipfile.ZipFile(path, "a") as package, pytest.warns(UserWarning):
        package.writestr("fortranread/__init__.py", b"duplicate")
    with pytest.raises(ValueError, match="duplicate archive member"):
        distribution.inspect_wheel(path)


def test_rebuilt_metadata_changes_fail_member_comparison(project, tmp_path):
    original, rebuilt = tmp_path / "original", tmp_path / "rebuilt"
    write_wheel(original)
    write_source(original)
    files = wheel_payload()
    name = next(name for name in files if name.endswith("/WHEEL"))
    files[name] += b"Generator: different\n"
    write_wheel(rebuilt, files)
    write_source(rebuilt)
    with pytest.raises(ValueError, match="rebuilt wheel differs"):
        distribution.compare_distributions(original, rebuilt)


def test_failed_inspection_retains_a_report(project, tmp_path):
    report = tmp_path / "reports/inspection.json"
    assert (
        distribution.main(
            [
                "--dist-dir",
                str(tmp_path / "absent"),
                "--inspect-only",
                "--report",
                str(report),
            ]
        )
        == 1
    )
    result = json.loads(report.read_text(encoding="utf-8"))
    assert result["status"] == "failed" and "one wheel" in result["error"]
