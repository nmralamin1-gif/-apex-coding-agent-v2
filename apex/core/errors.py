class ApexError(Exception):
    """Base exception for Apex."""


class ConfigurationError(ApexError):
    pass


class DatabaseError(ApexError):
    pass


class ProviderError(ApexError):
    pass


class AgentError(ApexError):
    pass


class ExecutionError(ApexError):
    pass


class ApprovalRequired(ExecutionError):
    pass


class TaskLimitExceeded(AgentError):
    pass


class ToolError(ApexError):
    pass


class ToolNotFoundError(ToolError):
    pass


class ToolValidationError(ToolError):
    pass


class WorkspaceViolation(ToolError):
    pass
