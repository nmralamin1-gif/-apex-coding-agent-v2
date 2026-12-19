import unittest,uuid
from fastapi.testclient import TestClient
from apex.api.server import app
from apex.core.config import settings

class APILifecycleTests(unittest.TestCase):
 def test_ui_and_plan_api(self):
  old=settings.api_token; object.__setattr__(settings,'api_token','test-token-'+str(uuid.uuid4()))
  try:
   with TestClient(app) as client:
    self.assertEqual(client.get('/ui').status_code,200)
    unauthorized=client.post('/api/plans',json={'request':'Add unit tests'})
    self.assertEqual(unauthorized.status_code,401)
    response=client.post('/api/plans',headers={'Authorization':'Bearer '+settings.api_token},json={'request':'Add unit tests'})
    self.assertEqual(response.status_code,200,response.text)
    plan_id=response.json()['id']
    fetched=client.get('/api/plans/'+plan_id,headers={'Authorization':'Bearer '+settings.api_token})
    self.assertEqual(fetched.status_code,200); self.assertEqual(fetched.json()['plan']['request'],'Add unit tests')
    root=__import__('apex.core.config',fromlist=['settings']).settings.workspace_dir / ('api-test-'+str(uuid.uuid4()))
    root.mkdir(parents=True); (root/'main.py').write_text('def hello(): return 1\n')
    analyzed=client.post('/api/projects/analyze',headers={'Authorization':'Bearer '+settings.api_token},json={'project_root':root.name})
    self.assertEqual(analyzed.status_code,200,analyzed.text); self.assertTrue(analyzed.json()['analyzed'])
  finally: object.__setattr__(settings,'api_token',old)
