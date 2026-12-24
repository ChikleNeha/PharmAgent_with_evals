import csv, io, json, os, queue, re, sqlite3, threading
from datetime import date, datetime
from pathlib import Path
from fastapi import FastAPI, HTTPException, Header, UploadFile, Depends, BackgroundTasks
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Literal, Optional
from .engine import check, refill
from .seed import seed
from .agents import route, advise, compliance, support, fulfil
from langsmith import traceable
csv.field_size_limit(10**8)

ROOT = Path(__file__).resolve().parent.parent
app = FastAPI(title="PharmAgent")

def db():
    c = sqlite3.connect(ROOT/"pharm.db", check_same_thread=False); c.row_factory = sqlite3.Row
    try:
        yield c; c.commit()
    finally: c.close()

def rows(c, q, *a): return [dict(r) for r in c.execute(q, a)]
def one(c, q, *a):
    r = rows(c, q, *a)
    if not r: raise HTTPException(404, "Not found")
    return r[0]

def days(variant):
    m = re.search(r"(\d+)\s*(tablet|capsule)", (variant or "").lower())
    return int(m[1]) if m else 30   # assumes one a day

def urls(r):
    """Image links may contain commas, so split only where a new link starts."""
    found = re.findall(r"""https?://(?:(?!,\s*https?://)[^\s'"\[\]<>|])+""", r.get("img_urls", ""))
    return [u.rstrip(",;") for u in found]

def import_drugs(c, records):
    n = 0
    for r in records:
        r = {k.strip().lower(): str(v or "").strip() for k, v in r.items() if k}
        price = re.search(r"\d+(\.\d+)?", r.get("final_price","").replace(",",""))
        if not r.get("med_name") or not price: continue
        c.execute("""INSERT OR REPLACE INTO drugs(med_name,generic_name,disease_name,price,prescription_required,variant,manufacturer,content,stock,img,imgs,mrp,origin,expiry)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (r["med_name"], r.get("generic_name",""), r.get("disease_name",""), float(price[0]),
          r.get("prescription_required",""), r.get("drug_variant") or r.get("drug_varient",""), r.get("drug_manufacturer",""), r.get("drug_content",""), int(r.get("stock") or 50), next(iter(urls(r)), ""), json.dumps(urls(r)), r.get("price",""), r.get("drug_manufacturer_origin",""), r.get("expiry","")))
        n += 1
    return n

def init():
    for c in db():
        c.executescript("""
        CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY,name TEXT,joined TEXT);
        CREATE TABLE IF NOT EXISTS histories(customer_id INTEGER PRIMARY KEY,data TEXT);
        CREATE TABLE IF NOT EXISTS drugs(id INTEGER PRIMARY KEY,med_name TEXT UNIQUE,generic_name TEXT,disease_name TEXT,price REAL,prescription_required TEXT,variant TEXT,manufacturer TEXT,content TEXT,stock INT,img TEXT,imgs TEXT,mrp TEXT,origin TEXT,expiry TEXT);
        CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY,customer_id INT,query TEXT,summary TEXT,status TEXT,reply TEXT,created TEXT);
        CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY,customer_id INT,title TEXT);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,chat_id INT,role TEXT,content TEXT,data TEXT);
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY,customer_id INT,drug_id INT,qty INT,status TEXT,flags TEXT,note TEXT,created TEXT,time TEXT);
        """)
        if not rows(c,"SELECT 1 FROM customers"):
            c.executemany("INSERT INTO customers(name,joined) VALUES(?,?)",
              [("Customer 1","2025-03-01")])
        c.execute("UPDATE customers SET name='Customer '||id WHERE name LIKE '%(mock)'")
        if not rows(c,"SELECT 1 FROM drugs"):
            path = os.getenv("DRUG_CSV") or next(p for p in (ROOT/"data/medicines.csv", ROOT/"data/drugs_sample.csv") if p.exists())
            with open(path, encoding="utf-8-sig", newline="") as f: print(f"Imported {import_drugs(c, csv.DictReader(f))} medicines from {path}")
init()
for c in db(): seed(c)
for c in db(): print("Database: %d medicines, %d with image links" % tuple(c.execute("SELECT COUNT(*), COUNT(NULLIF(img,'')) FROM drugs").fetchone()))

class History(BaseModel):
    allergies: str = ""; illnesses: str = ""; medications: str = ""
    pregnancy: Literal["yes","no","unknown"] = "unknown"
    sex: Literal["male","female","unknown"] = "unknown"
    age: Optional[int] = Field(None, ge=0, le=120)
class Order(BaseModel): customer_id: int; drug_id: int; qty: int = Field(1, ge=1, le=5)
class Chat(BaseModel): customer_id: int; message: str = Field(max_length=500); chat_id: Optional[int] = None; resume: bool = False; drug_id: Optional[int] = None
class Review(BaseModel): action: Literal["approve","reject"]; note: str = ""

def history(c, cid):
    r = rows(c,"SELECT data FROM histories WHERE customer_id=?", cid)
    if not r: raise HTTPException(403, "Save your medical history first")
    return json.loads(r[0]["data"])

@app.get("/")
def home(): return FileResponse(ROOT/"frontend/dist/index.html")
app.mount("/assets", StaticFiles(directory=ROOT/"frontend/dist/assets", check_dir=False), name="assets")
@app.get("/api/customers")
def customers(c=Depends(db)): return rows(c,"SELECT * FROM customers")
def slim(d): return {k: v for k, v in d.items() if k not in ("content","imgs")}
@app.get("/api/drugs")
def drugs(q: str = "", c=Depends(db)):
    keys = [f"%{k}%" for k in q.split("|")]
    where = " OR ".join(["med_name LIKE ? OR generic_name LIKE ? OR disease_name LIKE ?"]*len(keys))
    return [slim(d) for d in rows(c, f"SELECT * FROM drugs WHERE {where} LIMIT 60", *[k for k in keys for _ in range(3)])]
@app.get("/api/shelves")
def shelves(c=Depends(db)):
    return {"top": rows(c,"SELECT d.* FROM drugs d JOIN orders o ON o.drug_id=d.id WHERE o.status LIKE 'Approved%' GROUP BY d.id ORDER BY SUM(o.qty) DESC LIMIT 4"),
            "new": rows(c,"SELECT * FROM drugs ORDER BY id DESC LIMIT 4"),
            "categories": [r["disease_name"] for r in rows(c,"SELECT DISTINCT disease_name FROM drugs WHERE disease_name<>'' ORDER BY 1")]}
SUPPORT_RE = re.compile(r"where is my|my order|order status|taking so long|delay|delivery|billed|charged|refund|cancel my|complain|damaged|wrong (item|medicine|order)")
SENSITIVE_RE = re.compile(r"billed|charged|payment|refund|twice|double|cancel|complain|wrong|damaged|missing|not received|side effect|reaction|delete my|privacy|human|pharmacist|manager|fraud")

class Reply(BaseModel): reply: str = Field(min_length=1, max_length=500)
@app.get("/api/tickets/{cid}")
def my_tickets(cid: int, c=Depends(db)): return rows(c,"SELECT * FROM tickets WHERE customer_id=? ORDER BY id DESC", cid)

@app.get("/api/history/{cid}")
def get_history(cid: int, c=Depends(db)): return history(c, cid)
@app.put("/api/history/{cid}")
def put_history(cid: int, h: History, c=Depends(db)):
    one(c,"SELECT 1 FROM customers WHERE id=?", cid)
    c.execute("INSERT OR REPLACE INTO histories VALUES(?,?)", (cid, h.model_dump_json())); return h

def answer(m, c, turns, step=lambda s: None, tok=None):
    text = m.message.lower()
    out = lambda reply, products=[], **kw: {"reply": reply, "products": products, **kw}
    if re.search(r"chest pain|can'?t breathe|difficulty breathing|unconscious|overdose|seizure|suicid|swelling.*(throat|face)", text):
        return out("This may be an emergency. Call 112 or go to the nearest hospital now.")
    step("Reading your request")
    r = route(m.message, turns)
    if m.drug_id: r["intent"] = "advice"
    step("Understood this as " + {"chat":"a general message","product":"a search for a medicine","advice":"a question about a medicine or symptom","support":"a support request"}[r["intent"]])
    if r["intent"]=="support" or SUPPORT_RE.search(text):
        step("Looking up your orders")
        mine = rows(c, LIST+"WHERE o.customer_id=? ORDER BY o.id DESC LIMIT 8", m.customer_id)
        asked = rows(c,"SELECT id,query,status,reply FROM tickets WHERE customer_id=? ORDER BY id DESC LIMIT 3", m.customer_id)
        records = "\n".join([f"PA-{o['id']:05} {o['med_name']} x{o['qty']}, ordered {o['created']} {o['time']}, status {o['status']}, reasons {o['flags']}, pharmacist note {o['note'] or 'none'}" for o in mine]
                             + [f"Support request {t['id']}: {t['query']} ({t['status']}) reply: {t['reply'] or 'none yet'}" for t in asked]) or "No orders."
        if SENSITIVE_RE.search(text):
            step("Sending to the pharmacist")
            keys = [(o["drug_id"], o["created"]) for o in mine]
            dup = " Possible duplicate orders found." if len(keys) != len(set(keys)) else ""
            last = f" Latest order PA-{mine[0]['id']:05} {mine[0]['med_name']}: {mine[0]['status']}." if mine else " No orders on record."
            tid = c.execute("INSERT INTO tickets(customer_id,query,summary,status,reply,created) VALUES(?,?,?,'Open','',?)",
                            (m.customer_id, m.message, f"Customer says: {m.message[:160]}.{last}{dup}", date.today().isoformat())).lastrowid
            return out(f"I'm sorry about the trouble. I've raised this with our team as request #{tid}, and their reply will appear on your Orders page.")
        if mine: step("Found " + ", ".join(f"PA-{o['id']:05} ({o['status']})" for o in mine[:3]))
        if mine and re.search(r"where|track|status|long|delay|deliver|arriv", text):
            say = {"Approved by LLM":"is approved and on its way", "Approved by Admin":"was approved by our pharmacist and is on its way",
                   "Pending review":"is with our pharmacist for a quick safety review, and will move forward as soon as it is cleared", "Rejected":"could not be approved"}
            return out("\n".join(f"Your order PA-{o['id']:05} for {o['med_name']} {say[o['status']]}." for o in mine[:3]))
        return out(support(m.message, records, tok) if mine or asked else "I can't see any orders on your account yet. Is there a medicine I can help you find?", llm=r["llm"])
    if r["intent"]=="chat": return out(r["reply"] or "Hello! How can I help?", llm=r["llm"])
    if not rows(c,"SELECT 1 FROM histories WHERE customer_id=?", m.customer_id):
        return out("Before I suggest or advise anything, please save your medical history.", need_history=True)
    h = history(c, m.customer_id)
    step("Checked your history. " + ", ".join(f"{k}: {h.get(k) or 'none'}" for k in ("allergies","illnesses","medications")))
    skip = {"need","have","some","something","medicine","want","with","tablet","tablets","please","what","about","tell","safe","take","give","show"}
    keys = r["names"] or [w for w in re.findall(r"[a-z]{4,}", f"{r['symptom']} {text}") if w not in skip]
    scored = []
    for d in rows(c,"SELECT * FROM drugs"):
        name, other = f"{d['med_name']} {d['generic_name']}".lower(), d["disease_name"].lower()
        score = sum(2*(k in name) + (k in other) for k in keys)
        if score: scored.append((score, d))
    found = [d for _, d in sorted(scored, key=lambda p: -p[0])[:4]]
    if m.drug_id: found = rows(c,"SELECT * FROM drugs WHERE id=?", m.drug_id); r["intent"] = "advice"
    elif found and re.search(r"\?|^(is|can|what|how|does|should|tell)\b|side effect|safe|used for|about", text): r["intent"] = "advice"
    if found: step(f"Matched {len(found)} medicine(s): " + ", ".join(d["med_name"] for d in found))
    qty = max(1, min(r["quantity"], 5))
    cards = [{**slim(d), "qty": qty, "flags": compliance(d, h, qty)} for d in found]
    for x in cards[:2]:
        step(f"Stock for {x['med_name']}: {x['stock']} units. Safety check: {'; '.join(x['flags']) or 'no conflicts with your history'}")
    if r["intent"]=="advice":
        if not cards: return out(advise(m.message, None, h, tok, step), llm=r["llm"])
        warn = f"Please hold off until our pharmacist has reviewed this: {'; '.join(cards[0]['flags'])}.\n\n" if cards[0]["flags"] else ""
        if warn and tok: tok(warn)
        return out(warn + advise(m.message, found[0], h, tok, step), cards[:1], llm=r["llm"])
    if not cards: return out("I couldn't find that one. Which medicine or symptom do you mean?", llm=r["llm"])
    first = found[0]; more = f" I've also listed {len(cards)-1} other option(s)." if len(cards) > 1 else ""
    note = " Our pharmacist will need to review it first." if cards[0]["flags"] else ""
    return out(f"{first['med_name']} ({first['generic_name']}) is used for: {first['disease_name'][:160]}.{note}{more}", cards, llm=r["llm"])

@app.post("/api/chat")
def chat(m: Chat, c=Depends(db)): return run_chat(m, c)

@app.post("/api/chat/stream")
def chat_stream(m: Chat):
    events = queue.Queue()
    def work():
        try:
            for c in db():
                r = run_chat(m, c, lambda s: events.put(("step", s)), lambda t: events.put(("token", t)))
            events.put(("done", r))
        except HTTPException as e: events.put(("error", e.detail))
        except Exception as e:
            print("Chat failed:", e); events.put(("error", "Something went wrong"))
        events.put(None)
    def send():
        threading.Thread(target=work, daemon=True).start()
        while (item := events.get()) is not None:
            yield f"data: {json.dumps({'type': item[0], 'data': item[1]})}\n\n"
    return StreamingResponse(send(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})



@traceable(name="chat_request", process_inputs=lambda x: {"message": x["m"].message})

def run_chat(m, c, step=lambda s: None, tok=None):
    if m.chat_id: one(c,"SELECT 1 FROM chats WHERE id=? AND customer_id=?", m.chat_id, m.customer_id)
    cid = m.chat_id or c.execute("INSERT INTO chats(customer_id,title) VALUES(?,?)", (m.customer_id, m.message[:40])).lastrowid
    turns = [{"role": x["role"], "content": x["content"][:500]} for x in rows(c,"SELECT * FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT 6", cid)][::-1]
    save = lambda role, text, data: c.execute("INSERT INTO messages(chat_id,role,content,data) VALUES(?,?,?,?)", (cid, role, text, json.dumps(data)))
    if not m.resume: save("user", m.message, {})
    c.commit()
    thoughts = []
    def note(s): thoughts.append(s); step(s)
    r = answer(m, c, turns, note, tok)
    r["thoughts"] = thoughts
    save("assistant", r["reply"], r)
    return {**r, "chat_id": cid}

@app.get("/api/chats/{cid}")
def chats(cid: int, c=Depends(db)): return rows(c,"SELECT * FROM chats WHERE customer_id=? ORDER BY id DESC", cid)
@app.get("/api/chats/{cid}/{chat}")
def messages(cid: int, chat: int, c=Depends(db)):
    one(c,"SELECT 1 FROM chats WHERE id=? AND customer_id=?", chat, cid)
    return [{**json.loads(x["data"]), "role": x["role"], "content": x["content"]} for x in rows(c,"SELECT * FROM messages WHERE chat_id=? ORDER BY id", chat)]
@app.delete("/api/chats/{cid}/{chat}")
def delete_chat(cid: int, chat: int, c=Depends(db)):
    one(c,"SELECT 1 FROM chats WHERE id=? AND customer_id=?", chat, cid)
    c.execute("DELETE FROM messages WHERE chat_id=?", (chat,)); c.execute("DELETE FROM chats WHERE id=?", (chat,)); return {}

@app.get("/api/drug/{did}")
def drug_page(did: int, c=Depends(db)):
    d = one(c,"SELECT * FROM drugs WHERE id=?", did); return {**d, "imgs": json.loads(d["imgs"] or "[]")}

@app.post("/api/orders")
def order(o: Order, tasks: BackgroundTasks, c=Depends(db)):
    d = one(c,"SELECT * FROM drugs WHERE id=?", o.drug_id); f = compliance(d, history(c, o.customer_id), o.qty, deep=True)
    if "Not enough stock" in f: raise HTTPException(409, "Not enough stock")
    if c.execute("UPDATE drugs SET stock=stock-? WHERE id=? AND stock>=?", (o.qty,o.drug_id,o.qty)).rowcount == 0:
        raise HTTPException(409, "Not enough stock")
    if status_of(d)=="Expired": raise HTTPException(409, "This stock has expired")
    status = "Pending review" if f else "Approved by LLM"   # PRD label; decided by rules
    oid = c.execute("INSERT INTO orders(customer_id,drug_id,qty,status,flags,note,created,time) VALUES(?,?,?,?,?,'',?,?)",
        (o.customer_id,o.drug_id,o.qty,status,json.dumps(f),date.today().isoformat(),datetime.now().strftime("%I:%M %p"))).lastrowid
    c.commit(); tasks.add_task(fulfil, {"event":"order","reference":f"PA-{oid:05}","status":status,"medicine":d["med_name"],"qty":o.qty})
    return {"reference": f"PA-{oid:05}", "status": status, "flags": f, "stock_left": d["stock"]-o.qty,
            "message": "Sent for pharmacist review" if f else "Your order is confirmed and will be on its way"}

LIST = """SELECT o.*,d.med_name,d.variant,d.generic_name,d.prescription_required,d.price,d.img,u.name customer,u.joined FROM orders o
 JOIN drugs d ON d.id=o.drug_id JOIN customers u ON u.id=o.customer_id """

@app.get("/api/orders/{cid}")
def my_orders(cid: int, c=Depends(db)):
    all_ = rows(c, LIST+"WHERE o.customer_id=? ORDER BY o.id DESC", cid)
    ok = [o for o in all_ if o["status"].startswith("Approved")]
    for o in ok:
        o["refill"] = refill(o["created"], days(o["variant"])*o["qty"], len(ok), len({x["drug_id"] for x in ok}),
                             (date.today()-date.fromisoformat(o["joined"])).days)
    return all_

def admin(x_admin_key: str = Header("")):
    if x_admin_key != os.getenv("ADMIN_KEY","demo-admin"): raise HTTPException(401, "Wrong admin key")

def status_of(d):
    if d["expiry"] and d["expiry"] < date.today().isoformat(): return "Expired"
    return "Out of Stock" if d["stock"] <= 0 else "Critical" if d["stock"] <= 10 else "In Stock"

@app.get("/api/admin", dependencies=[Depends(admin)])
def dashboard(c=Depends(db)):
    o = rows(c, LIST+"ORDER BY o.id DESC")
    for x in o:
        x["history"] = history(c, x["customer_id"])
        x["flags"] = sorted(set(json.loads(x["flags"]) + (check(x, x["history"]) if x["status"]=="Pending review" else [])))
    alerts, seen = [], set()
    for x in o:
        key = (x["customer_id"], x["drug_id"])
        if x["status"].startswith("Approved") and key not in seen:
            seen.add(key); mine = [y for y in o if y["customer_id"]==x["customer_id"] and y["status"].startswith("Approved")]
            f = refill(x["created"], days(x["variant"])*x["qty"], len(mine), len({y["drug_id"] for y in mine}), (date.today()-date.fromisoformat(x["joined"])).days)
            if (date.fromisoformat(f["next_refill"])-date.today()).days <= 30: alerts.append({"customer":x["customer"],"med_name":x["med_name"],**f})
    users = [{"id": u["id"], "name": u["name"], "age": json.loads(u["data"] or "{}").get("age"), "orders": sum(x["customer_id"]==u["id"] for x in o), "spent": sum(x["price"]*x["qty"] for x in o if x["customer_id"]==u["id"] and x["status"].startswith("Approved"))}
             for u in rows(c,"SELECT u.*,h.data FROM customers u LEFT JOIN histories h ON h.customer_id=u.id")]
    stock = one(c,"""SELECT COUNT(*) total, IFNULL(SUM(stock),0) units, IFNULL(SUM(stock<=0),0) out,
        IFNULL(SUM(expiry<>'' AND expiry<?),0) expired FROM drugs""", date.today().isoformat())
    top = rows(c,"SELECT d.id,d.med_name,d.img,d.price,SUM(o.qty) sold FROM orders o JOIN drugs d ON d.id=o.drug_id WHERE o.status LIKE 'Approved%' GROUP BY d.id ORDER BY sold DESC LIMIT 3")
    tickets = rows(c,"SELECT t.*,u.name customer,h.data FROM tickets t JOIN customers u ON u.id=t.customer_id LEFT JOIN histories h ON h.customer_id=t.customer_id ORDER BY t.id DESC")
    for t in tickets: t["history"] = json.loads(t.pop("data") or "{}")
    return {"tickets": tickets, "orders": o, "alerts": alerts, "customers": users, "stock": stock, "top": top}

@app.get("/api/admin/inventory", dependencies=[Depends(admin)])
def inventory(f: str = "All", q: str = "", c=Depends(db)):
    today = date.today().isoformat()
    where, args = {"Critical": ("stock BETWEEN 1 AND 10", []), "Out of Stock": ("stock<=0", []),
                   "Expired": ("expiry<>'' AND expiry<?", [today])}.get(f, ("1", []))
    found = rows(c, f"SELECT id,med_name,stock,expiry FROM drugs WHERE {where} AND med_name LIKE ? LIMIT 100", *args, f"%{q}%")
    return [{**d, "status": status_of(d)} for d in found]

@app.get("/api/admin/forecast/{did}", dependencies=[Depends(admin)])
def forecast(did: int, c=Depends(db)):
    d = one(c,"SELECT * FROM drugs WHERE id=?", did)
    sold = one(c,"SELECT IFNULL(SUM(qty),0) n FROM orders WHERE drug_id=? AND status<>'Rejected' AND created>=date('now','-30 day')", did)["n"]
    line = f"{sold} sold in the last 30 days. {d['stock']} in stock. "
    line += f"At this rate stock lasts about {round(d['stock']*30/sold)} days." if sold else "Not enough sales to predict when it runs out."
    return {"title": d["med_name"], "line": line, "flags": [f"Expiry: {d['expiry']}"] if d["expiry"] else []}

@app.post("/api/admin/orders/{oid}", dependencies=[Depends(admin)])
def review(oid: int, r: Review, tasks: BackgroundTasks, c=Depends(db)):
    o = one(c,"SELECT * FROM orders WHERE id=?", oid)
    status = "Approved by Admin" if r.action=="approve" else "Rejected"
    if c.execute("UPDATE orders SET status=?,note=? WHERE id=? AND status='Pending review'", (status,r.note,oid)).rowcount == 0:
        raise HTTPException(409, "Already reviewed")
    if r.action=="reject": c.execute("UPDATE drugs SET stock=stock+? WHERE id=?", (o["qty"],o["drug_id"]))
    c.commit(); tasks.add_task(fulfil, {"event":"review","reference":f"PA-{oid:05}","status":status})
    return {"status": status}

@app.post("/api/admin/tickets/{tid}", dependencies=[Depends(admin)])
def resolve(tid: int, r: Reply, c=Depends(db)):
    c.execute("UPDATE tickets SET reply=?,status='Resolved' WHERE id=?", (r.reply, tid)); return {}

@app.post("/api/admin/import", dependencies=[Depends(admin)])
async def upload(file: UploadFile, c=Depends(db)):
    raw = await file.read()
    if file.filename.endswith(".xlsx"):
        import openpyxl
        it = openpyxl.load_workbook(io.BytesIO(raw), read_only=True).active.iter_rows(values_only=True)
        head = next(it); recs = (dict(zip(head, r)) for r in it)
    else: recs = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    return {"imported": import_drugs(c, recs)}
