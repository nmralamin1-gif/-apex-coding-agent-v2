import uuid
from apex.memory.database import get_connection, utc_now

class ProjectRepository:
    def create(self,name,root_path):
        if not isinstance(name,str) or not name.strip() or not isinstance(root_path,str) or not root_path.strip(): raise ValueError('name and root_path are required')
        now=utc_now(); project_id=str(uuid.uuid4()); db=get_connection()
        try:
            db.execute('INSERT INTO projects(id,name,root_path,created_at,updated_at) VALUES(?,?,?,?,?)',(project_id,name.strip(),root_path,now,now)); db.commit()
            return self.get(project_id)
        finally: db.close()
    def get(self,project_id):
        db=get_connection()
        try:
            row=db.execute('SELECT * FROM projects WHERE id=?',(project_id,)).fetchone(); return dict(row) if row else None
        finally: db.close()
    def list(self,limit=100):
        db=get_connection()
        try: return [dict(x) for x in db.execute('SELECT * FROM projects ORDER BY updated_at DESC LIMIT ?',(max(1,min(int(limit),500)),)).fetchall()]
        finally: db.close()
