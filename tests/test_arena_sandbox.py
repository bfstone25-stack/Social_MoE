"""Safety invariants for execution of model-authored Arena submissions."""

from experiments.arena_mini import eng_tasks


def test_runner_fails_closed_when_namespace_sandbox_is_unavailable(monkeypatch):
    monkeypatch.setattr(eng_tasks, "_sandbox_command", lambda: None)
    passed, log = eng_tasks.run_tests("raise RuntimeError('must not execute')", "assert False")
    assert not passed
    assert log == "SANDBOX_UNAVAILABLE"


def test_root_sandbox_drops_to_nobody_and_isolates_network_and_mounts(monkeypatch):
    monkeypatch.setattr(eng_tasks.sys, "platform", "linux")
    monkeypatch.setattr(eng_tasks.os, "geteuid", lambda: 0)
    monkeypatch.setattr(
        eng_tasks.shutil,
        "which",
        lambda name: {"unshare": "/usr/bin/unshare", "runuser": "/usr/sbin/runuser"}.get(name),
    )
    command = eng_tasks._sandbox_command()
    assert command[:4] == ["runuser", "-u", "nobody", "--"]
    assert "--net" in command
    assert "--mount" in command
    shell = next(part for part in command if "mount --make-rprivate /" in part)
    assert "nosuid,nodev,noexec" in shell
