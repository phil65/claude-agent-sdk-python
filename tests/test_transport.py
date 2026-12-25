"""Tests for Claude SDK transport layer."""

import json
import os
from pathlib import Path
import sys
from unittest.mock import MagicMock, patch
import uuid

import anyio
import pytest

from clawd_code_sdk._errors import CLIConnectionError, CLINotFoundError
from clawd_code_sdk._internal.transport.subprocess_cli import SubprocessCLITransport, find_cli
from clawd_code_sdk.models import (
    AgentDefinition,
    ClaudeAgentOptions,
    ClaudeCodeSettings,
    McpHttpServerConfig,
    McpSdkServerConfigWithInstance,
    McpSSEServerConfig,
    McpStdioServerConfig,
    Permissions,
    Sandbox,
    SandboxNetwork,
)


class TestSubprocessCLITransport:
    """Test subprocess transport implementation."""

    @staticmethod
    def _make_transport(options: ClaudeAgentOptions | None = None) -> SubprocessCLITransport:
        """Create a transport with a dummy CLI path for unit testing."""
        transport = SubprocessCLITransport(options=options)
        if transport._cli_path is None:
            transport._cli_path = "/usr/bin/claude"
        return transport

    def test_find_cli_not_found(self):
        """Test CLI not found error during connect()."""
        find_cli.cache_clear()

        transport = SubprocessCLITransport()

        async def _test():
            with (
                patch("shutil.which", return_value=None),
                patch("pathlib.Path.exists", return_value=False),
                pytest.raises(CLINotFoundError) as exc_info,
            ):
                await transport.connect()

            assert "Claude Code not found" in str(exc_info.value)

        anyio.run(_test)

    def test_build_command_system_prompt_not_in_cli_args(self):
        """Test that system prompt is not passed as CLI arg (sent via initialize request)."""
        for system_prompt in [
            "Be helpful",
            {"type": "preset", "preset": "claude_code"},
            {"type": "preset", "preset": "claude_code", "append": "Be concise."},
        ]:
            opts = ClaudeAgentOptions(system_prompt=system_prompt)
            transport = self._make_transport(options=opts)
            cmd = transport._build_command()
            assert "--system-prompt" not in cmd
            assert "--append-system-prompt" not in cmd

    def test_build_command_with_options(self):
        """Test building CLI command with options."""
        transport = self._make_transport(
            options=ClaudeAgentOptions(
                allowed_tools=["Read", "Write"],
                disallowed_tools=["Bash"],
                model="claude-sonnet-4-5",
                permission_mode="acceptEdits",
                max_turns=5,
            ),
        )

        cmd = transport._build_command()
        assert "--allowedTools=Read,Write" in cmd
        assert "--disallowedTools=Bash" in cmd
        assert "--model=claude-sonnet-4-5" in cmd
        assert "--permission-mode=acceptEdits" in cmd
        assert "--max-turns=5" in cmd

    def test_connect_close(self):
        """Test connect and close lifecycle with graceful stdin-EOF exit."""

        async def _test():
            transport = SubprocessCLITransport(options=ClaudeAgentOptions(cli_path=sys.executable))
            cmd = [sys.executable, "-c", "import sys; sys.stdin.read()"]
            with patch.object(transport, "_build_command", return_value=cmd):
                await transport.connect()
                channel = transport._channel
                assert channel is not None
                assert transport.is_ready()
                await transport.close()
                # Process should exit gracefully on stdin EOF without needing SIGTERM
                assert channel.returncode == 0
                assert transport._channel is None
                assert not transport.is_ready()

        anyio.run(_test)

    def test_connect_with_nonexistent_cli(self):
        """Test that connect raises CLINotFoundError when cli_path doesn't exist."""

        async def _test():
            opts = ClaudeAgentOptions(cli_path="/this/cli/does/not/exist")
            transport = SubprocessCLITransport(options=opts)
            with pytest.raises(CLINotFoundError) as exc_info:
                await transport.connect()

            assert "/this/cli/does/not/exist" in str(exc_info.value)

        anyio.run(_test)

    def test_connect_with_nonexistent_cwd(self):
        """Test that connect raises CLIConnectionError when cwd doesn't exist."""

        async def _test():
            opts = ClaudeAgentOptions(cwd="/this/directory/does/not/exist")
            transport = self._make_transport(options=opts)
            with pytest.raises(CLIConnectionError) as exc_info:
                await transport.connect()

            assert "/this/directory/does/not/exist" in str(exc_info.value)

        anyio.run(_test)

    def test_build_command_with_settings_file(self):
        """Test building CLI command with settings as file path."""
        opts = ClaudeAgentOptions(settings="/path/to/settings.json")
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        assert "--settings" in cmd
        assert "/path/to/settings.json" in cmd

    def test_build_command_with_settings_model(self):
        """Test building CLI command with settings as ClaudeCodeSettings (argv delivery)."""
        settings = ClaudeCodeSettings(permissions=Permissions(allow=["Bash(ls:*)"]))
        opts = ClaudeAgentOptions(settings=settings, settings_delivery="argv")
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        assert "--settings" in cmd
        settings_idx = cmd.index("--settings")
        parsed = json.loads(cmd[settings_idx + 1])
        assert parsed["permissions"] == {"allow": ["Bash(ls:*)"]}

    def test_settings_go_in_the_initialize_request_by_default(self):
        """Inline settings (and env secrets) stay off argv by default."""
        settings = ClaudeCodeSettings.model_validate({"env": {"API_TOKEN": "s3cret"}})
        opts = ClaudeAgentOptions(settings=settings)
        cmd = self._make_transport(options=opts)._build_command()
        assert "--await-initialize" in cmd
        assert "--initialize-fields=settings" in cmd
        assert "--settings" not in cmd
        assert "s3cret" not in " ".join(cmd)
        assert opts.initialize_settings() == {"env": {"API_TOKEN": "s3cret"}}

    def test_build_command_with_extra_args(self):
        """Test building CLI command with extra_args for future flags."""
        args = {"new-flag": "value", "boolean-flag": None, "another-option": "test-value"}
        opts = ClaudeAgentOptions(extra_args=args)
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        cmd_str = " ".join(cmd)
        # Check flags with values
        assert "--new-flag value" in cmd_str
        assert "--another-option test-value" in cmd_str
        # Check boolean flag (no value)
        assert "--boolean-flag" in cmd
        # Make sure boolean flag doesn't have a value after it
        boolean_idx = cmd.index("--boolean-flag")
        # Either it's the last element or the next element is another flag
        assert boolean_idx == len(cmd) - 1 or cmd[boolean_idx + 1].startswith("--")

    def test_build_command_with_mcp_servers(self):
        """Test building CLI command with mcp_servers option."""
        mcp_servers = {
            "test-server": McpStdioServerConfig(
                command="/path/to/server",
                args=["--option", "value"],
            )
        }
        opts = ClaudeAgentOptions(mcp_servers=mcp_servers, mcp_servers_delivery="argv")
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        assert "--await-initialize" not in cmd
        # Find the --mcp-config flag and its value
        assert "--mcp-config" in cmd
        mcp_idx = cmd.index("--mcp-config")
        mcp_config_value = cmd[mcp_idx + 1]
        # Parse the JSON and verify structure
        config = json.loads(mcp_config_value)
        assert "mcpServers" in config
        server = config["mcpServers"]["test-server"]
        assert server["command"] == "/path/to/server"
        assert server["args"] == ["--option", "value"]

    def test_mcp_servers_go_in_the_initialize_request_by_default(self):
        """Server env and headers stay off the command line; SDK servers keep their entry."""
        secret_env = {"TOKEN": "s3cret"}
        mcp_servers = {
            "stdio": McpStdioServerConfig(command="/srv", env=secret_env),
            "web": McpHttpServerConfig(url="https://mcp.test", headers={"auth": "s3cret"}),
            "local": McpSdkServerConfigWithInstance(name="local", instance=MagicMock()),
        }
        opts = ClaudeAgentOptions(mcp_servers=mcp_servers)
        cmd = self._make_transport(options=opts)._build_command()
        assert "--await-initialize" in cmd
        assert "s3cret" not in " ".join(cmd)
        argv = json.loads(cmd[cmd.index("--mcp-config") + 1])["mcpServers"]
        assert argv == {"local": {"type": "sdk", "name": "local"}}
        sent = opts.initialize_mcp_servers()
        assert sent is not None
        assert sent["stdio"]["env"] == secret_env
        assert sent["web"] == {
            "type": "http",
            "url": "https://mcp.test",
            "headers": {"auth": "s3cret"},
        }

    def test_sdk_url_and_sdk_only_servers_stay_on_the_command_line(self):
        stdio = {"stdio": McpStdioServerConfig(command="/srv")}
        opts = ClaudeAgentOptions(mcp_servers=stdio, extra_args={"sdk-url": "wss://x"})
        cmd = self._make_transport(options=opts)._build_command()
        assert "--await-initialize" not in cmd
        assert "stdio" in json.loads(cmd[cmd.index("--mcp-config") + 1])["mcpServers"]
        local = {"local": McpSdkServerConfigWithInstance(name="local", instance=MagicMock())}
        opts = ClaudeAgentOptions(mcp_servers=local)
        cmd = self._make_transport(options=opts)._build_command()
        assert "--await-initialize" not in cmd
        assert opts.initialize_mcp_servers() is None

    def test_build_command_with_mcp_servers_as_file_path(self):
        """Test building CLI command with mcp_servers as file path."""
        # Test with string path
        string_path = "/path/to/mcp-config.json"
        opts = ClaudeAgentOptions(mcp_servers=string_path)
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        assert "--mcp-config" in cmd
        mcp_idx = cmd.index("--mcp-config")
        assert cmd[mcp_idx + 1] == string_path
        # Test with Path object
        path_obj = Path("/path/to/mcp-config.json")
        opts = ClaudeAgentOptions(mcp_servers=path_obj)
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        assert "--mcp-config" in cmd
        mcp_idx = cmd.index("--mcp-config")
        # Path object gets converted to string, compare with str(path_obj)
        assert cmd[mcp_idx + 1] == str(path_obj)

    def test_build_command_with_mcp_servers_as_json_string(self):
        """Test building CLI command with mcp_servers as JSON string."""
        json_config = '{"mcpServers": {"server": {"type": "stdio", "command": "test"}}}'
        opts = ClaudeAgentOptions(mcp_servers=json_config)
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        assert "--mcp-config" in cmd
        mcp_idx = cmd.index("--mcp-config")
        assert cmd[mcp_idx + 1] == json_config

    @staticmethod
    async def _capture_subprocess_env(options: ClaudeAgentOptions) -> dict[str, str]:
        """Spawn a real Python child via SubprocessCLITransport and return its os.environ."""
        transport = SubprocessCLITransport(options=options)
        cmd = [sys.executable, "-c", "import json, os; print(json.dumps(dict(os.environ)))"]
        with patch.object(transport, "_build_command", return_value=cmd):
            await transport.connect()
            try:
                messages = [msg async for msg in transport.read_messages()]
            finally:
                await transport.close()
        assert len(messages) == 1
        return messages[0]

    def test_env_vars_passed_to_subprocess(self):
        """Test that custom environment variables are passed to the subprocess."""

        async def _test():
            test_value = f"test-{uuid.uuid4().hex[:8]}"
            options = ClaudeAgentOptions(cli_path=sys.executable, env={"MY_TEST_VAR": test_value})
            env_passed = await self._capture_subprocess_env(options)
            assert env_passed["MY_TEST_VAR"] == test_value
            assert env_passed["CLAUDE_CODE_ENTRYPOINT"] == "sdk-py"
            if "PATH" in os.environ:
                assert env_passed["PATH"] == os.environ["PATH"]

        anyio.run(_test)

    def test_claudecode_env_var_is_filtered(self, monkeypatch: pytest.MonkeyPatch):
        """Test that CLAUDECODE env var is filtered from subprocess to prevent nesting detection."""
        monkeypatch.setenv("CLAUDECODE", "1")

        async def _test():
            options = ClaudeAgentOptions(cli_path=sys.executable)
            env_passed = await self._capture_subprocess_env(options)
            assert "CLAUDECODE" not in env_passed
            assert env_passed["CLAUDE_CODE_ENTRYPOINT"] == "sdk-py"

        anyio.run(_test)

    def test_claudecode_can_be_explicitly_set(self, monkeypatch: pytest.MonkeyPatch):
        """Test that CLAUDECODE can be explicitly set via options env if needed."""
        monkeypatch.setenv("CLAUDECODE", "1")

        async def _test():
            options = ClaudeAgentOptions(cli_path=sys.executable, env={"CLAUDECODE": "1"})
            env_passed = await self._capture_subprocess_env(options)
            assert env_passed["CLAUDECODE"] == "1"

        anyio.run(_test)

    @pytest.mark.skipif(sys.platform == "win32", reason="`user` is POSIX-only (ignored on Windows)")
    def test_connect_as_different_user(self):
        """Test connect forwards user to StdioChannel.spawn on POSIX."""

        async def _test():
            options = ClaudeAgentOptions(user="claude")
            with patch(
                "clawd_code_sdk._internal.transport.subprocess_cli.StdioChannel.spawn"
            ) as mock_spawn:
                mock_spawn.return_value = MagicMock()
                transport = self._make_transport(options=options)
                await transport.connect()
                assert mock_spawn.call_count == 1
                assert mock_spawn.call_args.kwargs["user"] == "claude"

        anyio.run(_test)

    def test_build_command_with_sandbox_only(self):
        """Test building CLI command with sandbox settings (no existing settings)."""
        sandbox = Sandbox(
            enabled=True,
            auto_allow_bash_if_sandboxed=True,
            network=SandboxNetwork(
                allow_local_binding=True,
                allow_unix_sockets=["/var/run/docker.sock"],
            ),
        )
        opts = ClaudeAgentOptions(sandbox=sandbox, settings_delivery="argv")
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        # Should have --settings with sandbox merged in
        assert "--settings" in cmd
        settings_idx = cmd.index("--settings")
        settings_value = cmd[settings_idx + 1]
        # Parse and verify
        parsed = json.loads(settings_value)
        assert "sandbox" in parsed
        assert parsed["sandbox"]["enabled"] is True
        assert parsed["sandbox"]["autoAllowBashIfSandboxed"] is True
        assert parsed["sandbox"]["network"]["allowLocalBinding"] is True
        assert parsed["sandbox"]["network"]["allowUnixSockets"] == ["/var/run/docker.sock"]

    def test_build_command_with_sandbox_and_settings_model(self):
        """Test building CLI command with sandbox merged into ClaudeCodeSettings."""
        settings = ClaudeCodeSettings(
            permissions=Permissions(allow=["Bash(ls:*)"]),
        )
        sandbox = Sandbox(enabled=True, excluded_commands=["git", "docker"])
        opts = ClaudeAgentOptions(settings=settings, sandbox=sandbox, settings_delivery="argv")
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        # Should have merged settings
        assert "--settings" in cmd
        settings_idx = cmd.index("--settings")
        settings_value = cmd[settings_idx + 1]
        parsed = json.loads(settings_value)
        # Original settings should be preserved
        assert parsed["permissions"] == {"allow": ["Bash(ls:*)"]}
        # Sandbox should be merged in
        assert "sandbox" in parsed
        assert parsed["sandbox"]["enabled"] is True
        assert parsed["sandbox"]["excludedCommands"] == ["git", "docker"]

    def test_build_command_with_settings_file_and_no_sandbox(self):
        """Test that settings file path is passed through when no sandbox."""
        opts = ClaudeAgentOptions(settings="/path/to/settings.json")
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        # Should pass path directly, not parse it
        assert "--settings" in cmd
        settings_idx = cmd.index("--settings")
        assert cmd[settings_idx + 1] == "/path/to/settings.json"

    def test_build_command_sandbox_minimal(self):
        """Test sandbox with minimal configuration."""
        sandbox = Sandbox(enabled=True)
        opts = ClaudeAgentOptions(sandbox=sandbox, settings_delivery="argv")
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        assert "--settings" in cmd
        settings_idx = cmd.index("--settings")
        settings_value = cmd[settings_idx + 1]
        parsed = json.loads(settings_value)
        # Only what was set: schema defaults would override the user's settings files
        assert parsed == {"sandbox": {"enabled": True}}

    def test_sandbox_network_config(self):
        """Test sandbox with full network configuration."""
        sandbox = Sandbox(
            enabled=True,
            network=SandboxNetwork(
                allow_unix_sockets=["/tmp/ssh-agent.sock"],
                allow_all_unix_sockets=False,
                allow_local_binding=True,
                http_proxy_port=8080,
                socks_proxy_port=8081,
            ),
        )
        opts = ClaudeAgentOptions(sandbox=sandbox, settings_delivery="argv")
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        settings_idx = cmd.index("--settings")
        settings_value = cmd[settings_idx + 1]
        parsed = json.loads(settings_value)
        network = parsed["sandbox"]["network"]
        assert network["allowUnixSockets"] == ["/tmp/ssh-agent.sock"]
        assert network["allowAllUnixSockets"] is False
        assert network["allowLocalBinding"] is True
        assert network["httpProxyPort"] == 8080
        assert network["socksProxyPort"] == 8081

    def test_build_command_with_tools_array(self):
        """Test building CLI command with tools as array of tool names."""
        opts = ClaudeAgentOptions(tools=["Read", "Edit", "Bash"])
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        assert "--tools=Read,Edit,Bash" in cmd

    def test_build_command_with_tools_empty_array(self):
        """Test building CLI command with tools as empty array (disables all tools)."""
        opts = ClaudeAgentOptions(tools=[])
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        assert "--tools=" in cmd

    def test_build_command_with_tools_preset(self):
        """Test building CLI command with tools preset."""
        opts = ClaudeAgentOptions(tools={"type": "preset", "preset": "claude_code"})
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        assert "--tools=default" in cmd

    def test_build_command_without_tools(self):
        """Test building CLI command without tools option (default None)."""
        transport = self._make_transport()
        cmd = transport._build_command()
        assert not any(arg.startswith("--tools") for arg in cmd)

    async def test_concurrent_writes_are_serialized(self):
        """Test that concurrent write() calls are serialized without interleaving.

        When parallel subagents invoke MCP tools, they trigger concurrent write()
        calls. StdioChannel serializes enqueued frames atomically on its Rust
        writer queue so every JSON line arrives intact.
        """
        echo_code = "import sys\nfor line in sys.stdin:\n    print(line, end='', flush=True)\n"
        transport = SubprocessCLITransport(options=ClaudeAgentOptions(cli_path=sys.executable))
        num_writes = 25
        errors: list[Exception] = []
        with patch.object(
            transport, "_build_command", return_value=[sys.executable, "-c", echo_code]
        ):
            await transport.connect()
            try:

                async def do_write(i: int):
                    try:
                        payload = json.dumps({"msg": i, "pad": "x" * 2048}) + "\n"
                        await transport.write(payload)
                    except Exception as e:
                        errors.append(e)

                async with anyio.create_task_group() as tg:
                    for i in range(num_writes):
                        tg.start_soon(do_write, i)

                await transport.end_input()
                messages = [msg async for msg in transport.read_messages()]
            finally:
                await transport.close()

        assert errors == []
        assert len(messages) == num_writes
        assert {msg["msg"] for msg in messages} == set(range(num_writes))
        assert all(len(msg["pad"]) == 2048 for msg in messages)

    async def test_end_input_half_closes_stdin_and_blocks_further_writes(self):
        """end_input() closes stdin (sending EOF) while stdout remains readable."""
        code = (
            "import json, sys\n"
            "lines = [json.loads(line) for line in sys.stdin if line.strip()]\n"
            "print(json.dumps({'received': len(lines)}), flush=True)\n"
        )
        transport = SubprocessCLITransport(options=ClaudeAgentOptions(cli_path=sys.executable))
        with patch.object(transport, "_build_command", return_value=[sys.executable, "-c", code]):
            await transport.connect()
            try:
                await transport.write('{"n": 1}\n{"n": 2}\n')
                await transport.end_input()

                with pytest.raises(CLIConnectionError, match="not ready for writing"):
                    await transport.write('{"n": 3}\n')

                messages = [msg async for msg in transport.read_messages()]
            finally:
                await transport.close()

        assert messages == [{"received": 2}]

    def test_build_command_agents_always_via_initialize(self):
        """Test that --agents is NEVER passed via CLI.

        Matching TypeScript SDK behavior, agents are always sent via the
        initialize request through stdin, regardless of prompt type.
        """
        agents = {
            "test-agent": AgentDefinition(
                description="A test agent",
                prompt="You are a test agent",
            )
        }
        # Test with string prompt
        opts = ClaudeAgentOptions(agents=agents)
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        assert "--agents" not in cmd
        assert "--input-format" in cmd
        assert "stream-json" in cmd

        # Verify same behavior with different options
        transport2 = self._make_transport(options=ClaudeAgentOptions(agents=agents))
        cmd2 = transport2._build_command()
        assert "--agents" not in cmd2
        assert "--input-format" in cmd2
        assert "stream-json" in cmd2

    def test_build_command_always_uses_streaming(self):
        """Test that streaming mode is always used, even for string prompts.

        Matching TypeScript SDK behavior, we always use --input-format stream-json
        so that agents and other large configs can be sent via initialize request.
        """
        # String prompt should still use streaming
        transport = self._make_transport()
        cmd = transport._build_command()
        assert "--input-format" in cmd
        assert "stream-json" in cmd
        assert "--print" not in cmd

    def test_build_command_large_agents_work(self):
        """Test that large agent definitions work without size limits.

        Since agents are sent via initialize request through stdin,
        there are no ARG_MAX or command line length limits.
        """
        # Create a large agent definition (50KB prompt)
        large_prompt = "x" * 50000
        agents = {"large-agent": AgentDefinition(description="A large agent", prompt=large_prompt)}
        opts = ClaudeAgentOptions(agents=agents)
        transport = self._make_transport(options=opts)
        cmd = transport._build_command()
        # --agents should not be in command (sent via initialize)
        assert "--agents" not in cmd
        # No @filepath references should exist
        cmd_str = " ".join(cmd)
        assert "@" not in cmd_str

    def test_agent_definition_memory_field_serialization(self):
        """Test that AgentDefinition memory field is included in serialization.

        The memory field controls persistent cross-session learning for subagents.
        When set, it should appear in the serialized dict sent via initialize.
        When None (default), it should be omitted.
        """
        # memory=None (default) should be omitted from serialized output
        agent_no_memory = AgentDefinition(
            description="Agent without memory",
            prompt="You are a test agent",
        )
        serialized = agent_no_memory.to_wire()
        assert "memory" not in serialized
        assert serialized == {
            "description": "Agent without memory",
            "prompt": "You are a test agent",
        }
        # memory="user" should be included
        agent_user_memory = AgentDefinition(
            description="Agent with user memory",
            prompt="You remember things per-user",
            memory="user",
        )
        serialized = agent_user_memory.to_wire()
        assert serialized["memory"] == "user"
        # memory="project" should be included
        agent_project_memory = AgentDefinition(
            description="Agent with project memory",
            prompt="You remember things per-project",
            memory="project",
        )
        serialized = agent_project_memory.to_wire()
        assert serialized["memory"] == "project"
        # memory="local" should be included
        agent_local_memory = AgentDefinition(
            description="Agent with local memory",
            prompt="You remember things locally",
            memory="local",
        )
        serialized = agent_local_memory.to_wire()
        assert serialized["memory"] == "local"

    def test_agent_definition_memory_field_with_all_fields(self):
        """Test that memory field works alongside all other AgentDefinition fields."""
        agent = AgentDefinition(
            description="Full agent",
            prompt="You are a full agent",
            tools=["Read", "Write"],
            model="sonnet",
            memory="project",
        )
        serialized = agent.to_wire()
        assert serialized == {
            "description": "Full agent",
            "prompt": "You are a full agent",
            "tools": ["Read", "Write"],
            "model": "sonnet",
            "memory": "project",
        }

    def test_agent_definition_memory_passed_to_query_initialize(self):
        """Test that memory field is included in the initialize request agents dict.

        The Query class serializes agents using to_dict() and filters out None values.
        This test verifies the same logic produces the correct output.
        """
        agents = {
            "memory-agent": AgentDefinition(
                description="Agent with memory",
                prompt="You remember things",
                memory="user",
            ),
            "no-memory-agent": AgentDefinition(
                description="Agent without memory",
                prompt="You forget things",
            ),
        }
        # Replicate the serialization logic from Query.__init__
        agents_dict = {name: agent_def.to_wire() for name, agent_def in agents.items()}
        assert agents_dict["memory-agent"]["memory"] == "user"
        assert "memory" not in agents_dict["no-memory-agent"]

    def test_agent_definition_mcp_servers_field_serialization(self):
        """Test that AgentDefinition mcp_servers field serializes as 'mcpServers'.

        The CLI expects 'mcpServers' as an array of AgentMcpServerSpec.
        When mcp_servers is None (default), it should be omitted entirely.
        A dict input is converted to [{name: config}, ...] array format.
        """
        # mcp_servers=None (default) should be omitted from serialized output
        agent_no_mcp = AgentDefinition(
            description="Agent without MCP servers",
            prompt="You are a test agent",
        )
        serialized = agent_no_mcp.to_wire()
        assert "mcpServers" not in serialized
        assert "mcp_servers" not in serialized
        # Dict-style mcp_servers should serialize as mcpServers array
        agent_with_mcp = AgentDefinition(
            description="Agent with MCP servers",
            prompt="You have MCP tools",
            mcp_servers={
                "git": McpStdioServerConfig(command="uvx", args=["mcp-server-git"]),
            },
        )
        serialized = agent_with_mcp.to_wire()
        assert "mcpServers" in serialized
        assert "mcp_servers" not in serialized
        assert serialized["mcpServers"] == [
            {"git": {"type": "stdio", "command": "uvx", "args": ["mcp-server-git"], "env": {}}},
        ]

    def test_agent_definition_mcp_servers_dict_to_wire(self):
        """Test that dict-style mcp_servers converts to wire array format."""
        agent = AgentDefinition(
            description="Agent with server configs",
            prompt="You have tools",
            mcp_servers={
                "git": McpStdioServerConfig(command="uvx", args=["mcp-server-git"]),
            },
        )
        serialized = agent.to_wire()
        assert serialized["mcpServers"] == [
            {"git": {"type": "stdio", "command": "uvx", "args": ["mcp-server-git"], "env": {}}},
        ]

    def test_agent_definition_mcp_servers_with_all_fields(self):
        """Test that mcp_servers works alongside all other AgentDefinition fields."""
        agent = AgentDefinition(
            description="Full agent",
            prompt="You are a full agent",
            tools=["Read"],
            model="sonnet",
            memory="project",
            mcp_servers={
                "git": McpStdioServerConfig(command="uvx", args=["mcp-server-git"]),
            },
        )
        serialized = agent.to_wire()
        assert serialized == {
            "description": "Full agent",
            "prompt": "You are a full agent",
            "tools": ["Read"],
            "model": "sonnet",
            "memory": "project",
            "mcpServers": [
                {"git": {"type": "stdio", "command": "uvx", "args": ["mcp-server-git"], "env": {}}},
            ],
        }

    def test_agent_definition_mcp_servers_multiple_servers(self):
        """Test that multiple MCP servers serialize as array entries."""
        agent = AgentDefinition(
            description="Multi-MCP agent",
            prompt="You have many tools",
            mcp_servers={
                "git": McpStdioServerConfig(command="uvx", args=["mcp-server-git"]),
                "remote": McpSSEServerConfig(type="sse", url="http://localhost:8080/sse"),
            },
        )
        serialized = agent.to_wire()
        assert "mcpServers" in serialized
        assert len(serialized["mcpServers"]) == 2
        # Each dict entry becomes a separate array element
        assert {
            "git": {"type": "stdio", "command": "uvx", "args": ["mcp-server-git"], "env": {}}
        } in serialized["mcpServers"]
        assert {
            "remote": {"type": "sse", "url": "http://localhost:8080/sse", "headers": {}}
        } in serialized["mcpServers"]


if __name__ == "__main__":
    pytest.main([__file__, "-vv"])
