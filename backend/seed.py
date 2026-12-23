"""Mock customers, histories, orders, tickets and stock levels so the admin pages have data on first start."""
import json, random
from datetime import date, timedelta
from .engine import check

NAMES = ["Clara Tinley","Robert Tussin","Ami Darone","Priya Nair","Arjun Mehta","Sara Khan","Vikram Rao","Neel Joshi","Isha Patil","Kabir Sen","Meera Iyer"]

def seed(c):
    if c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]: return
    r, today = random.Random(7), date.today()
    ids = [x[0] for x in c.execute("SELECT id FROM drugs ORDER BY id LIMIT 400")]
    if not ids: return
    for i, did in enumerate(r.sample(ids, len(ids))[:max(2, len(ids)//8)]):   # low, empty and expired stock
        if i % 3 == 0: c.execute("UPDATE drugs SET stock=0 WHERE id=?", (did,))
        elif i % 3 == 1: c.execute("UPDATE drugs SET stock=? WHERE id=?", (r.randint(2,9), did))
        else: c.execute("UPDATE drugs SET expiry=? WHERE id=?", ((today-timedelta(days=20)).isoformat(), did))
    drugs = [dict(x) for x in c.execute("SELECT * FROM drugs WHERE id<=400")]
    for n, name in enumerate(NAMES):
        cid = c.execute("INSERT INTO customers(name,joined) VALUES(?,?)", (name, (today-timedelta(days=60+n*20)).isoformat())).lastrowid
        h = {"allergies": r.choice(["","","penicillin"]), "illnesses": r.choice(["","","diabetes","asthma"]), "medications": "",
             "pregnancy": "no", "sex": r.choice(["male","female"]), "age": r.randint(19,68)}
        c.execute("INSERT OR REPLACE INTO histories VALUES(?,?)", (cid, json.dumps(h)))
        for k in range(r.randint(3,7)):
            d = r.choice(drugs); flags = check(d, h); ago = r.randint(0,45) if k else 0
            status = "Approved by LLM" if not flags else r.choice(["Pending review","Approved by Admin","Rejected"])
            c.execute("INSERT INTO orders(customer_id,drug_id,qty,status,flags,note,created,time) VALUES(?,?,?,?,?,'',?,?)",
                (cid, d["id"], r.randint(1,3), status, json.dumps(flags), (today-timedelta(days=ago)).isoformat(), f"{r.randint(9,12):02}:{r.randint(0,59):02} AM"))
        if n < 2:
            q = ["I was billed twice for my last order","The strip I received was damaged"][n]
            c.execute("INSERT INTO tickets(customer_id,query,summary,status,reply,created) VALUES(?,?,?,'Open','',?)", (cid, q, f"Customer says: {q}.", today.isoformat()))
