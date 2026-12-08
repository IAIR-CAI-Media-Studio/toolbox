"""Immutable manuscript history. A stale agent result stays on its own branch."""
import sqlite3
import uuid
from contextlib import contextmanager


@contextmanager
def store(root):
    root.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(root/"manuscripts.sqlite3",timeout=15)
    db.row_factory=sqlite3.Row
    try:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY,head INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS versions(doc TEXT,n INTEGER,parent INTEGER,article TEXT,title TEXT,
        stage TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(doc,n));
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,doc TEXT,base INTEGER,note TEXT,template TEXT,result INTEGER);
        CREATE TABLE IF NOT EXISTS archived_docs(doc TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS trash(doc TEXT,n INTEGER,PRIMARY KEY(doc,n));
        CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,state TEXT);
        """)
        db.execute("BEGIN IMMEDIATE")
        if "goods_id" not in {r[1] for r in db.execute("PRAGMA table_info(jobs)")} :
            db.execute("ALTER TABLE jobs ADD COLUMN goods_id INTEGER")
        yield db
        db.commit()
    finally:
        db.close()


def document_list(root, archived=False):
    with store(root) as db:
        return [dict(x) for x in db.execute("SELECT v.* FROM docs d JOIN versions v ON d.id=v.doc AND d.head=v.n WHERE EXISTS(SELECT 1 FROM archived_docs a WHERE a.doc=d.id)=? ORDER BY v.created DESC,v.rowid DESC",(int(archived),))]


def revision(root,doc,n=0):
    with store(root) as db:
        row=db.execute("SELECT * FROM versions WHERE doc=? AND n=COALESCE(NULLIF(?,0),(SELECT head FROM docs WHERE id=?))",(doc,n,doc)).fetchone()
        if not row:
            raise ValueError("找不到该文稿版本")
        return dict(row)


def history(root,doc):
    with store(root) as db:
        return {"head":db.execute("SELECT head FROM docs WHERE id=?",(doc,)).fetchone()[0],
                "versions":[dict(r) for r in db.execute("SELECT * FROM versions WHERE doc=? AND NOT EXISTS (SELECT 1 FROM trash t WHERE t.doc=versions.doc AND t.n=versions.n) ORDER BY n DESC",(doc,))],
                "trash":[dict(r) for r in db.execute("SELECT v.n,v.stage FROM versions v JOIN trash USING(doc,n) WHERE doc=? ORDER BY n DESC",(doc,))],
                "requests":[dict(r) for r in db.execute("SELECT jobs.*,runs.state FROM jobs LEFT JOIN runs USING(id) WHERE doc=? ORDER BY jobs.rowid DESC",(doc,))]}


def commit(root,doc,parent,article,title,stage,job=None,force=False):
    if not (root/"articles"/article/"article.html").is_file():
        raise ValueError("找不到排版稿")
    with store(root) as db:
        if job:
            task=db.execute("SELECT * FROM jobs WHERE id=?",(job,)).fetchone()
            if not task or (task["doc"],task["base"])!=(doc,parent):
                raise ValueError("修改请求与文稿版本不匹配")
            if task["result"]:
                return {"doc":doc,"n":task["result"]}
        if not doc:
            doc="JT-"+uuid.uuid4().hex[:12].upper()
            db.execute("INSERT INTO docs VALUES (?,0)",(doc,))
        head=db.execute("SELECT head FROM docs WHERE id=?",(doc,)).fetchone()
        if head is None or (head[0] and not db.execute("SELECT 1 FROM versions WHERE doc=? AND n=?",(doc,parent)).fetchone()):
            raise ValueError("找不到起始版本")
        same=db.execute("SELECT 1 FROM versions WHERE doc=? AND n=? AND article=?",(doc,parent,article)).fetchone()
        if same and not (force or job):
            return {"doc":doc,"n":parent,"head":head[0]}
        n=db.execute("SELECT COALESCE(MAX(n),0)+1 FROM versions WHERE doc=?",(doc,)).fetchone()[0]
        db.execute("INSERT INTO versions(doc,n,parent,article,title,stage) VALUES(?,?,?,?,?,?)",(doc,n,parent,article,title,stage))
        if head[0]==parent:
            db.execute("UPDATE docs SET head=? WHERE id=?",(n,doc))
        if job:
            db.execute("UPDATE jobs SET result=? WHERE id=?",(n,job))
        return {"doc":doc,"n":n,"head":n if head[0]==parent else head[0]}


def ask(root,doc,base,note,template,goods_id=None):
    revision(root,doc,base)
    ident="RQ-"+uuid.uuid4().hex[:12]
    with store(root) as db:
        db.execute("INSERT INTO jobs(id,doc,base,note,template,goods_id) VALUES(?,?,?,?,?,?)",(ident,doc,base,note,template,goods_id))
    return {"id":ident,"doc":doc,"base":base,"goods_id":goods_id}


def task(root,ident):
    with store(root) as db:
        row=db.execute("SELECT * FROM jobs WHERE id=?",(ident,)).fetchone()
        if not row: raise ValueError("找不到修改请求")
        return dict(row)
