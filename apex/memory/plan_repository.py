import json,uuid
from apex.memory.database import get_connection,utc_now

class PlanRepository:
    def save(self,plan):
        now=utc_now(); pid=plan.get('plan_id') or str(uuid.uuid4()); plan['plan_id']=pid
        db=get_connection()
        try:
            db.execute('INSERT INTO plans(id,request_json,status,revision,created_at,updated_at) VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET request_json=excluded.request_json,status=excluded.status,revision=plans.revision+1,updated_at=excluded.updated_at',(pid,json.dumps(plan,sort_keys=True),plan.get('status','draft'),1,now,now)); db.commit(); return self.get(pid)
        finally: db.close()
    def get(self,plan_id):
        db=get_connection()
        try:
            row=db.execute('SELECT * FROM plans WHERE id=?',(plan_id,)).fetchone()
            if not row:return None
            return {'id':row['id'],'plan':json.loads(row['request_json']),'status':row['status'],'revision':row['revision'],'created_at':row['created_at'],'updated_at':row['updated_at']}
        finally: db.close()
