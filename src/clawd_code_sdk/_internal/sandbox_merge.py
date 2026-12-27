"""Security-aware merging of ``ClaudeAgentOptions.sandbox`` into ``settings``.

Ported from upstream ``claude-agent-sdk-python`` commits ``8411d8e`` and ``18ae38e``.
"""

import os
from pathlib import Path
import platform
import re
from typing import TYPE_CHECKING, Any


if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import PurePath

    from clawd_code_sdk.models.options import ClaudeAgentOptions


# Lists in a sandbox block, by dotted path, that the sandbox option adds to
# instead of replacing: the settings' entries come first, then the option's,
# with repeated entries dropped. The option's value replaces every other list,
# since combining an allow-list, `excludedCommands` or an `ignoreViolations`
# entry's list would allow, exempt or hide more than the option chose.
_SANDBOX_COMBINED_LISTS = frozenset({
    "filesystem.denyRead",
    "filesystem.denyWrite",
    "filesystem.deny",
    "filesystem.ask",
    "network.deniedDomains",
    "credentials.files",
    "credentials.envVars",
})

# Nested objects in a sandbox block that the sandbox option replaces whole
# instead of merging key by key. Each describes one ripgrep command or one
# certificate and key pair, so mixing halves from two places would run one
# side's command with the other side's arguments, or pair one side's
# certificate with the other side's key.
_SANDBOX_REPLACED_WHOLE = frozenset({"ripgrep", "network.tlsTerminate"})


def _without_none(value: Any) -> Any:
    """Copy a value from the sandbox option, leaving out every None.

    None means "not set" for every key in the option, at any depth, and a
    None list entry is dropped too. Tuples become lists, so the merge rules
    apply to them.
    """
    if isinstance(value, dict):
        return {k: _without_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list | tuple):
        return [_without_none(item) for item in value if item is not None]
    return value


def _combine_sandbox_lists(base: list[Any], option: list[Any]) -> list[Any]:
    """Return ``base`` followed by ``option``, dropping repeated entries (objects by value)."""
    combined: list[Any] = []
    for entry in [*base, *option]:
        if entry not in combined:
            combined.append(entry)
    return combined


def _merge_sandbox_block(base: Any, option: dict[str, Any], path: str = "") -> dict[str, Any]:
    """Merge the sandbox option over the settings' ``sandbox`` block.

    Nested dicts merge key by key, except the ones in ``_SANDBOX_REPLACED_WHOLE``.
    Any other key the option sets replaces the settings' value, except the
    lists in ``_SANDBOX_COMBINED_LISTS``, which are combined. Keys the option
    leaves out keep the settings' value. A ``base`` that is not a dict counts
    as empty.
    """
    merged: dict[str, Any] = dict(base) if isinstance(base, dict) else {}
    for key, value in option.items():
        key_path = f"{path}.{key}" if path else key
        existing = merged.get(key)
        if (
            key_path in _SANDBOX_COMBINED_LISTS
            and isinstance(existing, list)
            and isinstance(value, list)
        ):
            merged[key] = _combine_sandbox_lists(existing, value)
        elif (
            isinstance(existing, dict)
            and isinstance(value, dict)
            and key_path not in _SANDBOX_REPLACED_WHOLE
        ):
            merged[key] = _merge_sandbox_block(existing, value, key_path)
        else:
            merged[key] = value
    return merged


def _comparable_path(path: str, home: str) -> str:
    """Make a sandbox path normal and lowercase, without ``~`` or ``/**`` at the end."""
    path = re.sub(r"^~(?=$|[\\/])", lambda _: home, path.strip())
    path = os.path.normpath(re.sub(r"([\\/]+\*\*)+[\\/]*$", "/", path))
    return re.sub(r"^//+", "/", path).lower()


def _with_parents(path: str) -> list[Path]:
    return [Path(path), *Path(path).parents]


def _reopens_any(allowed: str, denied_paths: list[str]) -> bool:
    """Whether Claude Code would let ``allowed`` re-open one of ``denied_paths``.

    It does for a path at or inside a denied one, and for a wildcard that may
    match something there. Denied paths can have wildcards too. A relative path
    counts too, because Claude Code reads it from a temporary folder.
    """
    folder = re.sub(r"[^\\/]*[*?[].*$", "", allowed, flags=re.DOTALL)
    allowed_paths = _with_parents(folder)
    return any(
        not Path(allowed).root
        or Path(folder).is_relative_to(denied)
        or any(path.full_match(denied) for path in allowed_paths)
        # The folder of a wildcard leads to the denied path.
        or (folder != allowed and any(map(Path(folder).full_match, _with_parents(denied))))
        for denied in denied_paths
    )


def _without_reopening(entries: list[Any], denied: list[str], home: str) -> list[Any]:
    """Return allow entries without the paths that would re-open one of ``denied``.

    An entry is a path or ``{"path": path or list of paths}``. One left without paths is dropped.
    """
    # pathlib knows only [!a], not [^a].
    denied_paths = [_comparable_path(path, home).replace("[^", "[!") for path in denied]
    kept: list[Any] = []
    for entry in entries:
        paths = _list_at(entry, "path") or [entry.get("path") if isinstance(entry, dict) else entry]
        remaining = [
            p
            for p in paths
            if not isinstance(p, str) or not _reopens_any(_comparable_path(p, home), denied_paths)
        ]
        if remaining == paths:
            kept.append(entry)
        elif remaining:
            kept.append({**entry, "path": remaining})
    return kept


def _closed_to_reads(filesystem: dict[str, Any]) -> list[str]:
    """Return the paths that a sandbox ``filesystem`` block keeps commands from reading.

    Claude Code lets ``allowRead`` re-open them, also those in ``deny`` and ``ask``.
    """
    paths = [*_list_at(filesystem, "denyRead")]
    for entry in [*_list_at(filesystem, "deny"), *_list_at(filesystem, "ask")]:
        if not isinstance(entry, dict):
            paths.append(entry)
        elif entry.get("access") != "write":
            path = entry.get("path")
            paths += path if isinstance(path, list) else [path]
    return [path for path in paths if isinstance(path, str)]


def resolve_home(env: Mapping[str, str]) -> str:
    """Return the home directory that Claude Code expands ``~`` to."""
    home_variable = "USERPROFILE" if os.name == "nt" else "HOME"
    # Unlike Path.home(), expanduser doesn't raise without a home folder.
    return os.fsdecode(env.get(home_variable) or os.path.expanduser("~"))  # noqa: PTH111


def merge_sandbox_settings(base: Any, sandbox: dict[str, Any], home: str) -> dict[str, Any]:
    """Combine the settings' ``sandbox`` block with the sandbox option.

    ``sandbox`` is not mutated; ``base`` was parsed/dumped for this call.
    ``home`` is what ``~`` stands for.
    """
    option = _without_none(sandbox)
    merged = _merge_sandbox_block(base, option)

    option_filesystem = option.get("filesystem")
    credentials = option.get("credentials")
    files = credentials.get("files") if isinstance(credentials, dict) else None
    preset = credentials.get("preset") if isinstance(credentials, dict) else None
    # Entries with mode "mask" count too: Claude Code denies reads instead when
    # it can't mask the path, such as a directory, a glob or a binary file.
    configures_filesystem = (
        "filesystem" in option
        or preset == "standard"
        or (isinstance(files, list) and len(files) > 0)
    )
    sets_disabled = isinstance(option_filesystem, dict) and "disabled" in option_filesystem
    merged_filesystem = merged.get("filesystem")
    # Claude Code would otherwise turn off filesystem isolation and its denies.
    if (
        configures_filesystem
        and not sets_disabled
        and isinstance(merged_filesystem, dict)
        and merged_filesystem.get("disabled") is True
    ):
        del merged_filesystem["disabled"]

    if isinstance(option_filesystem, dict) and isinstance(merged_filesystem, dict):
        # Two names for one list, so setting either replaces both.
        for key, other in (("allow", "allowWrite"), ("allowWrite", "allow")):
            if key in option_filesystem and other not in option_filesystem:
                merged_filesystem.pop(other, None)

        # What allows writes also allows reads in a denyRead, but not in a deny or ask.
        deny_read = [p for p in _list_at(option_filesystem, "denyRead") if isinstance(p, str)]
        for key, denied in (
            ("allowRead", _closed_to_reads(option_filesystem)),
            ("allow", deny_read),
            ("allowWrite", deny_read),
        ):
            entries = merged_filesystem.get(key)
            if key not in option_filesystem and denied and isinstance(entries, list):
                merged_filesystem[key] = _without_reopening(entries, denied, home)

    option_network = option.get("network")
    merged_network = merged.get("network")
    if isinstance(option_network, dict) and isinstance(merged_network, dict):
        denied = option_network.get("deniedDomains")
        # Traffic to the settings' own proxy would otherwise skip these lists.
        if (
            "allowedDomains" in option_network
            or (isinstance(denied, list) and len(denied) > 0)
            or option_network.get("strictAllowlist") is True
        ):
            for port in ("httpProxyPort", "socksProxyPort"):
                if port not in option_network:
                    merged_network.pop(port, None)

    return merged


def rule_path(path: PurePath) -> str:
    """Spell an absolute path as permission rules do: //home/a, or C:/a on Windows."""
    pattern = re.sub(r"^/+", "//", path.as_posix())
    # Escaped once for the gitignore-style pattern, then for the Tool(...) around it.
    pattern = re.sub(r"[\\*]", r"\\\g<0>", pattern).replace("[", "[[]")
    return re.sub(r"[\\()]", r"\\\g<0>", pattern)


def _append_setting(settings: dict[str, Any], key_path: str, entry: str) -> None:
    """Add to the list at a dotted path, creating what is missing or None.

    Adds nothing if a value on the path has another type: Claude Code reports that.
    """
    keys = key_path.split(".")
    node: Any = settings
    for depth, key in enumerate(keys, start=1):
        expected: type[list[Any] | dict[str, Any]] = list if depth == len(keys) else dict
        if node.get(key) is None:
            node[key] = expected()
        node = node[key]
        if not isinstance(node, expected):
            return
    node.append(entry)


def _extra_arg_value(extra_args: Mapping[str, str | Path | None], flag: str) -> str | Path | None:
    """Return the value of ``--flag`` from ``extra_args``, supporting ``flag=value`` keys."""
    if flag in extra_args:
        return extra_args[flag]
    prefix = f"{flag}="
    for key, value in extra_args.items():
        if key.startswith(prefix) and value is None:
            return key[len(prefix) :]
    return None


def _starts_in_bypass_mode(settings: dict[str, Any], options: ClaudeAgentOptions) -> bool:
    """Whether the options or settings start the session in bypassPermissions mode."""
    if "dangerously-skip-permissions" in options.extra_arg_flags():
        return True
    mode = _extra_arg_value(options.extra_args, "permission-mode") or options.permission_mode
    permissions = settings.get("permissions")
    if not mode and isinstance(permissions, dict):
        mode = permissions.get("defaultMode")
    return mode == "bypassPermissions"


def protect_settings_file(
    settings: dict[str, Any], file: Path, options: ClaudeAgentOptions
) -> None:
    """Keep sandboxed commands from writing the file, and require approval to edit it."""
    # Claude Code does this itself only when it is given the file's path.
    _append_setting(settings, "sandbox.filesystem.denyWrite", str(file))
    # An ask rule would also apply in bypassPermissions mode, where Claude Code
    # doesn't require approval.
    if not _starts_in_bypass_mode(settings, options):
        _append_setting(settings, "permissions.ask", f"Edit({rule_path(file)})")


def _list_at(node: Any, *keys: str) -> list[Any]:
    """Return the list under these nested keys, or an empty one if there is none."""
    for key in keys:
        node = node.get(key) if isinstance(node, dict) else None
    return node if isinstance(node, list) else []


def make_paths_absolute(settings: dict[str, Any], folder: Path, sandbox: Any) -> None:
    """Rewrite, in place, the paths that are relative to a settings file's folder.

    Those that could re-open a path that the sandbox option keeps from being read are dropped.
    """
    # In settings sent as JSON text, Claude Code resolves them from a temporary folder.
    # Made absolute, an allowed path could reach a denied one, and through a link
    # no check would see it.
    option_filesystem = _without_none(sandbox).get("filesystem")
    if not isinstance(option_filesystem, dict):
        option_filesystem = {}
    drop_reads = bool(_closed_to_reads(option_filesystem))
    # What allows writes also allows reads in a denyRead, but not in a deny or ask.
    drop_writes = bool(_list_at(option_filesystem, "denyRead"))

    def absolute_path(path: Any) -> Any:
        if not isinstance(path, str):
            return path
        stripped = path.strip()
        # Claude Code expands a leading ~, and on Windows variables like %APPDATA%.
        expanded = r"~($|[\\/])|%\w+%" if platform.system() == "Windows" else "~($|/)"
        if Path(stripped).anchor or re.match(expanded, stripped):
            return path
        return f"{folder}{os.sep}{stripped}"

    def absolute_entry(entry: Any) -> Any:
        # A path, or {"path": path or list of paths, ...}.
        if not isinstance(entry, dict) or "path" not in entry:
            return absolute_path(entry)
        path = entry["path"]
        if isinstance(path, list):
            return {**entry, "path": [absolute_path(item) for item in path]}
        return {**entry, "path": absolute_path(path)}

    def absolute_rule(rule: Any) -> Any:
        # In a rule, /a starts from the file's folder, and //a is absolute.
        if isinstance(rule, str) and re.match(r"(Read|Edit)\(/(?!/)", rule):
            return rule.replace("(", f"({rule_path(folder)}", 1)
        return rule

    for keys, absolute, drop in [
        (("sandbox", "filesystem", "allowRead"), absolute_path, drop_reads),
        (("sandbox", "filesystem", "allowWrite"), absolute_path, drop_writes),
        (("sandbox", "filesystem", "denyRead"), absolute_path, False),
        (("sandbox", "filesystem", "denyWrite"), absolute_path, False),
        (("sandbox", "filesystem", "allow"), absolute_entry, drop_writes),
        (("sandbox", "filesystem", "deny"), absolute_entry, False),
        (("sandbox", "filesystem", "ask"), absolute_entry, False),
        (("permissions", "allow"), absolute_rule, drop_writes),
        (("permissions", "ask"), absolute_rule, False),
        (("permissions", "deny"), absolute_rule, False),
    ]:
        entries = _list_at(settings, *keys)
        if drop:
            for entry in entries:
                if paths := _list_at(entry, "path"):
                    # Without its relative paths, or as it is (and dropped) if it has no others
                    entry["path"] = [p for p in paths if absolute_path(p) == p] or paths
            entries[:] = [entry for entry in entries if absolute(entry) == entry]
        else:
            entries[:] = map(absolute, entries)
    for entry in _list_at(settings, "sandbox", "credentials", "files"):
        if isinstance(entry, dict) and "path" in entry:
            entry["path"] = absolute_path(entry["path"])
