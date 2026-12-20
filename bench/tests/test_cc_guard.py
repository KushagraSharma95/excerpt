"""Preflight checks: version, subscription login, environment and directories (excerptbench.cc.guard)."""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import asdict

import pytest

from test_cc_support import IDENTIFIERS, EMAIL, ORG_ID, ORG_NAME, make_config

from excerptbench.cc import command, guard
from excerptbench.cc.guard import AuthInfo, GuardError, NotSubscription
from excerptbench.cc.spec import INSTRUCTION_VARIANTS

SUBSCRIPTION = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "email": EMAIL,
                "orgId": ORG_ID, "orgName": ORG_NAME, "subscriptionType": "pro",
                "configDirectory": "/home/someone/.claude", "loginExpiresAt": "2027-01-01T00:00:00Z"}


def runner_of(stdout: str, code: int = 0, raises: Exception = None):
    """A stand-in for subprocess.run that records its call and returns the given output."""
    calls = []

    def run(argv, **kw):
        calls.append((argv, kw))
        if raises is not None:
            raise raises
        return subprocess.CompletedProcess(argv, code, stdout, "")

    run.calls = calls
    return run


def auth(tmp_path, data, code=0) -> AuthInfo:
    text = data if isinstance(data, str) else json.dumps(data)
    return guard.read_auth(make_config(tmp_path), {"HOME": "/h"}, runner_of(text, code))


def test_subscription_is_accepted(tmp_path):
    info = auth(tmp_path, SUBSCRIPTION)
    assert info == AuthInfo(True, "claude.ai", "firstParty", "pro", None)
    guard.require_subscription(info)
    assert not any(x in repr(info) for x in IDENTIFIERS)


def test_read_auth_runs_the_status_command_in_the_clean_environment(tmp_path):
    cfg = make_config(tmp_path)
    run = runner_of(json.dumps(SUBSCRIPTION))
    guard.read_auth(cfg, {"HOME": "/h"}, run)
    argv, kw = run.calls[0]
    assert argv == list(cfg.claude_cmd) + ["auth", "status"]
    assert kw["env"] == {"HOME": "/h"} and kw["cwd"] == cfg.session_cwd and kw["timeout"] == 30
    assert kw["stdin"] == subprocess.DEVNULL


def test_missing_provider_is_accepted(tmp_path):
    data = {k: v for k, v in SUBSCRIPTION.items() if k != "apiProvider"}
    guard.require_subscription(auth(tmp_path, data))


@pytest.mark.parametrize("change, code, words", [
    ({"authMethod": "none"}, 0, "'none'"),
    ({"authMethod": "api_key"}, 0, "'api_key'"),
    ({"authMethod": "oauth_token"}, 0, "'oauth_token'"),
    ({"authMethod": "third_party"}, 0, "'third_party'"),
    ({"authMethod": "api_key_helper"}, 0, "'api_key_helper'"),
    ({"authMethod": EMAIL}, 0, "an unknown method"),
    ({"authMethod": None}, 0, "an unknown method"),
    ({"loggedIn": False}, 1, "not logged in"),
    ({"loggedIn": False}, 0, "not logged in"),
    ({}, 1, "not logged in"),
    ({"loggedIn": "yes"}, 0, "not logged in"),
    ({"subscriptionType": None}, 0, "could not be confirmed"),
    ({"subscriptionType": 3}, 0, "could not be confirmed"),
    ({"subscriptionType": "none"}, 0, "no subscription plan"),
    ({"subscriptionType": ""}, 0, "no subscription plan"),
    ({"apiProvider": "bedrock"}, 0, "not the vendor's own"),
    ({"apiProvider": 1}, 0, "not the vendor's own"),
])
def test_each_refusal(tmp_path, change, code, words):
    data = {k: v for k, v in dict(SUBSCRIPTION, **change).items() if v is not None}
    with pytest.raises(NotSubscription) as e:
        guard.require_subscription(auth(tmp_path, data, code))
    message = str(e.value)
    assert words in message
    assert not any(x in message for x in IDENTIFIERS)


def test_missing_plan_key_is_a_refusal(tmp_path):
    data = {k: v for k, v in SUBSCRIPTION.items() if k != "subscriptionType"}
    with pytest.raises(NotSubscription, match="could not be confirmed"):
        guard.require_subscription(auth(tmp_path, data))


@pytest.mark.parametrize("text", ["not json", "[1, 2]", "", '"claude.ai"', "Logged in as " + EMAIL])
def test_unparsable_output(tmp_path, text):
    info = auth(tmp_path, text)
    assert info == AuthInfo(False, "unparsable", None, None)
    with pytest.raises(NotSubscription, match="could not read") as e:
        guard.require_subscription(info)
    assert EMAIL not in str(e.value)


def test_status_command_failures(tmp_path):
    cfg = make_config(tmp_path)
    with pytest.raises(GuardError, match="did not finish"):
        guard.read_auth(cfg, {}, runner_of("", raises=subprocess.TimeoutExpired(["x"], 30)))
    with pytest.raises(GuardError, match="could not be started"):
        guard.read_auth(cfg, {}, runner_of("", raises=FileNotFoundError(2, "No such file or directory")))


def test_read_version(tmp_path):
    cfg = make_config(tmp_path)
    assert guard.read_version(cfg, {}, runner_of("2.1.326 (Claude Code)\n")) == "2.1.326"
    for out, code in (("Claude Code\n", 0), ("2.1.326 (Claude Code)\n", 1), ("", 0)):
        with pytest.raises(GuardError, match="no version number"):
            guard.read_version(cfg, {}, runner_of(out, code))


def test_check_session_cwd(tmp_path):
    good = tmp_path / "empty"
    good.mkdir()
    guard.check_session_cwd(str(good))
    with pytest.raises(GuardError, match="does not exist"):
        guard.check_session_cwd(str(tmp_path / "missing"))
    (good / "file.txt").write_text("x", encoding="utf-8")
    with pytest.raises(GuardError, match="not empty"):
        guard.check_session_cwd(str(good))
    with pytest.raises(GuardError, match="absolute"):
        guard.check_session_cwd("relative/dir")


def test_check_session_cwd_refuses_a_git_tree(tmp_path):
    repo = tmp_path / "repo"
    inner = repo / "a" / "b"
    inner.mkdir(parents=True)
    (repo / ".git").mkdir()
    with pytest.raises(GuardError) as e:
        guard.check_session_cwd(str(inner))
    assert str(repo) in str(e.value)
    (repo / ".git").rmdir()
    (repo / ".git").write_text("gitdir: elsewhere", encoding="utf-8")  # a worktree's .git is a file
    with pytest.raises(GuardError):
        guard.check_session_cwd(str(inner))
    (inner / ".git").mkdir()
    with pytest.raises(GuardError):
        guard.check_session_cwd(str(inner))  # the directory itself is not empty either way


def test_ensure_session_cwd(tmp_path):
    guard.ensure_session_cwd(str(tmp_path / "a" / "b"))
    assert (tmp_path / "a" / "b").is_dir()
    with pytest.raises(GuardError):
        guard.ensure_session_cwd("relative")
    (tmp_path / "file").write_text("x", encoding="utf-8")
    with pytest.raises(GuardError, match="cannot create"):
        guard.ensure_session_cwd(str(tmp_path / "file" / "below"))


def test_host_env():
    assert guard.host_env({"HOME": "/h", "USER": "u", "TMPDIR": "/t"}) == ("/h", "u", "/t")
    assert guard.host_env({"HOME": "/h", "LOGNAME": "l"}) == ("/h", "l", "/tmp")
    assert guard.host_env({"HOME": "/h"})[1]  # from the password database
    for env in ({}, {"HOME": "relative"}):
        with pytest.raises(GuardError, match="HOME"):
            guard.host_env(env)


def test_preflight_with_the_stand_in(tmp_path):
    cfg = make_config(tmp_path, {})
    guard.ensure_session_cwd(cfg.session_cwd)
    out = guard.preflight(cfg)
    assert out["version"] == "2.1.326"
    assert out["auth"] == {"logged_in": True, "auth_method": "claude.ai", "api_provider": "firstParty",
                           "subscription_type": "max", "plan_tier": "max"}
    assert out["env_names"] == sorted(command.clean_env(cfg, *guard.host_env()))
    assert "<prompt>" in out["argv"] and "<instructions>" in out["argv"]
    assert out["argv"][:len(cfg.claude_cmd)] == list(cfg.claude_cmd)
    text = json.dumps(out)
    assert not any(x in text for x in IDENTIFIERS)
    assert os.listdir(cfg.session_cwd) == []


def test_the_template_hides_either_instruction_variant(tmp_path):
    cfg = make_config(tmp_path, {})
    neutral = guard.session_argv_template(cfg)
    urged = guard.session_argv_template(cfg, INSTRUCTION_VARIANTS["urged"])
    assert urged == neutral and neutral.count("<instructions>") == 1
    assert not any(text in neutral for text in INSTRUCTION_VARIANTS.values())


@pytest.mark.parametrize("auth_data", [dict(SUBSCRIPTION, authMethod="api_key"), dict(SUBSCRIPTION, loggedIn=False),
                                       "garbage"])
def test_preflight_refuses_with_the_stand_in(tmp_path, auth_data):
    cfg = make_config(tmp_path, {"auth": auth_data})
    guard.ensure_session_cwd(cfg.session_cwd)
    with pytest.raises(NotSubscription) as e:
        guard.preflight(cfg)
    assert not any(x in str(e.value) for x in IDENTIFIERS)


def test_preflight_refuses_a_forbidden_name(tmp_path, monkeypatch):
    cfg = make_config(tmp_path, {})
    guard.ensure_session_cwd(cfg.session_cwd)
    monkeypatch.setattr(command, "STUDY_ENV", command.STUDY_ENV + (("CLAUDE_CODE_USE_BEDROCK", "1"),))
    with pytest.raises(GuardError, match="CLAUDE_CODE_USE_BEDROCK"):
        guard.preflight(cfg)


def test_preflight_checks_the_session_directory(tmp_path):
    cfg = make_config(tmp_path, {})
    with pytest.raises(GuardError, match="does not exist"):
        guard.preflight(cfg)


def test_auth_info_holds_five_fields():
    assert set(asdict(AuthInfo(True, "claude.ai", None, "pro"))) == {"logged_in", "auth_method", "api_provider",
                                                                       "subscription_type", "plan_tier"}


def test_the_plan_tier_is_kept_as_a_safe_name(tmp_path):
    assert auth(tmp_path, dict(SUBSCRIPTION, planTier="default_claude_max_20x")).plan_tier == \
        "default_claude_max_20x"
    assert auth(tmp_path, dict(SUBSCRIPTION, planTier=7)).plan_tier is None
    cfg = make_config(tmp_path, {"auth": {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty",
                                          "subscriptionType": "max", "planTier": "pat.example@fake-mail.example"}})
    guard.ensure_session_cwd(cfg.session_cwd)
    assert guard.preflight(cfg)["auth"]["plan_tier"] == "[withheld]"
    cfg = make_config(tmp_path, {"auth": {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty",
                                          "subscriptionType": "max"}})
    assert guard.preflight(cfg)["auth"]["plan_tier"] is None


def test_a_user_without_a_passwd_entry_is_one_clear_error(monkeypatch):
    def missing(_uid):
        raise KeyError("getpwuid(): uid not found")

    monkeypatch.setattr(guard.pwd, "getpwuid", missing)
    with pytest.raises(command.CommandError, match="no entry in the password database"):
        guard.host_env({"HOME": "/h"})
    assert guard.host_env({"HOME": "/h", "LOGNAME": "u"}) == ("/h", "u", "/tmp")


def test_a_ds_store_file_does_not_count_against_empty(tmp_path):
    cfg = make_config(tmp_path, {})
    os.makedirs(cfg.session_cwd)
    (tmp_path / "cwd" / ".DS_Store").write_bytes(b"\0")
    pre = guard.preflight(cfg)
    assert pre["session_cwd_ignored"] == [".DS_Store"] and pre["agent"] == "stand-in"
    (tmp_path / "cwd" / "other").write_bytes(b"")
    with pytest.raises(GuardError, match="not empty"):
        guard.preflight(cfg)
