import unittest
from apex.memory.database import initialize_database
from apex.memory.task_repository import TaskRepository
from apex.core.autonomous_workflow import AutonomousWorkflowEngine

class FakeOrchestrator:
    def __init__(self, pause_once=False): self.calls=[]; self.pause_once=pause_once; self.paused=False; self.resume_calls=[]
    async def run(self, task_id, message, model=None):
        self.calls.append((task_id, message, model))
        if self.pause_once and not self.paused:
            self.paused=True
            return {"task_id":task_id,"status":"waiting_approval","request_id":"approval-test"}
        return {"task_id": task_id, "status": "completed", "content": "step done"}
    async def resume(self, task_id, approval_id, decision):
        self.resume_calls.append((task_id,approval_id,decision))
        return {"task_id":task_id,"status":"completed","content":"approved step done"}

class AutonomousWorkflowTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls): initialize_database()

    async def test_workflow_runs_steps_as_distinct_child_tasks(self):
        fake=FakeOrchestrator()
        engine=AutonomousWorkflowEngine(fake, task_repository=TaskRepository())
        parent=engine.create("Refactor the sample module", title="Workflow test", model="mock")
        result=await engine.run(parent)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["steps_completed"], 5)
        self.assertEqual(len(fake.calls), 5)
        self.assertTrue(all("Refactor the sample module" in call[1] for call in fake.calls))
        self.assertTrue(all("ORIGINAL USER REQUEST" in call[1] for call in fake.calls))
        self.assertEqual(len({call[0] for call in fake.calls}), 5)
        self.assertTrue(all(call[2] == "mock" for call in fake.calls))
        self.assertEqual(engine.status(parent)["status"], "completed")

    async def test_approval_pauses_and_resumes_same_child_task(self):
        fake=FakeOrchestrator(pause_once=True)
        engine=AutonomousWorkflowEngine(fake, task_repository=TaskRepository())
        parent=engine.create("Update a protected module")
        paused=await engine.run(parent)
        self.assertEqual(paused["status"], "waiting_approval")
        child=paused["child_task_id"]
        self.assertEqual(paused["approval_id"], "approval-test")
        done=await engine.resolve_approval(parent,"approval-test","approve")
        self.assertEqual(done["status"],"completed")
        self.assertEqual(fake.resume_calls,[(child,"approval-test","approve")])
        self.assertEqual(engine.status(parent)["status"],"completed")

    async def test_terminal_workflow_is_not_replayed(self):
        fake=FakeOrchestrator()
        engine=AutonomousWorkflowEngine(fake, task_repository=TaskRepository())
        parent=engine.create("Inspect a module")
        await engine.run(parent)
        count=len(fake.calls)
        result=await engine.run(parent)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(fake.calls), count)

if __name__ == "__main__": unittest.main()
