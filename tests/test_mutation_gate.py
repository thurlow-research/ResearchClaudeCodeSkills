"""scripts/mutation_gate.py: targeting changed functions, and the safety net for it."""

from __future__ import annotations

import sys

import pytest

from conftest import load_script

SOURCE = '''import os

CONST = 1


def alpha():
    return 1


def beta(x):
    y = x + 1
    return y


class Box:
    def get(self):
        return 2

    async def put(self, v):
        return v
'''


@pytest.fixture
def gate(tmp_path, monkeypatch):
    module = load_script("scripts/mutation_gate.py")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mod.py").write_text(SOURCE)
    monkeypatch.setattr(module, "REPO", tmp_path)
    return module


@pytest.mark.parametrize("changed,expected", [
    (set(), []),
    ({1, 3}, []),                                  # imports and constants carry no mutants
    ({6}, ["x_alpha"]),                            # the def line itself
    ({7, 12}, ["x_alpha", "x_beta"]),              # body lines, two functions
    ({13}, []),                                    # blank line between functions
    ({16, 20}, ["xǁBoxǁget", "xǁBoxǁput"]),        # methods, sync and async
])
def test_changed_functions(gate, changed, expected):
    assert gate.changed_functions(SOURCE, changed) == expected


def test_targets_skip_unchanged_files_and_excluded_functions(gate, monkeypatch):
    changes = {"pkg/mod.py": {7, 11, 17}, "pkg/other.py": set()}
    monkeypatch.setattr(gate, "changed_lines", lambda base, rel: changes[rel])
    config = {"source_paths": ["pkg/mod.py", "pkg/other.py"], "exclude_functions": ["beta"]}
    assert gate.targets("origin/main", config) == [
        "pkg.mod.x_alpha__mutmut_*",
        "pkg.mod.xǁBoxǁget__mutmut_*",
    ]


def test_list_targets_prints_one_per_line(gate, monkeypatch, capsys):
    monkeypatch.setattr(gate, "load_config", lambda: {"source_paths": ["pkg/mod.py"]})
    monkeypatch.setattr(gate, "changed_lines", lambda base, rel: {11})
    monkeypatch.setattr(gate, "mutant_statuses", lambda: pytest.fail("--list-targets must not read results"))
    monkeypatch.setattr(sys, "argv", ["mutation_gate.py", "--base", "origin/x", "--list-targets"])
    assert gate.main() == 0
    assert capsys.readouterr().out == "pkg.mod.x_beta__mutmut_*\n"


def run_gate(gate, monkeypatch, capsys, statuses, changed=frozenset({11})):
    monkeypatch.setattr(gate, "load_config", lambda: {"source_paths": ["pkg/mod.py"]})
    monkeypatch.setattr(gate, "changed_lines", lambda base, rel: set(changed))
    monkeypatch.setattr(gate, "mutant_lines", lambda rel: {
        "x_beta__mutmut_1": ("x_beta", {11}),
        "x_beta__mutmut_2": ("x_beta", {11}),
        "x_alpha__mutmut_1": ("x_alpha", {7}),
    })
    monkeypatch.setattr(gate, "mutant_statuses", lambda: statuses)
    monkeypatch.setattr(sys, "argv", ["mutation_gate.py", "--fail-under", "50"])
    code = gate.main()
    return code, capsys.readouterr().out


def test_gate_scores_only_changed_lines(gate, monkeypatch, capsys):
    # alpha's mutant is unchanged code and never ran: ignored, not a failure.
    code, out = run_gate(gate, monkeypatch, capsys, {
        "pkg.mod.x_beta__mutmut_1": "killed", "pkg.mod.x_beta__mutmut_2": "survived"})
    assert code == 0
    assert out.splitlines()[0] == "mutation gate: 1/2 mutants on changed lines killed (50.0%, need 50.0%)"


def test_gate_fails_when_a_changed_line_mutant_never_ran(gate, monkeypatch, capsys):
    code, out = run_gate(gate, monkeypatch, capsys, {"pkg.mod.x_beta__mutmut_1": "killed"})
    assert code == 1
    assert out == ("mutation gate: 1 mutant(s) on changed lines were never run (was mutmut given "
                   "every --list-targets pattern?), e.g. pkg.mod.x_beta__mutmut_2\n")


def test_gate_with_only_module_level_changes_needs_no_mutmut_run(gate, monkeypatch, capsys):
    monkeypatch.setattr(gate, "mutant_statuses", lambda: pytest.fail("no mutmut results should be read"))
    monkeypatch.setattr(gate, "mutant_lines", lambda rel: pytest.fail("no mutants copy should be read"))
    monkeypatch.setattr(gate, "load_config", lambda: {"source_paths": ["pkg/mod.py"]})
    monkeypatch.setattr(gate, "changed_lines", lambda base, rel: {1, 3})
    monkeypatch.setattr(sys, "argv", ["mutation_gate.py"])
    assert gate.main() == 0
    assert capsys.readouterr().out == "mutation gate: no mutants on changed lines\n"
