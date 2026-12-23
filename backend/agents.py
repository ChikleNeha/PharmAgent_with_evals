"""Router/Pharmacist (LLM) -> Compliance (rules, final authority) -> execution."""
import json, os, urllib.request
from langsmith import traceable
from .engine import check

OLLAMA = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL = "llama3.2"
ROUTER = """You route messages for a pharmacy assistant. Reply with JSON only:
{"intent":"chat|product|advice|support","names":[],"symptom":"","quantity":1,"dosage":"","reply":""}
chat: greetings, thanks, small talk, questions about the website. Put a short friendly answer in reply, with no medical advice.
product: wants to find or buy a medicine. advice: asks about safety, use or side effects of a medicine, or describes an illness.
support: questions about their orders, delays, billing, refunds, complaints or account.
names: medicines the user mentioned, including ones referred to as "it" from earlier turns. Never invent one. symptom: the illness in one or two words."""
ADVISOR = """You are a careful pharmacy assistant. Answer in under 90 words, in plain language.
Answer the question about this exact medicine using the information given; you may add well-established facts about its ingredient. Never give doses, diagnose, or say something is certainly safe.
If no medicine information is given, offer only general self-care and name no medicines. Say when to see a doctor."""

def post(url, body, timeout):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r: return r.read()

def ollama(system, messages, **extra):
    raw = post(f"{OLLAMA}/api/chat", {"model": MODEL, "stream": False, "options": {"temperature": 0.2},
               "messages": [{"role":"system","content":system}] + messages, **extra}, 120)
    return json.loads(raw)["message"]["content"]

@traceable(name="router_agent")
def route(message, turns):
    try:
        d = json.loads(ollama(ROUTER, turns + [{"role":"user","content":message}], format="json"))
        q = str(d.get("quantity") or 1)
        return {"intent": d.get("intent") if d.get("intent") in ("chat","product","advice","support") else "product",
                "names": [str(n).lower() for n in d.get("names") or [] if len(str(n)) > 2],
                "symptom": str(d.get("symptom") or "").lower(), "quantity": int(q) if q.isdigit() else 1,
                "dosage": str(d.get("dosage") or "").lower(), "reply": str(d.get("reply") or ""), "llm": True}
    except Exception:   # Ollama unavailable: keyword fallback
        hello = message.lower().strip(" !.?") in ("hi","hello","hey","thanks","thank you","good morning","good evening")
        return {"intent": "chat" if hello else "product", "names": [], "symptom": "", "quantity": 1, "dosage": "",
                "reply": "Hello! Tell me a medicine or what's troubling you." if hello else "", "llm": False}

def stream(messages, tok):
    """Call Ollama with stream=True, passing each chunk to tok."""
    body = {"model": MODEL, "stream": True, "options": {"temperature": 0.2},
            "messages": messages}
    req = urllib.request.Request(f"{OLLAMA}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    text = ""
    with urllib.request.urlopen(req, timeout=120) as r:
        for line in r:
            piece = json.loads(line).get("message", {}).get("content", "")
            if piece: text += piece; tok(piece)
    return text

INFO_TOOL = [{"type":"function","function":{"name":"get_drug_info","description":"Get composition, uses and side effects of the medicine",
              "parameters":{"type":"object","properties":{}}}}]

@traceable(name="advisor_agent")
def advise(question, drug, history, tok=None, step=lambda s: None):
    msgs = [{"role":"system","content":ADVISOR}, {"role":"user","content":f"Medical history: {json.dumps(history)}\nMedicine: {drug['med_name'] if drug else 'none'}\nQuestion: {question}"}]
    try:
        if drug:
            info = f"{drug['med_name']} ({drug['generic_name']}): {(drug.get('content') or '')[:2500]}"
            body = {"model": MODEL, "stream": False, "messages": msgs, "tools": INFO_TOOL}
            first = json.loads(post(f"{OLLAMA}/api/chat", body, 120))["message"]
            if first.get("tool_calls"):
                msgs += [first, {"role":"tool","content":info}]; step("Looked up the medicine with the get_drug_info tool")
            else:
                msgs += [{"role":"user","content":f"Medicine information: {info}"}]; step("Read the medicine record")
        return stream(msgs, tok) if tok else ollama(ADVISOR, msgs[1:])
    except Exception:
        text = (f"{drug['med_name']} contains {drug['generic_name']}. {(drug.get('content') or '')[:400]}" if drug
                else "I couldn't prepare advice just now. Please speak with our pharmacist or a doctor.")
        if tok: tok(text)
        return text

SAFETY = """You are a pharmacy safety checker. Call get_drug_info first. Then decide whether this medicine is unsafe
for this patient's allergies, illnesses, current medicines or pregnancy. Use the drug information and your knowledge of the ingredients.
Finally reply with JSON only: {"conflict": true or false, "reason": "one short sentence"}"""
TOOL = [{"type":"function","function":{"name":"get_drug_info","description":"Get composition, uses and side effects of the ordered medicine",
         "parameters":{"type":"object","properties":{}}}}]

def llm_check(drug, history):
    """Tool-calling check. Can only add a flag, never remove a rule-based one."""
    if not any(str(history.get(k) or "").strip().lower() not in ("","none","no") for k in ("allergies","illnesses","medications")) and history.get("pregnancy") != "yes":
        return []   # nothing in the history to contradict
    info = json.dumps({"name": drug["med_name"], "composition": drug["generic_name"], "details": (drug.get("content") or "")[:2000]})
    def ask(messages, **extra):
        body = {"model": MODEL, "stream": False, "options": {"temperature": 0}, "messages": messages, **extra}
        return json.loads(post(f"{OLLAMA}/api/chat", body, 120))["message"]
    try:
        msgs = [{"role":"system","content":SAFETY}, {"role":"user","content":f"Patient history: {json.dumps(history)}\nOrdered: {drug['med_name']}"}]
        first = ask(msgs, tools=TOOL)
        msgs += [first, {"role":"tool","content":info}] if first.get("tool_calls") else [{"role":"user","content":f"Drug information: {info}"}]
        verdict = json.loads(ask(msgs, format="json")["content"])
        if verdict["conflict"] is False: return []
        return [f"AI safety check: {str(verdict.get('reason') or 'possible conflict')[:200]}"]
    except Exception:
        return ["Automatic safety check unavailable: pharmacist must confirm"]

@traceable(name="compliance_agent")
def compliance(drug, history, qty=1, deep=False):
    flags = check(drug, history)
    if deep and not flags: flags = llm_check(drug, history)
    if drug["stock"] < qty: flags.append("Not enough stock")
    return flags

SUPPORT = """You are PharmAgent customer support. Answer in under 70 words using only the records given.
Sound like a polished support agent. Never invent delivery dates, refunds or charges."""

@traceable(name="support_agent")
def support(question, records, tok=None):
    user = f"Records: {records}\nQuestion: {question}"
    try: return stream([{"role":"system","content":SUPPORT},{"role":"user","content":user}], tok) if tok else ollama(SUPPORT, [{"role":"user","content":user}])
    except Exception: return "Here are your recent orders:\n" + records

@traceable(name="execution_agent")
def fulfil(event):
    url = os.getenv("WEBHOOK_URL")
    if not url: return
    try: post(url, event, 8)
    except Exception as e: print("Webhook failed:", e)
