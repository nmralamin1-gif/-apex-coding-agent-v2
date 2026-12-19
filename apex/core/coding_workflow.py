"""Guarded coding workflow coordinator; it does not execute shell commands."""
from enum import Enum
class WorkflowState(str,Enum):
    INSPECT='inspect'; PLANNED='planned'; AWAITING_APPROVAL='awaiting_approval'; EDITING='editing'; REVIEW='review'; VERIFY='verify'; COMPLETED='completed'; FAILED='failed'
_ALLOWED={WorkflowState.INSPECT:{WorkflowState.PLANNED,WorkflowState.FAILED},WorkflowState.PLANNED:{WorkflowState.AWAITING_APPROVAL,WorkflowState.EDITING,WorkflowState.FAILED},WorkflowState.AWAITING_APPROVAL:{WorkflowState.EDITING,WorkflowState.FAILED},WorkflowState.EDITING:{WorkflowState.REVIEW,WorkflowState.FAILED},WorkflowState.REVIEW:{WorkflowState.VERIFY,WorkflowState.EDITING,WorkflowState.FAILED},WorkflowState.VERIFY:{WorkflowState.COMPLETED,WorkflowState.EDITING,WorkflowState.FAILED}}
class CodingWorkflow:
    def __init__(self): self.state=WorkflowState.INSPECT; self.history=[self.state.value]
    def transition(self,target,approved=False):
        target=WorkflowState(target)
        if target not in _ALLOWED.get(self.state,set()): raise ValueError(f'invalid workflow transition: {self.state.value} -> {target.value}')
        if self.state==WorkflowState.AWAITING_APPROVAL and target==WorkflowState.EDITING and not approved: raise PermissionError('explicit approval required')
        self.state=target; self.history.append(target.value); return {'state':self.state.value,'history':list(self.history)}
