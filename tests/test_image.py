"""The tool image: its definition, tag, lock file, build, and the tools and doctor commands."""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

import pytest
from fake_engine import install

from techwright import tools_cli
from techwright.app import main
from techwright.errors import ConversionError, EnvironmentProblem, ToolTimeout
from techwright.runtime import Runtime, image

REAL = image.IMAGE_DIR


@pytest.fixture
def definition(tmp_path, monkeypatch) -> Path:
    """A private copy of the image definition, so tests can change it."""
    copy = tmp_path / "definition"
    shutil.copytree(REAL, copy)
    monkeypatch.setattr(image, "IMAGE_DIR", copy)
    monkeypatch.setattr(image, "LOCK_FILE", copy / "tools.lock")
    lock = copy / "tools.lock"  # the shipped file has its checksums, so the tests start from an unrecorded one
    lock.write_text(re.sub(r" [0-9a-f]{64}$", " -", lock.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")
    return copy


def record_checksums(definition: Path) -> None:
    lock = definition / "tools.lock"
    lock.write_text(re.sub(r" -$", " " + "a" * 64, lock.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")


@pytest.fixture
def engine(tmp_path, monkeypatch):
    return install(tmp_path, monkeypatch)


def runtime_for(engine, ref: str = "techwright-tools:test") -> Runtime:
    return Runtime(ref, docker=engine.docker, platform_name="linux")


# --- the definition itself ---------------------------------------------------------------------


def test_the_dockerfile_copies_only_files_that_exist_and_pins_its_base():
    text = (REAL / "Dockerfile").read_text(encoding="utf-8")
    from_line = next(line for line in text.splitlines() if line.startswith("FROM "))
    assert ":" in from_line and "latest" not in from_line
    for line in text.splitlines():
        if line.startswith("COPY "):
            sources = line.split()[1:-1]
            for source in sources:
                assert (REAL / source.rstrip("/")).exists(), f"COPY of missing {source}"


def test_every_tool_the_dockerfile_fetches_is_in_the_lock_file():
    text = (REAL / "Dockerfile").read_text(encoding="utf-8")
    fetched = set(re.findall(r"fetch\.sh ([\w-]+) ", text))
    assert fetched == {entry.name for entry in image.read_lock(REAL / "tools.lock")}


def test_the_node_and_python_pins_are_exact():
    for line in (REAL / "requirements.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            assert "==" in line or "@ git+" in line, line
    import json

    package = json.loads((REAL / "package.json").read_text(encoding="utf-8"))
    for name, version in {**package["dependencies"], **package.get("overrides", {})}.items():
        assert re.fullmatch(r"\d+\.\d+\.\d+", version), f"{name} {version}"


def test_the_node_lock_file_matches_package_json():
    # The Dockerfile runs npm ci, which stops when package-lock.json does not match package.json: after a change
    # to package.json, run `npm install --package-lock-only --ignore-scripts` beside it.
    import json

    package = json.loads((REAL / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((REAL / "package-lock.json").read_text(encoding="utf-8"))
    assert lock["lockfileVersion"] == 3
    assert lock["packages"][""]["dependencies"] == package["dependencies"]
    for name, version in package["dependencies"].items():
        assert lock["packages"][f"node_modules/{name}"]["version"] == version, name
    for name, version in package.get("overrides", {}).items():
        assert lock["packages"][f"node_modules/{name}"]["version"] == version, name


def test_the_image_has_mermaid_cli_12_and_the_puppeteer_it_needs():
    import json

    package = json.loads((REAL / "package.json").read_text(encoding="utf-8"))
    assert package["dependencies"]["@mermaid-js/mermaid-cli"].startswith("12.")
    assert package["dependencies"]["puppeteer"].startswith("25.")
    assert package["overrides"]["mermaid"].startswith("12.")
    node = next(entry for entry in image.read_lock(REAL / "tools.lock") if entry.name == "node")
    assert tuple(int(part) for part in node.version.split(".")) >= (22, 13, 0)  # mermaid-cli 12 needs 22.13


# --- the tag -------------------------------------------------------------------------------------


def test_the_tag_comes_from_the_content(definition):
    first = image.image_ref()
    assert re.fullmatch(r"techwright-tools:[0-9a-f]{12}", first)
    assert image.image_ref() == first
    (definition / "requirements.txt").write_text("Pillow==1.0\n", encoding="utf-8")
    assert image.image_ref() != first


def test_the_tag_is_the_same_after_a_windows_checkout(definition):
    first = image.content_hash()
    path = definition / "fetch.sh"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert image.content_hash() == first


def test_the_tag_is_the_same_on_every_system(tmp_path, monkeypatch):
    """Names are hashed in the order of their text, capitals first, as Linux sorts them. Windows sorts
    paths without case, which once gave the same folder a different tag there than on Linux."""
    folder = tmp_path / "definition"
    (folder / "sub").mkdir(parents=True)
    files = {"Dockerfile": b"FROM x\n", "asyncapi.js": b"a\n", "Zeta.txt": b"z\n", "sub/b.txt": b"b\n"}
    for name, data in files.items():
        (folder / name).write_bytes(data)
    monkeypatch.setattr(image, "IMAGE_DIR", folder)
    expected = hashlib.sha256()
    for name in ["Dockerfile", "Zeta.txt", "asyncapi.js", "sub/b.txt"]:
        expected.update(name.encode("utf-8") + b"\0" + files[name] + b"\0")
    assert image.content_hash() == expected.hexdigest()[:12]


# --- tools.lock ----------------------------------------------------------------------------------


def test_the_shipped_lock_file_lists_the_tools_with_their_checksums():
    entries = image.read_lock(REAL / "tools.lock")
    names = ["pandoc", "plantuml", "ditaa", "vale", "structurizr-cli", "node", "bpmn-text", "arch-text"]
    assert [e.name for e in entries] == names
    assert all(e.recorded and re.fullmatch(r"[0-9a-f]{64}", e.sha256) for e in entries)
    assert next(e for e in entries if e.name == "pandoc").version == "3.8.2.1"


def test_a_malformed_lock_line_names_its_place(tmp_path):
    path = tmp_path / "tools.lock"
    path.write_text("pandoc 3.8.2.1\n", encoding="utf-8")
    with pytest.raises(ConversionError, match=r"tools.lock:1: expected"):
        image.read_lock(path)


def test_lock_records_checksums_and_refuses_a_changed_file(tmp_path):
    source = tmp_path / "tool.bin"
    source.write_bytes(b"first")
    lock = tmp_path / "tools.lock"
    lock.write_text(f"# header\ntool 1.0 {source.as_uri()} -\n", encoding="utf-8")
    assert image.lock(lock) == ["tool"]
    recorded = image.read_lock(lock)[0].sha256
    assert len(recorded) == 64 and lock.read_text(encoding="utf-8").startswith("# header")
    assert image.lock(lock) == []
    source.write_bytes(b"changed")
    with pytest.raises(ConversionError, match="no longer the one|tools.lock records"):
        image.lock(lock)
    assert image.read_lock(lock)[0].sha256 == recorded


# --- building ------------------------------------------------------------------------------------


def test_a_build_is_refused_until_every_checksum_is_recorded(definition, engine):
    with pytest.raises(EnvironmentProblem, match="techwright tools lock"):
        image.build(runtime_for(engine))
    assert engine.docker_calls() == []


def test_a_build_runs_docker_build_on_a_copy_of_the_definition(definition, engine, monkeypatch):
    record_checksums(definition)
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:3128")
    image.build(runtime_for(engine, "techwright-tools:abc"))
    (call,) = [c for c in engine.docker_calls() if c[0] == "build"]
    assert call[call.index("--tag") + 1] == "techwright-tools:abc"
    assert call[call.index("--file") + 1].endswith("/Dockerfile")
    assert "HTTPS_PROXY=http://proxy.example:3128" in call
    (record,) = engine.builds()
    assert {"Dockerfile", "tools.lock", "fetch.sh", "extra-ca"} <= set(record["files"]) and not record["ca"]


def test_the_build_context_has_unix_line_endings(definition, engine):
    record_checksums(definition)
    script = definition / "fetch.sh"
    script.write_bytes(script.read_bytes().replace(b"\n", b"\r\n"))
    seen = []

    # the fake engine records the context listing only, so check the copy through the runtime call
    from techwright.runtime import engine as engine_module

    real = engine_module.Runtime.engine

    def spying(self, args, **kwargs):
        if args[0] == "build":
            context = Path(args[-1])
            seen.append((context / "fetch.sh").read_bytes())
        return real(self, args, **kwargs)

    image_runtime = runtime_for(engine)
    engine_module.Runtime.engine = spying
    try:
        image.build(image_runtime)
    finally:
        engine_module.Runtime.engine = real
    assert seen and b"\r\n" not in seen[0]


def test_a_certificate_is_added_to_the_build_context(definition, engine, tmp_path):
    record_checksums(definition)
    cert = tmp_path / "corp.crt"
    cert.write_text("-----BEGIN CERTIFICATE-----\n", encoding="utf-8")
    image.build(runtime_for(engine), ca_file=cert)
    assert engine.builds()[0]["ca"] is True
    assert not (definition / "extra-ca" / "extra-ca.crt").exists()


def test_ensure_builds_a_missing_image_and_skips_an_existing_one(definition, engine):
    record_checksums(definition)
    runtime = runtime_for(engine, "techwright-tools:new")
    image.ensure(runtime)
    assert len(engine.builds()) == 1
    image.ensure(runtime)
    assert len(engine.builds()) == 1


def test_ensure_with_no_build_says_what_to_run(definition, engine):
    with pytest.raises(EnvironmentProblem, match="techwright tools build"):
        image.ensure(runtime_for(engine, "techwright-tools:new"), allow_build=False)
    assert engine.builds() == []


def test_the_first_check_waits_for_a_slow_start_then_says_docker_is_not_answering(engine, monkeypatch):
    runtime = runtime_for(engine)
    timeouts = []

    def slow(args, *, timeout=60, **kwargs):
        timeouts.append(timeout)
        raise ToolTimeout("docker " + args[0], timeout)

    monkeypatch.setattr(runtime, "engine", slow)
    with pytest.raises(EnvironmentProblem, match="Docker did not answer within 300 seconds"):
        image.ensure(runtime)
    assert timeouts == [image.STARTUP_TIMEOUT]


def test_a_failed_build_shows_the_builders_output(definition, engine):
    record_checksums(definition)
    engine.configure(build_exit=1, build_error="apt exploded")
    with pytest.raises(ConversionError, match="apt exploded"):
        image.build(runtime_for(engine))


def test_prune_removes_every_tag_but_the_current_one(engine):
    engine.configure(
        images=[
            "techwright-tools:old1",
            "techwright-tools:cur",
            "techwright-tools:old2",
            "py-doc-tools:old3",
            "other:1",
        ]
    )
    assert image.prune(runtime_for(engine, "techwright-tools:cur")) == [
        "py-doc-tools:old3",
        "techwright-tools:old1",
        "techwright-tools:old2",
    ]
    removed = [c[-1] for c in engine.docker_calls() if c[:2] == ["image", "rm"]]
    assert removed == ["py-doc-tools:old3", "techwright-tools:old1", "techwright-tools:old2"]


# --- commands ------------------------------------------------------------------------------------


@pytest.fixture
def cli(engine, monkeypatch):
    monkeypatch.setattr(tools_cli, "make_runtime", lambda settings: runtime_for(engine, "tools:test"))
    return engine


def test_tools_status_reports_versions_from_inside_the_image(cli, definition, capsys):
    cli.configure(images=["tools:test"], stdout="v1.2.3\n")
    assert main(["tools", "status"]) == 0
    out = capsys.readouterr().out
    assert "tools:test  built" in out and "pandoc   v1.2.3" in out and "lock" in out


def test_tools_status_for_an_unbuilt_image_stops_after_the_tag(cli, capsys):
    cli.configure(images=[])
    assert main(["tools", "status"]) == 0
    assert "not built" in capsys.readouterr().out
    assert cli.runs() == []


def test_a_stopped_engine_gives_exit_status_2(cli, capsys):
    cli.configure(daemon=False)
    assert main(["tools", "status"]) == 2
    assert "not running" in capsys.readouterr().err


# --- build progress ------------------------------------------------------------------------------


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_the_build_progress_names_each_step_once(caplog):
    clock = Clock()
    progress = image.BuildProgress(clock)
    with caplog.at_level("INFO", logger="techwright.runtime.image"):
        for line in (
            "#1 [internal] load build definition from Dockerfile",
            "#5 [ 2/14] RUN apt-get update && apt-get install -y curl",
            "#5 0.5 Get:1 http://archive.ubuntu.com/ubuntu noble InRelease",
            "#5 DONE 41.2s",
            "#6 [stage-1 10/14] COPY fetch.sh /tmp/build/",
            "Step 3/14 : RUN echo classic",
        ):
            progress(line)
    messages = [r.getMessage() for r in caplog.records]
    assert messages[0].startswith("[2/14] RUN apt-get update") and messages[1].startswith("[10/14] COPY fetch.sh")
    assert messages[2].startswith("[3/14] RUN echo classic") and len(messages) == 3


def test_a_long_step_gets_a_note_every_minute(caplog):
    clock = Clock()
    progress = image.BuildProgress(clock)
    progress("#5 [ 2/14] RUN apt-get update")
    with caplog.at_level("INFO", logger="techwright.runtime.image"):
        clock.now = 30
        progress("#5 0.5 downloading")
        clock.now = 95
        progress("#5 1.5 downloading")
        clock.now = 100
        progress("#5 1.6 downloading")
    notes = [r.getMessage() for r in caplog.records]
    assert notes == ["Still building, now on step 2 of 14 (1 min 35 s elapsed)"]


def test_a_build_passes_plain_progress_and_reports_the_steps(definition, engine, caplog):
    record_checksums(definition)
    with caplog.at_level("INFO", logger="techwright.runtime.image"):
        image.build(runtime_for(engine))
    (call,) = [c for c in engine.docker_calls() if c[0] == "build"]
    assert "--progress=plain" in call
    assert any(r.getMessage().startswith("Built ") and " in " in r.getMessage() for r in caplog.records)


# --- the registry: pulled before building, pushed by CI ------------------------------------------------------


def test_a_missing_image_is_pulled_from_the_registry_instead_of_built(definition, engine, monkeypatch):
    monkeypatch.delenv(image.REGISTRY_VARIABLE, raising=False)
    record_checksums(definition)
    engine.configure(registry=["ghcr.io/example/techwright-tools:new"])
    runtime = runtime_for(engine, "techwright-tools:new")
    image.ensure(runtime, where="ghcr.io/example")
    assert engine.builds() == []
    assert ["tag", "ghcr.io/example/techwright-tools:new", "techwright-tools:new"] in engine.docker_calls()
    assert image.exists(runtime)


def test_an_image_the_registry_does_not_have_is_built(definition, engine):
    record_checksums(definition)
    image.ensure(runtime_for(engine, "techwright-tools:new"), where="ghcr.io/example")
    assert len(engine.builds()) == 1


def test_the_registry_comes_from_the_environment_then_the_setting_and_none_turns_it_off(monkeypatch):
    monkeypatch.delenv(image.REGISTRY_VARIABLE, raising=False)
    assert image.registry() == image.REGISTRY
    assert image.registry("registry.example.com/team/") == "registry.example.com/team"
    assert image.registry("none") is None
    monkeypatch.setenv(image.REGISTRY_VARIABLE, "off")
    assert image.registry("registry.example.com") is None
    monkeypatch.setenv(image.REGISTRY_VARIABLE, "ghcr.io/other")
    assert image.registry(None) == "ghcr.io/other"


def test_push_tags_the_image_by_hash_and_by_each_extra_tag(engine):
    runtime = runtime_for(engine, "tools:test")
    pushed = image.push(runtime, "tools:test", "ghcr.io/example", ["v0.2.0", "v0"])
    assert pushed == ["ghcr.io/example/tools:test", "ghcr.io/example/tools:v0.2.0", "ghcr.io/example/tools:v0"]
    assert all(["push", "--quiet", name] in engine.docker_calls() for name in pushed)


def test_the_runtime_setting_names_the_registry(tmp_path):
    from techwright.config import ConfigError, parse_config

    assert parse_config({"runtime": {"image": "none"}}, tmp_path).runtime.image == "none"
    with pytest.raises(ConfigError, match="runtime"):
        parse_config({"runtime": {"registry": "x"}}, tmp_path)
