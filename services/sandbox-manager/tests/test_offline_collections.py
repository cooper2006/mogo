from app.offline_collections import cache_files, description, record_plugin


def test_cache_files_exclude_locks_partial_and_logs(tmp_path):
    (tmp_path / "pip").mkdir()
    (tmp_path / "pip" / "cached.whl").write_bytes(b"wheel")
    (tmp_path / "npm" / "_logs").mkdir(parents=True)
    (tmp_path / "npm" / "_logs" / "debug.log").write_text("npm error", encoding="utf-8")
    (tmp_path / "npm" / "lock").write_text("", encoding="utf-8")
    (tmp_path / "apt-archives" / "partial").mkdir(parents=True)
    (tmp_path / "apt-archives" / "partial" / "half.deb").write_bytes(b"partial")
    (tmp_path / "apt-archives" / "hello.deb").write_bytes(b"deb")
    assert cache_files(tmp_path) == ["apt-archives/hello.deb", "pip/cached.whl"]


def test_declared_python_ranges_are_preserved_without_accepting_remote_sources(tmp_path):
    (tmp_path / "requirements.txt").write_text(
        "pillow>=10.0.0\nimageio==2.31.0\nunsafe @ https://example.test/pkg.whl\n",
        encoding="utf-8",
    )
    assert description(tmp_path)["pip"] == ["pillow>=10.0.0", "imageio==2.31.0"]


def test_plugin_collection_records_source_dsh_version(tmp_path):
    row = record_plugin(tmp_path, name="example-plugin", version="1.2.3",
                        dsh_version="0.2.1-alpha.1")
    assert row["name"] == "example-plugin"
    assert row["version"] == "1.2.3"
    assert row["dshVersion"] == "0.2.1-alpha.1"
