"""Structured, deterministic task planning and acceptance criteria."""
from dataclasses import dataclass, asdict
from uuid import uuid4

@dataclass
class PlanStep:
    id: str
    title: str
    description: str
    files: list
    depends_on: list
    risk: str = 'low'
    approval_required: bool = False
    status: str = 'pending'

class TaskPlanner:
    HIGH_IMPACT_WORDS={'delete','remove','overwrite','migration','deploy','publish','credential','permission','production'}
    def create_plan(self, request, project_context=None):
        if not isinstance(request,str) or not request.strip(): raise ValueError('request must be non-empty')
        text=request.strip(); lower=text.lower(); high=any(w in lower for w in self.HIGH_IMPACT_WORDS)
        steps=[
            PlanStep(str(uuid4()),'Inspect project','Read relevant files, tests, conventions, and current state.',[],[]),
            PlanStep(str(uuid4()),'Design change','Identify implementation approach, affected files, dependencies, and acceptance criteria.',[],[]),
            PlanStep(str(uuid4()),'Implement','Make the smallest reversible change and preserve unrelated behavior.',[],[],'high' if high else 'medium',high),
            PlanStep(str(uuid4()),'Verify','Run targeted checks and regression tests; report failures without hiding them.',[],[]),
            PlanStep(str(uuid4()),'Review','Review diff, security implications, and remaining risks.',[],[]),
        ]
        for i in range(1,len(steps)): steps[i].depends_on=[steps[i-1].id]
        criteria=['Requested behavior is implemented.','Existing behavior remains covered by regression tests.','All relevant tests pass or failures are documented.','No changes escape the configured workspace.']
        return {'plan_id':str(uuid4()),'request':text,'acceptance_criteria':criteria,'risks':['High-impact operations require explicit approval.' if high else 'Review file scope before edits.'],'steps':[asdict(s) for s in steps],'requires_approval':high,'status':'draft','project_context':project_context or {}}
