"""Claude Code built-in tool descriptors."""

from clawd_code_sdk.models.tools.ask_user_question import AskUserQuestionTool
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool, ClaudeCodeToolKind
from clawd_code_sdk.models.tools.bash import BashTool
from clawd_code_sdk.models.tools.bash_output import BashOutputTool
from clawd_code_sdk.models.tools.enter_plan_mode import EnterPlanModeTool
from clawd_code_sdk.models.tools.enter_worktree import EnterWorktreeTool
from clawd_code_sdk.models.tools.exit_plan_mode import ExitPlanModeTool
from clawd_code_sdk.models.tools.exit_worktree import ExitWorktreeTool
from clawd_code_sdk.models.tools.file_edit import FileEditTool
from clawd_code_sdk.models.tools.file_read import FileReadTool
from clawd_code_sdk.models.tools.file_write import FileWriteTool
from clawd_code_sdk.models.tools.glob import GlobTool
from clawd_code_sdk.models.tools.grep import GrepTool
from clawd_code_sdk.models.tools.kill_bash import KillBashTool
from clawd_code_sdk.models.tools.list_mcp_resources import ListMcpResourcesTool
from clawd_code_sdk.models.tools.notebook_edit import NotebookEditTool
from clawd_code_sdk.models.tools.read_mcp_resource import ReadMcpResourceTool
from clawd_code_sdk.models.tools.skill import SkillTool
from clawd_code_sdk.models.tools.task import TaskTool
from clawd_code_sdk.models.tools.todo_write import TodoWriteTool
from clawd_code_sdk.models.tools.tool_search import ToolSearchTool
from clawd_code_sdk.models.tools.web_fetch import WebFetchTool
from clawd_code_sdk.models.tools.web_search import WebSearchTool

ClaudeCodeTool = (
    AskUserQuestionTool
    | BashTool
    | BashOutputTool
    | EnterPlanModeTool
    | EnterWorktreeTool
    | ExitPlanModeTool
    | ExitWorktreeTool
    | FileEditTool
    | FileReadTool
    | FileWriteTool
    | GlobTool
    | GrepTool
    | KillBashTool
    | ListMcpResourcesTool
    | NotebookEditTool
    | ReadMcpResourceTool
    | SkillTool
    | TaskTool
    | TodoWriteTool
    | ToolSearchTool
    | WebFetchTool
    | WebSearchTool
)
"""Union of all Claude Code built-in tool descriptors."""

__all__ = [
    "AskUserQuestionTool",
    "BaseClaudeCodeTool",
    "BashOutputTool",
    "BashTool",
    "ClaudeCodeTool",
    "ClaudeCodeToolKind",
    "EnterPlanModeTool",
    "EnterWorktreeTool",
    "ExitPlanModeTool",
    "ExitWorktreeTool",
    "FileEditTool",
    "FileReadTool",
    "FileWriteTool",
    "GlobTool",
    "GrepTool",
    "KillBashTool",
    "ListMcpResourcesTool",
    "NotebookEditTool",
    "ReadMcpResourceTool",
    "SkillTool",
    "TaskTool",
    "TodoWriteTool",
    "ToolSearchTool",
    "WebFetchTool",
    "WebSearchTool",
]
