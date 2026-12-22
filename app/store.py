"""Small persistent SQLite store (one connection per transaction)."""
import json, os, sqlite3, time
from pathlib import Path
from contextlib import contextmanager
DEFAULT_DB=Path(__file__).resolve().parents[1]/"data"/"news.sqlite3"
class Store:
    def __init__(self,path=None):
        self.path=Path(path or os.getenv("NEWS_DB_PATH",str(DEFAULT_DB)))
    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        conn=sqlite3.connect(self.path,timeout=10)
        conn.row_factory=sqlite3.Row
        try:
            with conn:yield conn
        finally:conn.close()
    def setup(self):
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
              CREATE TABLE IF NOT EXISTS cache(topic TEXT PRIMARY KEY, updated REAL NOT NULL, payload TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY,topic TEXT NOT NULL, source_id TEXT NOT NULL, at REAL NOT NULL, payload TEXT NOT NULL);
              CREATE INDEX IF NOT EXISTS runs_time ON runs(at);
              CREATE INDEX IF NOT EXISTS runs_source_time ON runs(source_id,at);
              CREATE TABLE IF NOT EXISTS articles(id TEXT PRIMARY KEY, payload TEXT NOT NULL, seen REAL NOT NULL);
              CREATE TABLE IF NOT EXISTS feedback(profile TEXT NOT NULL, id TEXT NOT NULL, action TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(profile,id,action));
            """)
    def get_cache(self,topic):
        with self.connect() as c:
            r=c.execute("SELECT updated,payload FROM cache WHERE topic=?",(topic,)).fetchone()
        return (r["updated"],json.loads(r["payload"])) if r else (0,[])
    def save_refresh(self,topic,items,statuses,replace=True,partial=False):
        at=time.time()
        with self.connect() as c:
            if replace:
                c.execute("INSERT INTO cache VALUES(?,?,?) ON CONFLICT(topic) DO UPDATE SET updated=excluded.updated,payload=excluded.payload",(topic,at,json.dumps(items,ensure_ascii=False)))
            for item in items:
                c.execute("INSERT INTO articles VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,seen=excluded.seen",(item["id"],json.dumps(item,ensure_ascii=False),at))
            for s in statuses:
                if s.get("reused"):continue
                c.execute("INSERT INTO runs(topic,source_id,at,payload) VALUES(?,?,?,?)",(topic,s["id"],at,json.dumps(s,ensure_ascii=False)))
            if not partial:
                c.execute("DELETE FROM runs WHERE at<?",(at-30*86400,))
                c.execute("DELETE FROM feedback WHERE at<? AND action!='save'",(at-365*86400,))
                c.execute("DELETE FROM articles WHERE seen<? AND id NOT IN (SELECT id FROM feedback WHERE action='save')",(at-60*86400,))
    def statuses(self):
        with self.connect() as c:
            rows=c.execute("SELECT topic,source_id,at,payload FROM runs WHERE id IN (SELECT MAX(id) FROM runs GROUP BY topic,source_id) ORDER BY topic,source_id").fetchall()
        return [dict(json.loads(r["payload"]),topic=r["topic"],at=r["at"]) for r in rows]
    def qualities(self):
        return {k:v["success"]/v["runs"] for k,v in self.source_stats_all().items() if v["runs"]>=3}
    def source_stats_all(self):
        # A single scan, rather than one query per source and repeated scans per feed.
        with self.connect() as c:
            rows=c.execute("SELECT source_id,at,payload FROM runs WHERE at>?",(time.time()-14*86400,)).fetchall()
        stats={}
        for r in rows:
            d=json.loads(r["payload"])
            if d.get("state")=="optional":continue
            entry=stats.setdefault(r["source_id"],{"runs":0,"success":0,"found":0,"selected":0,"grouped":0,"last_useful":None,"queue_ms":0,"ms":0,"first_at":r["at"],"scanned":0,"ad_excluded":0,"scan_runs":0,"age_hours_sum":0,"age_count":0})
            entry["runs"]+=1
            entry["first_at"]=min(entry["first_at"],r["at"])
            if "scanned" in d:
                entry["scan_runs"]+=1;entry["scanned"]+=d["scanned"];entry["ad_excluded"]+=d.get("ad_excluded",0)
            if d.get("mean_age_hours") is not None and d.get("age_count"):
                entry["age_hours_sum"]+=max(0,d["mean_age_hours"])*d["age_count"];entry["age_count"]+=d["age_count"]
            entry["success"]+=d.get("state") in ("ok","empty") and not d.get("partial_errors")
            for k in ("found","selected","grouped","queue_ms","ms"):entry[k]+=d.get(k,0) or 0
            if d.get("found",0):entry["last_useful"]=max(entry["last_useful"] or 0,r["at"])
        return stats
    def source_stats(self,id):
        return self.source_stats_all().get(id,{"runs":0,"success":0,"found":0,"selected":0,"grouped":0,"last_useful":None,"queue_ms":0,"ms":0})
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
