"""Tests for security-aware merging of the sandbox option with settings."""

import copy
import json
import os
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
import traceback
from typing import Any, ClassVar
from unittest.mock import ANY

import pytest

from clawd_code_sdk._errors import CLIConnectionError
from clawd_code_sdk._internal.sandbox_merge import merge_sandbox_settings, rule_path
from clawd_code_sdk._internal.transport.subprocess_utils import to_cli_args
from clawd_code_sdk.models import ClaudeAgentOptions
from clawd_code_sdk.models.settings import (
    ClaudeCodeSettings,
    Permissions,
    Sandbox,
    SandboxCredentials,
    SandboxCredentialsEnvVarsItem,
    SandboxCredentialsFilesItem,
    SandboxFilesystem,
    SandboxFilesystemAllowEntry,
    SandboxFilesystemAskEntry,
    SandboxFilesystemDenyEntry,
    SandboxNetwork,
    SandboxNetworkTlsTerminate,
    SandboxRipgrep,
)


POSIX_ONLY = pytest.mark.skipif(os.name == "nt", reason="//p is a network path")


def settings_arg(**kwargs: Any) -> dict[str, Any]:
    """Build CLI args with argv delivery and return the parsed --settings value."""
    kwargs.setdefault("settings_delivery", "argv")
    cmd = to_cli_args(ClaudeAgentOptions(cli_path="/usr/bin/claude", **kwargs))
    return json.loads(cmd[cmd.index("--settings") + 1])


def merged_sandbox(inline: Any, option: Sandbox) -> dict[str, Any]:
    """Return the sandbox block sent when both inline settings and sandbox are set."""
    result: dict[str, Any] = settings_arg(settings=json.dumps({"sandbox": inline}), sandbox=option)[
        "sandbox"
    ]
    return result


def sent_settings(
    folder: Path, content: Any, sandbox: Sandbox | None = None, **kwargs: Any
) -> dict[str, Any]:
    """Write content to app.json in folder and return the parsed --settings value."""
    (folder / "app.json").write_text(json.dumps(content), encoding="utf-8")
    return settings_arg(
        cwd=folder,
        settings="app.json",
        sandbox=sandbox if sandbox is not None else Sandbox(),
        **kwargs,
    )


class TestSandboxMerge:
    def test_keys_only_in_settings_are_kept(self) -> None:
        result = merged_sandbox(
            {
                "enabled": True,
                "excludedCommands": ["docker"],
                "network": {"allowLocalBinding": True},
                "filesystem": {"allowWrite": ["/tmp/out"]},
            },
            Sandbox(network=SandboxNetwork(allowed_domains=["example.com"])),
        )
        assert result == {
            "enabled": True,
            "excludedCommands": ["docker"],
            "network": {"allowLocalBinding": True, "allowedDomains": ["example.com"]},
            "filesystem": {"allowWrite": ["/tmp/out"]},
        }

    def test_allow_unsandboxed_commands_false_from_settings_is_kept(self) -> None:
        result = merged_sandbox(
            {"enabled": True, "allowUnsandboxedCommands": False}, Sandbox(enabled=True)
        )
        assert result["allowUnsandboxedCommands"] is False

    def test_other_settings_are_kept(self) -> None:
        parsed = settings_arg(
            settings=json.dumps({
                "permissions": {"deny": ["Bash(rm:*)"]},
                "sandbox": {"enabled": False},
            }),
            sandbox=Sandbox(enabled=True),
        )
        assert parsed == {
            "permissions": {"deny": ["Bash(rm:*)"]},
            "sandbox": {"enabled": True},
        }

    def test_settings_model_and_sandbox_option_are_merged(self) -> None:
        settings = ClaudeCodeSettings(
            permissions=Permissions(deny=["Bash(rm:*)"]),
            sandbox=Sandbox(
                enabled=False,
                allow_unsandboxed_commands=False,
                filesystem=SandboxFilesystem(deny_read=["~/.ssh"]),
            ),
        )
        sandbox = Sandbox(
            enabled=True,
            filesystem=SandboxFilesystem(deny_read=["~/.aws"]),
        )
        parsed = settings_arg(settings=settings, sandbox=sandbox)
        assert parsed == {
            "permissions": {"deny": ["Bash(rm:*)"]},
            "sandbox": {
                "enabled": True,
                "allowUnsandboxedCommands": False,
                "filesystem": {"denyRead": ["~/.ssh", "~/.aws"]},
            },
        }

    def test_option_value_replaces_settings_value(self) -> None:
        result = merged_sandbox(
            {
                "enabled": False,
                "excludedCommands": ["docker", "git"],
                "network": {"allowedDomains": ["a.example"], "allowLocalBinding": True},
                "filesystem": {"allowWrite": ["/a"], "allowRead": ["/b"]},
                "ignoreViolations": {"*": ["/x"]},
            },
            Sandbox(
                enabled=True,
                excluded_commands=["git"],
                network=SandboxNetwork(
                    allowed_domains=["b.example"],
                    allow_local_binding=False,
                ),
                filesystem=SandboxFilesystem(allow_write=["/c"], allow_read=[]),
                ignore_violations={"npm": ["/y"]},
            ),
        )
        assert result["enabled"] is True
        assert result["excludedCommands"] == ["git"]
        assert result["network"] == {
            "allowedDomains": ["b.example"],
            "allowLocalBinding": False,
        }
        assert result["filesystem"] == {"allowWrite": ["/c"], "allowRead": []}
        assert result["ignoreViolations"] == {"*": ["/x"], "npm": ["/y"]}

    def test_option_list_for_an_ignore_violations_command_replaces_settings_list(self) -> None:
        result = merged_sandbox(
            {"ignoreViolations": {"*": ["/x"], "npm": ["/old", "/y"]}},
            Sandbox(ignore_violations={"npm": ["/y"], "git": ["/z"]}),
        )
        assert result["ignoreViolations"] == {
            "*": ["/x"],
            "npm": ["/y"],
            "git": ["/z"],
        }

    def test_none_in_option_keeps_settings_value(self) -> None:
        result = merged_sandbox(
            {"enabled": True, "network": {"allowedDomains": ["a.example"]}},
            Sandbox(
                enabled=None,
                network=SandboxNetwork(allowed_domains=None, allow_local_binding=True),
            ),
        )
        assert result == {
            "enabled": True,
            "network": {"allowedDomains": ["a.example"], "allowLocalBinding": True},
        }

    def test_none_without_a_settings_value_is_left_out(self) -> None:
        option: dict[str, Any] = {
            "enabled": True,
            "network": {"allowedDomains": None, "allowLocalBinding": True},
            "ripgrep": {"command": "/usr/bin/rg", "args": None},
            "credentials": {"files": [{"path": "~/.netrc", "mode": "deny", "extract": None}]},
            "excludedCommands": ["docker", None],
        }
        assert merge_sandbox_settings(None, option, "/home/u") == {
            "enabled": True,
            "excludedCommands": ["docker"],
            "network": {"allowLocalBinding": True},
            "ripgrep": {"command": "/usr/bin/rg"},
            "credentials": {"files": [{"path": "~/.netrc", "mode": "deny"}]},
        }

    def test_restriction_lists_are_combined(self) -> None:
        result = merged_sandbox(
            {
                "filesystem": {"denyRead": ["~/.ssh", "~/.aws"], "denyWrite": ["/etc"]},
                "network": {"deniedDomains": ["bad.example", "old.example"]},
                "credentials": {
                    "files": [{"path": "~/.netrc", "mode": "deny"}],
                    "envVars": [{"name": "TOKEN", "mode": "deny"}],
                },
            },
            Sandbox(
                filesystem=SandboxFilesystem(
                    deny_read=["~/.aws", "~/.gnupg"],
                    deny_write=["/usr"],
                ),
                network=SandboxNetwork(denied_domains=["bad.example", "worse.example"]),
                credentials=SandboxCredentials(
                    files=[SandboxCredentialsFilesItem(path="~/.netrc", mode="deny")],
                    env_vars=[SandboxCredentialsEnvVarsItem(name="KEY", mode="deny")],
                ),
            ),
        )
        assert result["filesystem"] == {
            "denyRead": ["~/.ssh", "~/.aws", "~/.gnupg"],
            "denyWrite": ["/etc", "/usr"],
        }
        assert result["network"] == {
            "deniedDomains": ["bad.example", "old.example", "worse.example"]
        }
        assert result["credentials"] == {
            "files": [{"path": "~/.netrc", "mode": "deny"}],
            "envVars": [
                {"name": "TOKEN", "mode": "deny"},
                {"name": "KEY", "mode": "deny"},
            ],
        }

    def test_aws_pairs_are_replaced_not_combined(self) -> None:
        result = merge_sandbox_settings(
            {"credentials": {"awsPairs": [{"accessKeyIdVar": "A"}]}},
            {"credentials": {"awsPairs": [{"accessKeyIdVar": "B"}]}},
            "/home/u",
        )
        assert result["credentials"]["awsPairs"] == [{"accessKeyIdVar": "B"}]

    def test_tuples_in_option_follow_the_same_rules(self) -> None:
        option: dict[str, Any] = {
            "filesystem": {"denyRead": ("~/.aws",)},
            "network": {"deniedDomains": ("bad.example",)},
            "credentials": {"files": ({"path": "~/.netrc", "mode": "deny"},)},
        }
        result = merge_sandbox_settings(
            {
                "filesystem": {"denyRead": ["~/.ssh"]},
                "network": {"httpProxyPort": 8080},
            },
            option,
            "/home/u",
        )
        assert result["filesystem"]["denyRead"] == ["~/.ssh", "~/.aws"]
        assert "httpProxyPort" not in result["network"]
        result2 = merge_sandbox_settings(
            {"filesystem": {"disabled": True}},
            {"credentials": option["credentials"]},
            "/home/u",
        )
        assert "disabled" not in result2["filesystem"]

    def test_restriction_list_replaces_a_settings_value_that_is_not_a_list(self) -> None:
        result = merged_sandbox(
            {"filesystem": {"denyRead": "~/.ssh"}},
            Sandbox(filesystem=SandboxFilesystem(deny_read=["~/.aws"])),
        )
        assert result["filesystem"] == {"denyRead": ["~/.aws"]}

    def test_ripgrep_and_tls_terminate_are_replaced_whole(self) -> None:
        result = merged_sandbox(
            {
                "ripgrep": {"command": "/opt/rg", "args": ["--hidden"]},
                "network": {"tlsTerminate": {"caCertPath": "/a.pem", "caKeyPath": "/a.key"}},
            },
            Sandbox(
                ripgrep=SandboxRipgrep(command="/usr/bin/rg"),
                network=SandboxNetwork(
                    tls_terminate=SandboxNetworkTlsTerminate(ca_cert_path="/b.pem")
                ),
            ),
        )
        assert result["ripgrep"] == {"command": "/usr/bin/rg"}
        assert result["network"]["tlsTerminate"] == {"caCertPath": "/b.pem"}

    @pytest.mark.parametrize("inline", [None, "on", ["enabled"], 1])
    def test_settings_sandbox_that_is_not_an_object_is_ignored(self, inline: Any) -> None:
        assert merged_sandbox(inline, Sandbox(enabled=True)) == {"enabled": True}

    def test_caller_option_is_not_changed(self) -> None:
        option = Sandbox(
            enabled=True,
            filesystem=SandboxFilesystem(deny_read=["~/.aws"]),
            network=SandboxNetwork(allowed_domains=["example.com"]),
            credentials=SandboxCredentials(
                files=[SandboxCredentialsFilesItem(path="~/.netrc", mode="deny")]
            ),
            ripgrep=SandboxRipgrep(command="/usr/bin/rg", args=["--hidden"]),
        )
        before = copy.deepcopy(option)
        options = ClaudeAgentOptions(
            cli_path="/usr/bin/claude",
            settings_delivery="argv",
            settings=json.dumps({
                "sandbox": {
                    "filesystem": {"denyRead": ["~/.ssh"], "disabled": True},
                    "network": {"httpProxyPort": 8080},
                    "credentials": {"files": [{"path": "~/.a", "mode": "deny"}]},
                }
            }),
            sandbox=option,
        )
        to_cli_args(options)
        to_cli_args(options)
        assert option == before

    def test_sandbox_only_is_unchanged(self) -> None:
        assert settings_arg(sandbox=Sandbox(enabled=True)) == {"sandbox": {"enabled": True}}

    def test_fail_if_unavailable_is_not_added(self) -> None:
        result = merged_sandbox({"network": {}}, Sandbox(enabled=True))
        assert "failIfUnavailable" not in result

    def test_initialize_delivery_also_merges_sandbox(self) -> None:
        options = ClaudeAgentOptions(
            settings=json.dumps({
                "sandbox": {
                    "filesystem": {"denyRead": ["~/.ssh"], "disabled": True},
                    "network": {"httpProxyPort": 8080},
                }
            }),
            sandbox=Sandbox(
                enabled=True,
                filesystem=SandboxFilesystem(deny_read=["~/.aws"]),
                network=SandboxNetwork(allowed_domains=["example.com"]),
            ),
            settings_delivery="initialize",
        )
        assert options.initialize_settings() == {
            "sandbox": {
                "enabled": True,
                "filesystem": {"denyRead": ["~/.ssh", "~/.aws"]},
                "network": {"allowedDomains": ["example.com"]},
            }
        }
        assert options.build_settings_value() is None


class TestSandboxFilesystemDisabled:
    @pytest.mark.parametrize(
        "option",
        [
            {"filesystem": {"denyRead": ["~/.ssh"]}},
            {"filesystem": {}},
            {"credentials": {"files": [{"path": "~/.netrc", "mode": "deny"}]}},
            {"credentials": {"files": [{"path": "~/.aws", "mode": "mask"}]}},
            {"credentials": {"preset": "standard"}},
            {"filesystem": {"allow": ["/tmp"]}},
            {"filesystem": {"deny": ["~/.ssh"]}},
            {"filesystem": {"ask": [{"path": "~/.ssh"}]}},
        ],
    )
    def test_settings_disabled_is_dropped_when_option_configures_filesystem(
        self, option: dict[str, Any]
    ) -> None:
        result = merge_sandbox_settings(
            {"filesystem": {"disabled": True, "denyWrite": ["/tmp"]}}, option, "/home/u"
        )
        assert "disabled" not in result["filesystem"]
        assert result["filesystem"]["denyWrite"] == ["/tmp"]

    @pytest.mark.parametrize(
        "option",
        [
            {"enabled": True},
            {"network": {"allowedDomains": ["example.com"]}},
            {"credentials": {"files": []}},
            {"credentials": {"preset": "none"}},
            {"credentials": {"envVars": [{"name": "TOKEN", "mode": "deny"}]}},
        ],
    )
    def test_settings_disabled_is_kept_when_option_leaves_filesystem_alone(
        self, option: dict[str, Any]
    ) -> None:
        result = merge_sandbox_settings({"filesystem": {"disabled": True}}, option, "/home/u")
        assert result["filesystem"] == {"disabled": True}

    def test_settings_disabled_is_kept_when_option_filesystem_is_none(self) -> None:
        result = merge_sandbox_settings(
            {"filesystem": {"disabled": True}}, {"filesystem": None}, "/home/u"
        )
        assert result["filesystem"] == {"disabled": True}

    @pytest.mark.parametrize("value", [True, False])
    def test_option_disabled_wins(self, value: bool) -> None:
        result = merged_sandbox(
            {"filesystem": {"disabled": True}},
            Sandbox(filesystem=SandboxFilesystem(disabled=value, deny_read=["~/.ssh"])),
        )
        assert result["filesystem"] == {"disabled": value, "denyRead": ["~/.ssh"]}

    def test_only_the_boolean_true_is_dropped(self) -> None:
        result = merged_sandbox(
            {"filesystem": {"disabled": 1}},
            Sandbox(filesystem=SandboxFilesystem(deny_read=["~/.ssh"])),
        )
        assert result["filesystem"] == {"disabled": 1, "denyRead": ["~/.ssh"]}


class TestSandboxAllowDenyAsk:
    SETTINGS: ClassVar[dict[str, Any]] = {
        "filesystem": {
            "allow": ["/a", {"path": "/b"}],
            "deny": ["/c", {"path": ["/d", "/e"], "access": "write"}],
            "ask": ["/f", {"path": "/g", "reason": "why", "yesLasts": "session"}],
        }
    }

    def test_deny_and_ask_are_combined(self) -> None:
        option = SandboxFilesystem(
            deny=[
                "/c",
                SandboxFilesystemDenyEntry(path=["/d", "/e"], access="write"),
                SandboxFilesystemDenyEntry(path=["/d", "/e"]),
                "/h",
            ],
            ask=[
                SandboxFilesystemAskEntry(path="/g", reason="why", yes_lasts="session"),
                SandboxFilesystemAskEntry(path="/g", access=None),
                "/f",
            ],
        )
        settings = self.SETTINGS["filesystem"]
        assert merged_sandbox(self.SETTINGS, Sandbox(filesystem=option))["filesystem"] == {
            "allow": settings["allow"],
            "deny": [*settings["deny"], {"path": ["/d", "/e"]}, "/h"],
            "ask": [*settings["ask"], {"path": "/g"}],
        }

    def test_allow_is_replaced(self) -> None:
        option = SandboxFilesystem(allow=["/h", SandboxFilesystemAllowEntry(path=["/a", "/i"])])
        assert merged_sandbox(self.SETTINGS, Sandbox(filesystem=option))["filesystem"] == {
            **self.SETTINGS["filesystem"],
            "allow": ["/h", {"path": ["/a", "/i"]}],
        }

    @pytest.mark.parametrize(
        ("option", "expected"),
        [
            ({"allow": ["/x"]}, {"allow": ["/x"]}),
            ({"allowWrite": []}, {"allowWrite": []}),
            ({"allow": ["/x"], "allowWrite": ["/y"]}, {"allow": ["/x"], "allowWrite": ["/y"]}),
            ({"allow": None}, {"allow": ["/a"], "allowWrite": ["/b"]}),
            ({"allow": None, "allowWrite": ["/y"]}, {"allowWrite": ["/y"]}),
        ],
    )
    def test_allow_and_allow_write_are_replaced_together(
        self, option: dict[str, Any], expected: dict[str, Any]
    ) -> None:
        result = merged_sandbox(
            {"filesystem": {"allow": ["/a"], "allowWrite": ["/b"]}},
            Sandbox(filesystem=SandboxFilesystem.model_validate(option)),
        )
        assert result["filesystem"] == expected

    def test_none_keeps_the_settings_value(self) -> None:
        option = SandboxFilesystem(allow=None, deny=None, ask=None)
        assert merged_sandbox(self.SETTINGS, Sandbox(filesystem=option)) == self.SETTINGS

    def test_allow_inside_a_denied_path_is_kept(self) -> None:
        # A deny beats an allow in Claude Code, so it re-opens nothing.
        option = SandboxFilesystem(deny=["/a", "/b"])
        result = merged_sandbox(self.SETTINGS, Sandbox(filesystem=option))
        assert result["filesystem"]["allow"] == self.SETTINGS["filesystem"]["allow"]


class TestSandboxAllowRead:
    @pytest.mark.parametrize(
        ("deny", "allow", "kept"),
        [
            ("~/p/x", "~/p/x", False),
            ("~/p/x/", str(Path.home() / "p/x/a"), False),
            ("~/p/x/**", "~/p/x/a/**", False),
            ("/p/x", "/p/y/../x/a", False),
            ("/p/x", " /P/X/a", False),
            ("/p/x", "../../p/x/a", False),
            ("/p/x", "./a", False),
            pytest.param("/p/x", "//p/x/a", False, marks=POSIX_ONLY),
            ("/p/x", "/p/*", False),
            ("/p/x", "/p/*/a", False),
            ("/p/x", "/p/x/*.md", False),
            ("/", "/p", False),
            ("~/p/x", "~/p", True),
            ("~/p/x", "~/p/**", True),
            ("~/p/x", "~/p/x-old", True),
            ("~/p/x", "~/q/*.md", True),
            ("/p/x/**/", "/p/x/a", False),
            ("/p/x/**/**", "/p/x/a", False),
            ("/**", "/p", False),
            # Wildcards in the denied path
            ("~/.ssh/*", "~/.ssh/id_rsa", False),
            ("~/.ssh/*", "~/.ssh/keys/a", False),
            ("/p/*.env", "/p/a.env", False),
            ("/p/*.env", "/P/.ENV", False),
            ("/p/*.env", "/p/public", True),
            ("/p/*.env", "/p/public/a.env", True),
            ("/p/*.env", "/p", True),
            ("/p/[^a].env", "/p/b.env", False),
            ("/p/[!a].env", "/p/b.env", False),
            ("/p/[^a].env", "/p/a.env", True),
            ("/p/**/secret", "/p/secret", False),
            ("/p/**/secret", "/p/a/b/secret/c", False),
            ("/p/**/secret", "/p/a/b", True),
            ("/p/x?", "/p/x1", False),
            ("/p/x[12]", "/p/x3", True),
            # Wildcards in both
            ("/p/*.env", "/p/*", False),
            ("/p/*.env", "/p/public/*", True),
            ("/p/*.env", "/q/*.env", True),
            ("/p/[^a]/secret", "/p/b/*", False),
            ("/p/[^a]/secret", "/p/a/*", True),
            ("/p/**/secret", "/p/a/*", False),
            ("/p/**/secret", "/**", True),
        ],
    )
    def test_settings_entry(self, deny: str, allow: str, kept: bool) -> None:
        result = merged_sandbox(
            {"filesystem": {"allowRead": [allow]}},
            Sandbox(filesystem=SandboxFilesystem(deny_read=[deny])),
        )
        assert result["filesystem"]["allowRead"] == ([allow] if kept else [])

    @pytest.mark.parametrize(
        ("deny", "allow", "kept"),
        [
            ("~/p", "{env_home}/p/a", False),
            ("{env_home}/p", "~/p/a", False),
            ("~/p", "{own_home}/p/a", True),
        ],
    )
    def test_tilde_is_the_home_set_in_env(
        self, tmp_path: Path, deny: str, allow: str, kept: bool
    ) -> None:
        homes = {"env_home": tmp_path, "own_home": Path.home()}
        deny, allow = deny.format(**homes), allow.format(**homes)
        result = settings_arg(
            settings=json.dumps({"sandbox": {"filesystem": {"allowRead": [allow]}}}),
            sandbox=Sandbox(filesystem=SandboxFilesystem(deny_read=[deny])),
            env={"HOME": str(tmp_path), "USERPROFILE": str(tmp_path)},
        )
        assert result["sandbox"]["filesystem"]["allowRead"] == ([allow] if kept else [])

    def test_no_home_folder_does_not_raise(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(os.path, "expanduser", lambda path: path)
        result = merged_sandbox(
            {"filesystem": {"allowRead": ["~/p/a"]}},
            Sandbox(filesystem=SandboxFilesystem(deny_read=["~/p"])),
        )
        assert result["filesystem"]["allowRead"] == []

    @pytest.mark.parametrize("key", ["deny", "ask"])
    @pytest.mark.parametrize(
        ("entries", "kept"),
        [
            (["/p/x"], ["/p/y", "/p/z"]),
            ([{"path": "/p/x"}], ["/p/y", "/p/z"]),
            (["/q", {"path": ["/p/x", "/p/y"]}], ["/p/z"]),
            ([{"path": ["/p/x", "/p/y"], "access": "write"}], ["/p/x/a", "/p/y", "/p/z"]),
            ([], ["/p/x/a", "/p/y", "/p/z"]),
        ],
    )
    def test_settings_entry_that_reopens_deny_or_ask_is_dropped(
        self, key: str, entries: list[Any], kept: list[str]
    ) -> None:
        result = merged_sandbox(
            {"filesystem": {"allowRead": ["/p/x/a", "/p/y", "/p/z"]}},
            Sandbox(filesystem=SandboxFilesystem.model_validate({key: entries})),
        )
        assert result["filesystem"]["allowRead"] == kept

    def test_allow_read_set_by_option_is_kept(self) -> None:
        result = merged_sandbox(
            {"filesystem": {"allowRead": ["~/p/b"]}},
            Sandbox(filesystem=SandboxFilesystem(deny_read=["~/p"], allow_read=["~/p/a"])),
        )
        assert result["filesystem"]["allowRead"] == ["~/p/a"]


class TestSandboxAllowWriteInDenyRead:
    """Claude Code lets commands read what they may write, also inside a denyRead."""

    @pytest.mark.parametrize("key", ["allow", "allowWrite"])
    def test_settings_paths_in_a_denied_one_are_dropped(self, key: str) -> None:
        result = merged_sandbox(
            {"filesystem": {key: ["~/p", "~/p/a", "~/p/*", "~", "~/q"]}},
            Sandbox(filesystem=SandboxFilesystem(deny_read=["~/p"])),
        )
        assert result["filesystem"][key] == ["~", "~/q"]

    def test_paths_of_an_entry_are_dropped_one_by_one(self) -> None:
        allow = [{"path": "/p/a"}, {"path": ["/p/a", "/q"]}, {"path": ["/p"]}, {"path": "/q"}]
        result = merged_sandbox(
            {"filesystem": {"allow": allow}},
            Sandbox(filesystem=SandboxFilesystem(deny_read=["/p"])),
        )
        assert result["filesystem"]["allow"] == [{"path": ["/q"]}, {"path": "/q"}]

    def test_malformed_entries_are_kept(self) -> None:
        # Claude Code reports them.
        allow = [["/p/a", "/q"], 1, None, {}, {"path": []}, {"path": 1}]
        result = merged_sandbox(
            {"filesystem": {"allow": allow}},
            Sandbox(filesystem=SandboxFilesystem(deny_read=["/p"])),
        )
        assert result["filesystem"]["allow"] == allow

    @pytest.mark.parametrize("key", ["allow", "allowWrite"])
    def test_paths_set_by_option_are_kept(self, key: str) -> None:
        option = SandboxFilesystem.model_validate({"denyRead": ["/p"], key: ["/p/a"]})
        result = merged_sandbox(
            {"filesystem": {"allow": ["/p/b"], "allowWrite": ["/p/c"]}},
            Sandbox(filesystem=option),
        )
        assert result["filesystem"] == {"denyRead": ["/p"], key: ["/p/a"]}

    @pytest.mark.parametrize("key", ["deny", "ask", "denyWrite"])
    def test_other_denials_keep_them(self, key: str) -> None:
        # These beat what allows writes, so nothing is re-opened.
        allows = {"allow": ["/p/a"], "allowWrite": ["/p/b"]}
        result = merged_sandbox(
            {"filesystem": allows},
            Sandbox(filesystem=SandboxFilesystem.model_validate({key: ["/p"]})),
        )
        assert result["filesystem"] == {**allows, key: ["/p"]}


class TestSandboxProxyPorts:
    INLINE: ClassVar[dict[str, Any]] = {"network": {"httpProxyPort": 8080, "socksProxyPort": 1080}}

    @pytest.mark.parametrize(
        "network",
        [
            SandboxNetwork(allowed_domains=["example.com"]),
            SandboxNetwork(denied_domains=["bad.example"]),
            SandboxNetwork(strict_allowlist=True),
            SandboxNetwork(allowed_domains=[]),
            SandboxNetwork(allowed_domains=[], strict_allowlist=True),
        ],
    )
    def test_settings_ports_are_dropped_when_option_limits_domains(
        self, network: SandboxNetwork
    ) -> None:
        result = merged_sandbox(self.INLINE, Sandbox(network=network))
        assert "httpProxyPort" not in result["network"]
        assert "socksProxyPort" not in result["network"]

    @pytest.mark.parametrize(
        "network",
        [
            {"allowLocalBinding": True},
            {"strictAllowlist": False},
            {"strictAllowlist": 1},
            {"deniedDomains": []},
            {"allowedDomains": None},
            {"allowedDomains": None, "deniedDomains": None},
        ],
    )
    def test_settings_ports_are_kept_otherwise(self, network: dict[str, Any]) -> None:
        result = merge_sandbox_settings(self.INLINE, {"network": network}, "/home/u")
        assert result["network"]["httpProxyPort"] == 8080
        assert result["network"]["socksProxyPort"] == 1080

    def test_ports_set_by_option_are_kept(self) -> None:
        result = merged_sandbox(
            self.INLINE,
            Sandbox(network=SandboxNetwork(allowed_domains=["example.com"], http_proxy_port=9090)),
        )
        assert result["network"] == {
            "allowedDomains": ["example.com"],
            "httpProxyPort": 9090,
        }
        result = merged_sandbox(
            self.INLINE,
            Sandbox(network=SandboxNetwork(denied_domains=["bad.example"], socks_proxy_port=9091)),
        )
        assert result["network"] == {
            "deniedDomains": ["bad.example"],
            "socksProxyPort": 9091,
        }

    def test_option_without_network_keeps_ports(self) -> None:
        result = merged_sandbox(self.INLINE, Sandbox(enabled=True))
        assert result["network"] == self.INLINE["network"]


class TestSettingsFileWithSandbox:
    def write_settings(self, path: Path, content: Any) -> None:
        path.write_text(json.dumps(content), encoding="utf-8")

    def test_file_contents_are_merged(self, tmp_path: Path) -> None:
        settings_file = tmp_path / "settings.json"
        self.write_settings(
            settings_file,
            {
                "permissions": {"deny": ["Read(//etc/**)"]},
                "sandbox": {
                    "filesystem": {"denyRead": ["~/.ssh"], "disabled": True},
                    "network": {"httpProxyPort": 8080},
                },
            },
        )
        parsed = settings_arg(
            settings=str(settings_file),
            sandbox=Sandbox(
                enabled=True,
                filesystem=SandboxFilesystem(deny_read=["~/.aws"]),
                network=SandboxNetwork(allowed_domains=["example.com"]),
            ),
        )
        assert parsed == {
            "permissions": {"deny": ["Read(//etc/**)"], "ask": [ANY]},
            "sandbox": {
                "enabled": True,
                "filesystem": {"denyRead": ["~/.ssh", "~/.aws"], "denyWrite": [ANY]},
                "network": {"allowedDomains": ["example.com"]},
            },
        }

    def test_file_with_utf8_bom_loads(self, tmp_path: Path) -> None:
        settings_file = tmp_path / "settings.json"
        settings_file.write_text(
            json.dumps({"permissions": {"deny": ["Bash"]}}), encoding="utf-8-sig"
        )
        parsed = settings_arg(settings=str(settings_file), sandbox=Sandbox(enabled=True))
        assert parsed["permissions"]["deny"] == ["Bash"]
        assert parsed["sandbox"]["enabled"] is True

    def test_allow_unsandboxed_commands_false_from_file_is_kept(self, tmp_path: Path) -> None:
        settings_file = tmp_path / "settings.json"
        self.write_settings(
            settings_file,
            {"sandbox": {"enabled": True, "allowUnsandboxedCommands": False}},
        )
        parsed = settings_arg(settings=str(settings_file), sandbox=Sandbox(enabled=True))
        assert parsed["sandbox"]["allowUnsandboxedCommands"] is False

    def test_file_without_a_sandbox_block_gets_the_option(self, tmp_path: Path) -> None:
        settings_file = tmp_path / "settings.json"
        self.write_settings(settings_file, {"permissions": {"deny": ["Bash"]}})
        parsed = settings_arg(settings=str(settings_file), sandbox=Sandbox(enabled=True))
        assert parsed == {
            "permissions": {"deny": ["Bash"], "ask": [ANY]},
            "sandbox": {"enabled": True, "filesystem": {"denyWrite": [ANY]}},
        }

    @pytest.mark.parametrize("content", ["[1, 2]", '"text"', "1", "null"])
    def test_file_that_is_not_an_object_raises(self, tmp_path: Path, content: str) -> None:
        settings_file = tmp_path / "settings.json"
        settings_file.write_text(content, encoding="utf-8")
        with pytest.raises(CLIConnectionError, match="must contain a JSON object"):
            settings_arg(settings=str(settings_file), sandbox=Sandbox(enabled=True))

    @pytest.mark.parametrize(
        "malformed",
        [
            '{"env": {"KEY": "secret-value",}}',
            '{"env": {"KEY": "secret-value"}};',
            '[{"env": {"KEY": "secret-value"}}]',
        ],
    )
    def test_malformed_inline_json_never_leaks_secrets(self, malformed: str) -> None:
        with pytest.raises(CLIConnectionError) as exc_info:
            settings_arg(settings=malformed, sandbox=Sandbox(enabled=True))
        assert "secret-value" not in "".join(traceback.format_exception(exc_info.value))


class TestFileIsProtected:
    def test_file_is_added_to_existing_lists(self, tmp_path: Path) -> None:
        file = tmp_path / "app.json"
        content = {
            "permissions": {"ask": ["Bash"]},
            "sandbox": {"filesystem": {"denyWrite": ["/a"]}},
        }
        sandbox = Sandbox(filesystem=SandboxFilesystem(deny_write=["/b"]))
        assert sent_settings(tmp_path, content, sandbox) == {
            "permissions": {"ask": ["Bash", f"Edit({rule_path(file)})"]},
            "sandbox": {"filesystem": {"denyWrite": ["/a", "/b", str(file)]}},
        }

    def test_sandbox_option_is_not_changed(self, tmp_path: Path) -> None:
        sandbox = Sandbox(filesystem=SandboxFilesystem(deny_write=["/b"]))
        before = copy.deepcopy(sandbox)
        sent_settings(tmp_path, {}, sandbox)
        assert sandbox == before

    def test_null_counts_as_missing(self, tmp_path: Path) -> None:
        sent = sent_settings(tmp_path, {"permissions": None})
        assert len(sent["permissions"]["ask"]) == 1

    @pytest.mark.skipif(os.name == "nt", reason="symlinks need extra privileges")
    def test_link_is_followed(self, tmp_path: Path) -> None:
        real = tmp_path / "real"
        real.mkdir()
        (tmp_path / "app.json").symlink_to(real / "b.json")
        sent = sent_settings(tmp_path, {"sandbox": {"filesystem": {"denyRead": ["a"]}}})
        assert sent["sandbox"]["filesystem"]["denyRead"] == [str(real / "a")]
        assert sent["sandbox"]["filesystem"]["denyWrite"] == [str(real / "b.json")]

    @pytest.mark.parametrize(
        "content",
        [
            {"permissions": ["Bash"]},
            {"permissions": {"ask": "Bash"}},
            {"sandbox": {"filesystem": []}},
            {"sandbox": {"filesystem": {"denyWrite": "/a"}}},
        ],
    )
    def test_wrong_type_is_sent_unchanged(self, tmp_path: Path, content: Any) -> None:
        sent = sent_settings(tmp_path, content)
        assert {**sent, **content} == sent

    @pytest.mark.parametrize(
        ("default_mode", "kwargs", "asks"),
        [
            (None, {"permission_mode": "bypassPermissions"}, False),
            (None, {"extra_args": {"dangerously-skip-permissions": None}}, False),
            (None, {"extra_args": {"permission-mode": "bypassPermissions"}}, False),
            (None, {"extra_args": {"permission-mode=bypassPermissions": None}}, False),
            ("bypassPermissions", {}, False),
            ("bypassPermissions", {"permission_mode": "acceptEdits"}, True),
            (
                None,
                {
                    "permission_mode": "bypassPermissions",
                    "extra_args": {"permission-mode": "acceptEdits"},
                },
                True,
            ),
        ],
    )
    def test_no_ask_rule_in_bypass_mode(
        self, tmp_path: Path, default_mode: str | None, kwargs: Any, asks: bool
    ) -> None:
        permissions = {"defaultMode": default_mode} if default_mode else {}
        sent = sent_settings(tmp_path, {"permissions": permissions}, **kwargs)
        assert ("ask" in sent["permissions"]) is asks
        assert sent["sandbox"]["filesystem"]["denyWrite"] == [str(tmp_path / "app.json")]

    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            (PurePosixPath("/a b/c.json"), "//a b/c.json"),
            (PurePosixPath("/[a]/*/(b"), r"//[[]a]/\\*/\(b"),
            (PureWindowsPath(r"C:\a (x86)\b.json"), r"C:/a \(x86\)/b.json"),
        ],
    )
    def test_rule_path(self, path: PurePath, expected: str) -> None:
        assert rule_path(path) == expected


class TestRelativePaths:
    @pytest.mark.parametrize(
        ("key", "path"),
        [
            ("allowRead", "a"),
            ("allowWrite", ".."),
            ("denyRead", "./a/**"),
            ("denyWrite", "~a"),
        ],
    )
    def test_sandbox_path(self, tmp_path: Path, key: str, path: str) -> None:
        sent = sent_settings(tmp_path, {"sandbox": {"filesystem": {key: [path]}}})
        assert Path(sent["sandbox"]["filesystem"][key][0]) == tmp_path / path

    def test_credentials_file(self, tmp_path: Path) -> None:
        files = [{"path": "a", "mode": "deny"}]
        sent = sent_settings(tmp_path, {"sandbox": {"credentials": {"files": files}}})
        assert sent["sandbox"]["credentials"]["files"] == [
            {"path": str(tmp_path / "a"), "mode": "deny"}
        ]

    @pytest.mark.parametrize(
        ("key", "tool"), [("allow", "Edit"), ("ask", "Read"), ("deny", "Read")]
    )
    def test_rule(self, tmp_path: Path, key: str, tool: str) -> None:
        sent = sent_settings(tmp_path, {"permissions": {key: [f"{tool}(/a/**)"]}})
        assert sent["permissions"][key][0] == f"{tool}({rule_path(tmp_path)}/a/**)"

    def test_relative_allows_are_dropped_when_option_denies_reads(self, tmp_path: Path) -> None:
        content = {
            "permissions": {"allow": ["Edit(/a)", "Bash"], "deny": ["Read(/b)"]},
            "sandbox": {"filesystem": {"allowRead": ["a"], "allowWrite": ["a", "/c"]}},
        }
        sent = sent_settings(
            tmp_path, content, Sandbox(filesystem=SandboxFilesystem(deny_read=["/d"]))
        )
        assert sent["permissions"]["allow"] == ["Bash"]
        assert sent["permissions"]["deny"] == [f"Read({rule_path(tmp_path)}/b)"]
        assert sent["sandbox"]["filesystem"]["allowRead"] == []
        assert sent["sandbox"]["filesystem"]["allowWrite"] == ["/c"]

    def test_paths_in_allow_deny_and_ask_are_absolute(self, tmp_path: Path) -> None:
        # Lists of Claude Code 2.1.354+: a path or {"path": path or paths, ...}.
        content = {
            "sandbox": {
                "filesystem": {
                    "allow": ["a", {"path": "/b"}],
                    "deny": ["a", {"path": ["a", "~/b"], "access": "write"}],
                    "ask": [{"path": "a", "reason": "why"}, 1, {"other": "a"}],
                }
            }
        }
        path = f"{tmp_path}{os.sep}a"
        filesystem = sent_settings(tmp_path, content)["sandbox"]["filesystem"]
        assert filesystem["allow"] == [path, {"path": "/b"}]
        assert filesystem["deny"] == [path, {"path": [path, "~/b"], "access": "write"}]
        assert filesystem["ask"] == [{"path": path, "reason": "why"}, 1, {"other": "a"}]

    def test_relative_allow_entries_are_dropped_when_option_denies_reads(
        self, tmp_path: Path
    ) -> None:
        content = {
            "sandbox": {
                "filesystem": {
                    "allow": ["a", "/b", {"path": ["/b", "a"]}, {"path": ["a"]}, {"path": "/b"}],
                    "deny": ["a"],
                }
            }
        }
        sent = sent_settings(
            tmp_path, content, Sandbox(filesystem=SandboxFilesystem(deny_read=["/d"]))
        )
        assert sent["sandbox"]["filesystem"]["allow"] == ["/b", {"path": ["/b"]}, {"path": "/b"}]
        assert sent["sandbox"]["filesystem"]["deny"] == [f"{tmp_path}{os.sep}a"]

    @pytest.mark.parametrize("key", ["deny", "ask"])
    @pytest.mark.parametrize("access", [None, "write"])
    def test_relative_allows_with_deny_or_ask_in_option(
        self, tmp_path: Path, key: str, access: str | None
    ) -> None:
        option = SandboxFilesystem.model_validate({key: [{"path": "/d", "access": access}]})
        allows = {"allowRead": ["a", "/c"], "allowWrite": ["a"], "allow": ["a", {"path": ["a"]}]}
        content = {"permissions": {"allow": ["Edit(/a)"]}, "sandbox": {"filesystem": allows}}
        sent = sent_settings(tmp_path, content, Sandbox(filesystem=option))
        path = f"{tmp_path}{os.sep}a"
        filesystem = sent["sandbox"]["filesystem"]
        assert filesystem["allowRead"] == ([path, "/c"] if access else ["/c"])
        # A deny or ask beats what allows writes
        assert filesystem["allowWrite"] == [path]
        assert filesystem["allow"] == [path, {"path": [path]}]
        assert sent["permissions"]["allow"] == [f"Edit({rule_path(tmp_path)}/a)"]

    def test_other_entries_are_kept(self, tmp_path: Path) -> None:
        paths = ["/a", "//a", "~", " ~/a", str(tmp_path), 1]
        rules = ["Read(//a)", "Read(~/a)", "Read(./a)", "Read", "Bash(/bin/ls)", 1]
        content = {
            "permissions": {"deny": rules},
            "sandbox": {"filesystem": {"denyRead": paths}},
        }
        sent = sent_settings(tmp_path, content)
        assert sent["permissions"]["deny"] == rules
        assert sent["sandbox"]["filesystem"]["denyRead"] == paths

    def test_paths_expanded_on_windows_are_kept(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("platform.system", lambda: "Windows")
        paths = [r"%USERPROFILE%\.ssh", r"~\a"]
        sent = sent_settings(tmp_path, {"sandbox": {"filesystem": {"denyRead": paths}}})
        assert sent["sandbox"]["filesystem"]["denyRead"] == paths

    def test_paths_in_the_sandbox_option_are_kept(self, tmp_path: Path) -> None:
        sent = sent_settings(tmp_path, {}, Sandbox(filesystem=SandboxFilesystem(deny_read=["a"])))
        assert sent["sandbox"]["filesystem"]["denyRead"] == ["a"]


class TestSettingsInExtraArgs:
    def command(self, **kwargs: Any) -> list[str]:
        kwargs.setdefault("settings_delivery", "argv")
        return to_cli_args(ClaudeAgentOptions(cli_path="/usr/bin/claude", **kwargs))

    def test_sandbox_is_merged_into_extra_args_settings(self) -> None:
        cmd = self.command(
            extra_args={"settings": '{"model": "a", "sandbox": {"enabled": false}}'},
            sandbox=Sandbox(enabled=True),
        )
        assert cmd.count("--settings") == 1
        assert not any(arg.startswith("--settings=") for arg in cmd)
        assert json.loads(cmd[cmd.index("--settings") + 1]) == {
            "model": "a",
            "sandbox": {"enabled": True},
        }

    def test_extra_args_settings_equals_form_is_merged(self) -> None:
        cmd = self.command(
            extra_args={'settings={"model": "a", "sandbox": {"enabled": false}}': None},
            sandbox=Sandbox(enabled=True),
        )
        assert cmd.count("--settings") == 1
        assert not any(arg.startswith("--settings=") for arg in cmd)
        assert json.loads(cmd[cmd.index("--settings") + 1]) == {
            "model": "a",
            "sandbox": {"enabled": True},
        }

    def test_extra_args_settings_file_is_merged(self, tmp_path: Path) -> None:
        settings_file = tmp_path / "settings.json"
        settings_file.write_text(json.dumps({"model": "a"}), encoding="utf-8")
        cmd = self.command(
            extra_args={"settings": str(settings_file)}, sandbox=Sandbox(enabled=True)
        )
        assert cmd.count("--settings") == 1
        assert json.loads(cmd[cmd.index("--settings") + 1]) == {
            "model": "a",
            "permissions": {"ask": [ANY]},
            "sandbox": {"enabled": True, "filesystem": {"denyWrite": [ANY]}},
        }

    def test_settings_option_takes_precedence_over_extra_args(self) -> None:
        cmd = self.command(
            settings='{"model": "a"}',
            extra_args={"settings": '{"model": "b"}', "debug-to-stderr": None},
            sandbox=Sandbox(enabled=True),
        )
        assert cmd.count("--settings") == 1
        assert json.loads(cmd[cmd.index("--settings") + 1]) == {
            "model": "a",
            "sandbox": {"enabled": True},
        }
        assert "--debug-to-stderr" in cmd

    def test_relative_extra_args_path_is_read_from_cwd(self, tmp_path: Path) -> None:
        (tmp_path / "settings.json").write_text('{"model": "a"}', encoding="utf-8")
        cmd = self.command(
            extra_args={"settings": "settings.json"},
            sandbox=Sandbox(enabled=True),
            cwd=tmp_path,
        )
        assert json.loads(cmd[cmd.index("--settings") + 1]) == {
            "model": "a",
            "permissions": {"ask": [ANY]},
            "sandbox": {"enabled": True, "filesystem": {"denyWrite": [ANY]}},
        }

    def test_extra_args_settings_path_object_is_read(self, tmp_path: Path) -> None:
        settings_file = tmp_path / "settings.json"
        settings_file.write_text('{"model": "a"}', encoding="utf-8")
        extra_args: Any = {"settings": settings_file}
        cmd = self.command(extra_args=extra_args, sandbox=Sandbox(enabled=True))
        assert json.loads(cmd[cmd.index("--settings") + 1])["model"] == "a"

    def test_extra_args_settings_that_cannot_be_loaded_raise(self, tmp_path: Path) -> None:
        with pytest.raises(CLIConnectionError, match="Cannot read settings file"):
            self.command(
                extra_args={"settings": str(tmp_path / "missing.json")},
                sandbox=Sandbox(enabled=True),
            )

    def test_valueless_extra_args_settings_is_not_sent(self) -> None:
        cmd = self.command(extra_args={"settings": None}, sandbox=Sandbox(enabled=True))
        assert cmd.count("--settings") == 1
        assert json.loads(cmd[cmd.index("--settings") + 1]) == {"sandbox": {"enabled": True}}

    def test_extra_args_settings_without_sandbox_is_unchanged(self) -> None:
        cmd = self.command(settings='{"model": "a"}', extra_args={"settings": '{"model": "b"}'})
        values = [cmd[i + 1] for i, arg in enumerate(cmd) if arg == "--settings"]
        assert values == ['{"model": "a"}', '{"model": "b"}']

    def test_extra_args_settings_with_initialize_delivery(self) -> None:
        options = ClaudeAgentOptions(
            cli_path="/usr/bin/claude",
            extra_args={"settings": '{"model": "a", "sandbox": {"enabled": false}}'},
            sandbox=Sandbox(enabled=True),
            settings_delivery="initialize",
        )
        cmd = to_cli_args(options)
        assert "--settings" not in cmd
        assert "--initialize-fields=settings" in cmd
        assert options.initialize_settings() == {
            "model": "a",
            "sandbox": {"enabled": True},
        }
