"""Small persistent SQLite store (one connection per transaction)."""
import json, os, sqlite3, time
from pathlib import Path
DEFAULT_DB=Path(__file__).resolve().parents[1]/"data"/"news.sqlite3"
class Store:
    def __init__(self,path=None):
        self.path=Path(path or os.getenv("NEWS_DB_PATH",str(DEFAULT_DB)))
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        conn=sqlite3.connect(self.path,timeout=10)
        conn.row_factory=sqlite3.Row
        return conn
    def setup(self):
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
              CREATE TABLE IF NOT EXISTS cache(topic TEXT PRIMARY KEY, updated REAL NOT NULL, payload TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY,topic TEXT NOT NULL, source_id TEXT NOT NULL, at REAL NOT NULL, payload TEXT NOT NULL);
              CREATE INDEX IF NOT EXISTS runs_time ON runs(at);
              CREATE TABLE IF NOT EXISTS articles(id TEXT PRIMARY KEY, payload TEXT NOT NULL, seen REAL NOT NULL);
              CREATE TABLE IF NOT EXISTS feedback(profile TEXT NOT NULL, id TEXT NOT NULL, action TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(profile,id,action));
            """)
    def get_cache(self,topic):
        with self.connect() as c:
            r=c.execute("SELECT updated,payload FROM cache WHERE topic=?",(topic,)).fetchone()
        return (r["updated"],json.loads(r["payload"])) if r else (0,[])
    def save_refresh(self,topic,items,statuses,replace=True):
        at=time.time()
        with self.connect() as c:
            if replace:
                c.execute("INSERT INTO cache VALUES(?,?,?) ON CONFLICT(topic) DO UPDATE SET updated=excluded.updated,payload=excluded.payload",(topic,at,json.dumps(items,ensure_ascii=False)))
            for item in items:
                c.execute("INSERT INTO articles VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,seen=excluded.seen",(item["id"],json.dumps(item,ensure_ascii=False),at))
            for s in statuses:
                c.execute("INSERT INTO runs(topic,source_id,at,payload) VALUES(?,?,?,?)",(topic,s["id"],at,json.dumps(s,ensure_ascii=False)))
            c.execute("DELETE FROM runs WHERE at<?",(at-30*86400,))
            c.execute("DELETE FROM feedback WHERE at<? AND action!='save'",(at-365*86400,))
            c.execute("DELETE FROM articles WHERE seen<? AND id NOT IN (SELECT id FROM feedback WHERE action='save')",(at-60*86400,))
    def statuses(self):
        with self.connect() as c:
            rows=c.execute("SELECT topic,source_id,at,payload FROM runs WHERE id IN (SELECT MAX(id) FROM runs GROUP BY topic,source_id) ORDER BY topic,source_id").fetchall()
        return [dict(json.loads(r["payload"]),topic=r["topic"],at=r["at"]) for r in rows]
    def qualities(self):
        with self.connect() as c:
            rows=c.execute("SELECT source_id,payload FROM runs WHERE at>?",(time.time()-14*86400,)).fetchall()
        scores={}
        for r in rows:
            d=json.loads(r["payload"])
            if d["state"]=="optional":continue
            scores.setdefault(r["source_id"],[]).append(1 if d["state"]=="ok" else .45 if d["state"]=="empty" else 0)
        return {k:sum(v)/len(v) for k,v in scores.items() if len(v)>=3}
    def source_stats(self,id):
        with self.connect() as c:
            rows=c.execute("SELECT payload FROM runs WHERE source_id=? AND at>?",(id,time.time()-14*86400)).fetchall()
        data=[json.loads(r["payload"]) for r in rows]
        counted=[x for x in data if x.get("state")!="optional"]
        return {"runs":len(counted),"success":sum(x.get("state") in ("ok","empty") for x in counted),"found":sum(x.get("found",0) for x in counted),"selected":sum(x.get("selected",0) for x in counted),"grouped":sum(x.get("grouped",0) for x in counted)}
    def feedback(self,profile,id,action,active):
        with self.connect() as c:
            if not c.execute("SELECT 1 FROM articles WHERE id=?",(id,)).fetchone():return False
            if active:
                if action in ("like","dislike"):c.execute("DELETE FROM feedback WHERE profile=? AND id=? AND action IN ('like','dislike')",(profile,id))
                c.execute("INSERT INTO feedback VALUES(?,?,?,?) ON CONFLICT(profile,id,action) DO UPDATE SET at=excluded.at",(profile,id,action,time.time()))
            else:c.execute("DELETE FROM feedback WHERE profile=? AND id=? AND action=?",(profile,id,action))
        return True
    def user(self,profile):
        if not profile:return {},{},[]
        with self.connect() as c:
            rows=c.execute("SELECT f.id,f.action,a.payload FROM feedback f JOIN articles a ON a.id=f.id WHERE profile=? ORDER BY f.at DESC",(profile,)).fetchall()
        actions={};prefs={};saved=[]
        for r in rows:
            actions.setdefault(r["id"],[]).append(r["action"])
            item=json.loads(r["payload"])
            if r["action"] in ("like","dislike"):
                for tag in item.get("tags",[]):prefs[tag]=prefs.get(tag,0)+(1 if r["action"]=="like" else -1)
            if r["action"]=="save":saved.append(item)
        return actions,prefs,saved
