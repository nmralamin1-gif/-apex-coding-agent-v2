import unittest,uuid
from apex.memory.project_repository import ProjectRepository
from apex.memory.knowledge import KnowledgeRepository
from apex.memory.plan_repository import PlanRepository
from apex.core.planning import TaskPlanner

class MemoryPlanningTests(unittest.TestCase):
 def test_project_knowledge_provenance_and_stale(self):
  project=ProjectRepository().create('test-'+str(uuid.uuid4()),'workspace/test-project-'+str(uuid.uuid4()))
  repo=KnowledgeRepository(); item=repo.add(project['id'],'architecture','API uses FastAPI',{'file':'README.md','line':1})
  rows=repo.list(project['id']); self.assertEqual(rows[0]['source']['file'],'README.md'); self.assertFalse(rows[0]['stale'])
  self.assertTrue(repo.invalidate(item['id'])); self.assertTrue(repo.list(project['id'])[0]['stale']); self.assertTrue(repo.forget(item['id'])); self.assertEqual(repo.list(project['id']),[])
 def test_plan_persistence_and_revision(self):
  plan=TaskPlanner().create_plan('Add tests')
  repo=PlanRepository(); first=repo.save(plan); second=repo.save({**plan,'status':'revised'})
  self.assertEqual(first['revision'],1); self.assertEqual(second['revision'],2); self.assertEqual(repo.get(plan['plan_id'])['status'],'revised')
