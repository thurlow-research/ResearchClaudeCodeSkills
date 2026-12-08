"""zotero-merge-prep: library selection (--library NAME, overrides, no-env startup)."""

from __future__ import annotations

import sys

import pytest

from conftest import load_script

SCRIPT = "skills/zotero-merge-prep/scripts/merge_prep.py"


@pytest.fixture
def mp():
    # Importing must not need any Zotero environment (conftest clears it).
    return load_script(SCRIPT)


def run(mp, monkeypatch, *argv):
    """Run main() and return the URL of the first API request it makes."""
    seen = []

    def api(method, path, body=None, headers=None):
        seen.append(f"{mp.BASE}{path}")
        raise SystemExit(0)

    monkeypatch.setattr(mp, "api", api)
    monkeypatch.setattr(sys, "argv", ["merge_prep.py", *argv])
    with pytest.raises(SystemExit):
        mp.main()
    return seen[0] if seen else None


def test_import_and_help_without_env(mp, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["merge_prep.py", "--help"])
    with pytest.raises(SystemExit) as exc:
        mp.main()
    assert exc.value.code == 0
    assert "--library LIBRARY" in capsys.readouterr().out


def test_named_library_before_subcommand(mp, monkeypatch):
    monkeypatch.setenv("ZOTERO_SLR_LIBRARY_ID", "6505702")
    url = run(mp, monkeypatch, "--library", "SLR", "find", "Some title")
    assert url.startswith("https://api.zotero.org/groups/6505702/items?q=Some%20title")


def test_named_library_after_subcommand(mp, monkeypatch):
    monkeypatch.setenv("ZOTERO_USER_ID", "42")
    assert run(mp, monkeypatch, "prep", "--keys", "AAAAAAAA", "--library", "user") == \
        "https://api.zotero.org/users/42/items/AAAAAAAA"


def test_named_library_from_yaml_registry(mp, monkeypatch, isolated_env):
    (isolated_env / "libraries.yml").write_text("libraries:\n  SLR:\n    id: 6505702\n    type: group\n")
    assert run(mp, monkeypatch, "--library", "slr", "prep", "--keys", "K").startswith(
        "https://api.zotero.org/groups/6505702/")


def test_library_id_overrides_named(mp, monkeypatch):
    monkeypatch.setenv("ZOTERO_SLR_LIBRARY_ID", "6505702")
    assert run(mp, monkeypatch, "--library", "SLR", "--library-id", "777", "prep", "--keys", "K") == \
        "https://api.zotero.org/groups/777/items/K"


def test_legacy_env_default_still_works(mp, monkeypatch):
    monkeypatch.setenv("ZOTERO_LIBRARY_ID", "555")
    assert run(mp, monkeypatch, "prep", "--keys", "K") == "https://api.zotero.org/groups/555/items/K"
    monkeypatch.setenv("ZOTERO_LIBRARY_TYPE", "user")
    assert run(mp, monkeypatch, "prep", "--keys", "K") == "https://api.zotero.org/users/555/items/K"


def test_no_library_lists_configured_names(mp, monkeypatch):
    monkeypatch.setenv("ZOTERO_SLR_LIBRARY_ID", "6505702")
    monkeypatch.setattr(sys, "argv", ["merge_prep.py", "find", "x"])
    with pytest.raises(SystemExit) as exc:
        mp.main()
    assert str(exc.value) == ("error: no library selected. Pass --library NAME "
                              "(configured: SLR) or --library-id ID.")


def test_unknown_library_names_the_configured_ones(mp, monkeypatch):
    monkeypatch.setenv("ZOTERO_SLR_LIBRARY_ID", "6505702")
    monkeypatch.setattr(sys, "argv", ["merge_prep.py", "--library", "nope", "find", "x"])
    with pytest.raises(SystemExit) as exc:
        mp.main()
    assert "unknown library 'nope'. Configured: SLR." in str(exc.value)


def test_non_numeric_library_id_rejected(mp, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["merge_prep.py", "--library-id", "../x", "find", "x"])
    with pytest.raises(SystemExit) as exc:
        mp.main()
    assert str(exc.value) == "error: library id must be numeric, got '../x'"


def test_bad_env_library_type_rejected(mp, monkeypatch):
    monkeypatch.setenv("ZOTERO_LIBRARY_ID", "555")
    monkeypatch.setenv("ZOTERO_LIBRARY_TYPE", "team")
    monkeypatch.setattr(sys, "argv", ["merge_prep.py", "find", "x"])
    with pytest.raises(SystemExit) as exc:
        mp.main()
    assert str(exc.value) == "error: library type must be 'group' or 'user', got 'team'"


def test_zotero_py_located_via_env_and_missing(mp, monkeypatch, tmp_path):
    fake = tmp_path / "fake_zotero.py"
    fake.write_text("MARKER = 'fake'\n")
    monkeypatch.setenv("ZOTERO_PY", str(fake))
    assert mp._zotero_module().MARKER == "fake"
    monkeypatch.setenv("ZOTERO_PY", str(tmp_path / "absent.py"))
    monkeypatch.setattr(mp, "__file__", str(tmp_path / "a" / "b" / "merge_prep.py"))
    assert mp._zotero_module() is None


def test_library_name_without_zotero_skill(mp, monkeypatch):
    monkeypatch.setattr(mp, "_zotero_module", lambda: None)
    monkeypatch.setattr(sys, "argv", ["merge_prep.py", "--library", "SLR", "find", "x"])
    with pytest.raises(SystemExit) as exc:
        mp.main()
    assert str(exc.value) == ("error: --library needs the zotero skill's zotero.py (set ZOTERO_PY), "
                              "or pass --library-id")
    # --library-id needs no registry at all.
    assert run(mp, monkeypatch, "--library-id", "777", "prep", "--keys", "K") == \
        "https://api.zotero.org/groups/777/items/K"


def test_zotero_py_from_installed_skills(mp, monkeypatch, tmp_path, isolated_env):
    monkeypatch.setattr(mp, "__file__", str(tmp_path / "a" / "b" / "merge_prep.py"))
    installed = isolated_env / "home" / ".claude" / "skills" / "zotero" / "scripts" / "zotero.py"
    installed.parent.mkdir(parents=True)
    installed.write_text("MARKER = 'installed'\n")
    assert mp._zotero_module().MARKER == "installed"


def test_no_library_and_no_zotero_skill(mp, monkeypatch):
    monkeypatch.setattr(mp, "_zotero_module", lambda: None)
    monkeypatch.setattr(sys, "argv", ["merge_prep.py", "find", "x"])
    with pytest.raises(SystemExit) as exc:
        mp.main()
    assert str(exc.value) == ("error: no library selected. Pass --library NAME "
                              "(configured: none) or --library-id ID.")


def test_configure_sets_base_and_write_key(mp, monkeypatch, capsys):
    monkeypatch.setenv("ZOTERO_API_KEY_RO", "ro")
    monkeypatch.setenv("ZOTERO_API_KEY", "legacy")
    mp.configure("1", "user")
    assert (mp.BASE, mp.H) == ("https://api.zotero.org/users/1",
                               {"Zotero-API-Key": "legacy", "Zotero-API-Version": "3"})
    monkeypatch.setenv("ZOTERO_API_KEY_RW", "rw")
    mp.configure("2", "group")
    assert (mp.BASE, mp.H["Zotero-API-Key"]) == ("https://api.zotero.org/groups/2", "rw")
    monkeypatch.delenv("ZOTERO_API_KEY_RW")
    monkeypatch.delenv("ZOTERO_API_KEY")
    mp.configure("3", "group")
    assert mp.H["Zotero-API-Key"] == "ro"
    monkeypatch.delenv("ZOTERO_API_KEY_RO")
    mp.configure("4", "group")
    assert mp.H["Zotero-API-Key"] == ""


def test_main_reports_library_on_stderr(mp, monkeypatch, capsys):
    monkeypatch.setenv("ZOTERO_LIBRARY_ID", "555")
    run(mp, monkeypatch, "prep", "--keys", "K")
    out = capsys.readouterr()
    assert (out.out, out.err) == ("", "library: group 555\n")


def test_no_library_lists_every_configured_name(mp, monkeypatch):
    monkeypatch.setenv("ZOTERO_SLR_LIBRARY_ID", "6505702")
    monkeypatch.setenv("ZOTERO_USER_ID", "42")
    monkeypatch.setattr(sys, "argv", ["merge_prep.py", "find", "x"])
    with pytest.raises(SystemExit) as exc:
        mp.main()
    assert "(configured: SLR, user)" in str(exc.value)


def test_env_library_type_is_case_insensitive(mp, monkeypatch):
    monkeypatch.setenv("ZOTERO_LIBRARY_ID", "555")
    monkeypatch.setenv("ZOTERO_LIBRARY_TYPE", "User")
    assert run(mp, monkeypatch, "prep", "--keys", "K") == "https://api.zotero.org/users/555/items/K"


def _skill_tree(root, *skills):
    """root/<skill>/scripts/ for each skill; openalex gets an openalex.py."""
    for s in skills:
        (root / s / "scripts").mkdir(parents=True)
    if "openalex" in skills:
        (root / "openalex" / "scripts" / "openalex.py").write_text("")
    return root / "zotero-merge-prep" / "scripts" / "merge_prep.py"


def test_openalex_found_next_to_this_skill(mp):
    # In the repo (and any copied install), the sibling skill is used.
    from conftest import REPO
    assert mp._openalex_dir() == REPO / "skills" / "openalex" / "scripts"
    assert mp.HAVE_OA is True


def test_openalex_sibling_wins_over_claude_install(mp, isolated_env):
    here = _skill_tree(isolated_env / "codex", "zotero-merge-prep", "openalex")
    _skill_tree(isolated_env / "home" / ".claude" / "skills", "openalex")
    assert mp._openalex_dir(here) == isolated_env / "codex" / "openalex" / "scripts"


def test_openalex_falls_back_to_claude_install(mp, isolated_env):
    here = _skill_tree(isolated_env / "codex", "zotero-merge-prep")
    _skill_tree(isolated_env / "home" / ".claude" / "skills", "openalex")
    assert mp._openalex_dir(here) == isolated_env / "home" / ".claude" / "skills" / "openalex" / "scripts"


def test_openalex_dir_needs_the_script_not_just_the_folder(mp, isolated_env):
    here = _skill_tree(isolated_env / "codex", "zotero-merge-prep")
    (isolated_env / "codex" / "openalex" / "scripts").mkdir(parents=True)
    assert mp._openalex_dir(here) is None
