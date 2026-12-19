from apex.execution.registry import ToolRegistry
from apex.execution.workspace import WorkspaceManager
from apex.execution.file_editing_tools import create_file_editing_tools
from apex.execution.filesystem_tools import (
    create_filesystem_tools,
)


def build_tool_registry(workspace_path=None, approval_manager=None):
    workspace = WorkspaceManager(workspace_path)

    registry = ToolRegistry(approval_manager=approval_manager)

    create_filesystem_tools(
        registry,
        workspace,
    )
    create_file_editing_tools(registry, workspace)

    return registry, workspace
