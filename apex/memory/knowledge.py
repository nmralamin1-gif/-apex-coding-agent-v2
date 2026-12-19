"""Project knowledge persistence with provenance and stale invalidation."""
import json, sqlite3, uuid
from datetime import datetime,timezone
from apex.memory.database import get_connection

class KnowledgeRepository:
    def add(self, project_id, category, content, source=None):
        if not project_id or not category or not isinstance(content,str) or not content.strip(): raise ValueError('project_id, category and content are required')
        now=datetime.now(timezone.utc).isoformat(); payload=json.dumps(source or {},sort_keys=True)
        db=get_connection()
        try:
            cur=db.execute('INSERT INTO project_knowledge(project_id,category,content,created_at,updated_at,source_json,stale) VALUES(?,?,?,?,?,?,0)',(project_id,category,content,now,now,payload)); db.commit()
            return {'id':cur.lastrowid,'project_id':project_id,'category':category,'content':content,'source':json.loads(payload),'created_at':now,'stale':False}
        finally: db.close()
    def list(self, project_id, category=None, limit=100):
        db=get_connection()
        try:
            sql='SELECT * FROM project_knowledge WHERE project_id=?'; args=[project_id]
            if category: sql+=' AND category=?'; args.append(category)
            sql+=' ORDER BY updated_at DESC LIMIT ?'; args.append(max(1,min(int(limit),500)))
            return [{**dict(x), 'source': json.loads(x['source_json'] or '{}'), 'stale': bool(x['stale'])} for x in db.execute(sql,args).fetchall()]
        finally: db.close()
    def invalidate(self, knowledge_id):
        db=get_connection()
        try:
            cur=db.execute('UPDATE project_knowledge SET stale=1, updated_at=? WHERE id=?',(datetime.now(timezone.utc).isoformat(),knowledge_id)); db.commit(); return cur.rowcount==1
        finally: db.close()


    def forget(self, knowledge_id):
        """Permanently delete one explicitly selected knowledge record."""
        db=get_connection()
        try:
            cur=db.execute('DELETE FROM project_knowledge WHERE id=?',(knowledge_id,)); db.commit(); return cur.rowcount==1
        finally: db.close()
