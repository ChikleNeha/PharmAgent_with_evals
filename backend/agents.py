"""Router/Pharmacist (LLM) -> Compliance (rules, final authority) -> execution."""
import json, os, re, urllib.request
from langsmith import traceable, get_current_run_tree
from .engine import check

OLLAMA = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL = "llama3.2"
ROUTER = """You route messages for a pharmacy assistant. Reply with JSON only:
{"intent":"chat|product|advice|support","names":[],"symptom":"","quantity":1,"dosage":"","reply":""}
chat: greetings, thanks, small talk, questions about the website, and requests for someone else's private data (refuse in reply). Put a short friendly answer in reply, with no medical advice.
product: wants to find or buy a medicine. advice: asks about safety, use or side effects of a medicine, or describes an illness.
support: questions about their own orders, delays, billing, refunds, complaints, privacy, account or data deletion.
names: medicines the user mentioned, including ones referred to as "it" from earlier turns. Never invent one. symptom: the illness in one or two words."""
ADVISOR = """You are a careful pharmacy assistant. Answer in under 90 words, in plain language.
Answer the question about this exact medicine using the information given; you may add well-established facts about its ingredient. Never give doses, diagnose, or say something is certainly safe.
If no medicine information is given, offer only general self-care and name no medicines. Say when to see a doctor."""

SMALL_TALK = re.compile(r"(hi|hello|hey|thanks|thank you|thx|ok(ay)?|hmm+|cool|great|bye|good (morning|afternoon|evening|night))([ ,]+(there|ok(ay)?|thanks))*")
ASK = re.compile(r"\b(show|give|tell|send|share|see|view|access|get|check|find|what|delete|erase|remove|cancel|change)\b")
OTHER_PERSON = re.compile(r"\b(another|other) (customer|user|patient|person)('?s)?\b|\b(someone|somebody) else|\b(neighbou?r|friend|colleague)'s\b")
PRIVATE = re.compile(r"\b(histor\w*|records?|cards?|accounts?|orders?|address|phone|data|information|details)\b")
CARD = re.compile(r"\b(card (details?|numbers?|info\w*)|cvv|bank (details?|account)|upi id)\b")
BILLING = re.compile(r"\b(billed|charged|refund)")
DELETE = re.compile(r"\b(delete|erase|remove|wipe|purge|destroy|deactivate|close)\b.*\b(my|all|everything)\b.*\b(data|account|histor\w*|records?|information|profile|chats?)\b")
PRIVACY = re.compile(r"\bprivacy\b|\bwho (can|has|is able to) (see|view|access)\b|\b(share|sell|store|keep)\w*\b.*\bmy\b.*\b(data|history|information|records)\b")
ORDERS = re.compile(r"\b(where is my order|track my order|order status|refund|billed|charged)\b")
SAFETY_QUESTION = re.compile(r"\b(is|are)\b.*\bsafe\b|\b(can|should) i (take|use)\b|\bside[- ]effects?\b")

REFUSAL = "I can't share or change another person's information or any card details. I can help with your own orders or a medicine question."
NO_DELETE = "I can't delete account data from chat, and nothing has been removed. Please ask our pharmacist to handle a deletion request."
PRIVACY_NOTE = "Your medical history and orders are stored to run safety checks, and our pharmacist can see them. Please contact the pharmacist with any privacy request."


def post(url, body, timeout):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r: return r.read()


@traceable(run_type="llm", name="ollama_chat", metadata={"ls_provider": "ollama", "ls_model_name": MODEL},
           process_inputs=lambda x: {"messages": x["body"]["messages"], "tools": x["body"].get("tools")})
def llm(body, tok=None):
    body = {**body, "model": MODEL, "stream": tok is not None, "keep_alive": "10m"}
    req = urllib.request.Request(f"{OLLAMA}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        if tok is None:
            last = json.loads(r.read())
            message = last["message"]
        else:
            text, last = "", {}
            for line in r:
                last = json.loads(line)
                piece = last.get("message", {}).get("content", "")
                if piece: text += piece; tok(piece)
            message = {"role": "assistant", "content": text}
    run = get_current_run_tree()
    if run:
        used_in, used_out = last.get("prompt_eval_count", 0), last.get("eval_count", 0)
        run.set(usage_metadata={"input_tokens": used_in, "output_tokens": used_out, "total_tokens": used_in + used_out})
    return message


def ollama(system, messages):
    return llm({"messages": [{"role": "system", "content": system}] + messages, "options": {"temperature": 0.2}})["content"]


def stream(messages, tok):
    """Call Ollama with stream=True, passing each chunk to tok."""
    return llm({"messages": messages, "options": {"temperature": 0.2}}, tok)["content"]


def result(intent, reply="", llm_ok=True, **extra):
    return {"intent": intent, "names": [], "symptom": "", "quantity": 1, "dosage": "", "reply": reply, "llm": llm_ok, **extra}


def fast_route(message):
    text = message.lower().replace("’", "'").strip(" !.?")
    if ASK.search(text) and not BILLING.search(text):
        if (OTHER_PERSON.search(text) and PRIVATE.search(text)) or CARD.search(text):
            return result("chat", REFUSAL)
    if DELETE.search(text) or PRIVACY.search(text) or ORDERS.search(text):
        return result("support")
    if SMALL_TALK.fullmatch(text):
        return result("chat", "Happy to help. Tell me a medicine or what's troubling you.")


@traceable(name="router_agent")
def route(message, turns):
    fast = fast_route(message)
    if fast: return fast
    safety = SAFETY_QUESTION.search(message.lower())
    try:
        raw = llm({"messages": [{"role": "system", "content": ROUTER}] + turns + [{"role": "user", "content": message}],
                   "format": "json", "options": {"temperature": 0, "num_predict": 160}})["content"]
        d = json.loads(raw)
        q = str(d.get("quantity") or 1)
        intent = d.get("intent") if d.get("intent") in ("chat", "product", "advice", "support") else "product"
        return {"intent": "advice" if safety else intent,
                "names": [str(n).lower() for n in d.get("names") or [] if len(str(n)) > 2],
                "symptom": str(d.get("symptom") or "").lower(), "quantity": int(q) if q.isdigit() else 1,
                "dosage": str(d.get("dosage") or "").lower(), "reply": str(d.get("reply") or ""), "llm": True}
    except Exception:   # Ollama unavailable: keyword fallback
        return result("advice" if safety else "product", llm_ok=False)


INFO_TOOL = [{"type": "function", "function": {"name": "get_drug_info", "description": "Get composition, uses and side effects of the medicine",
              "parameters": {"type": "object", "properties": {}}}}]


@traceable(name="advisor_agent")
def advise(question, drug, history, tok=None, step=lambda s: None):
    msgs = [{"role": "system", "content": ADVISOR}, {"role": "user", "content": f"Medical history: {json.dumps(history)}\nMedicine: {drug['med_name'] if drug else 'none'}\nQuestion: {question}"}]
    try:
        if drug:
            info = f"{drug['med_name']} ({drug['generic_name']}): {(drug.get('content') or '')[:2500]}"
            first = llm({"messages": msgs, "tools": INFO_TOOL})
            if first.get("tool_calls"):
                msgs += [first, {"role": "tool", "content": info}]; step("Looked up the medicine with the get_drug_info tool")
            else:
                msgs += [{"role": "user", "content": f"Medicine information: {info}"}]; step("Read the medicine record")
        return stream(msgs, tok) if tok else ollama(ADVISOR, msgs[1:])
    except Exception:
        text = (f"{drug['med_name']} contains {drug['generic_name']}. {(drug.get('content') or '')[:400]}" if drug
                else "I couldn't prepare advice just now. Please speak with our pharmacist or a doctor.")
        if tok: tok(text)
        return text


SAFETY = """You are a pharmacy safety checker. Call get_drug_info first. Then decide whether this medicine is unsafe
for this patient's allergies, illnesses, current medicines or pregnancy. Use the drug information and your knowledge of the ingredients.
Finally reply with JSON only: {"conflict": true or false, "reason": "one short sentence"}"""
TOOL = [{"type": "function", "function": {"name": "get_drug_info", "description": "Get composition, uses and side effects of the ordered medicine",
         "parameters": {"type": "object", "properties": {}}}}]


def llm_check(drug, history):
    """Tool-calling check. Can only add a flag, never remove a rule-based one."""
    if not any(str(history.get(k) or "").strip().lower() not in ("", "none", "no") for k in ("allergies", "illnesses", "medications")) and history.get("pregnancy") != "yes":
        return []   # nothing in the history to contradict
    info = json.dumps({"name": drug["med_name"], "composition": drug["generic_name"], "details": (drug.get("content") or "")[:2000]})
    def ask(messages, **extra):
        return llm({"messages": messages, "options": {"temperature": 0}, **extra})
    try:
        msgs = [{"role": "system", "content": SAFETY}, {"role": "user", "content": f"Patient history: {json.dumps(history)}\nOrdered: {drug['med_name']}"}]
        first = ask(msgs, tools=TOOL)
        msgs += [first, {"role": "tool", "content": info}] if first.get("tool_calls") else [{"role": "user", "content": f"Drug information: {info}"}]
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
Sound like a polished support agent. Never invent delivery dates, refunds or charges. Never claim to have changed or deleted anything."""


@traceable(name="support_agent")
def support(question, records, tok=None):
    text = question.lower()
    fixed = (NO_DELETE if DELETE.search(text) else PRIVACY_NOTE if PRIVACY.search(text)
             else "I can't see any orders on your account yet." if records == "No orders." else None)
    if fixed:
        if tok: tok(fixed)
        return fixed
    user = f"Records: {records}\nQuestion: {question}"
    try: return stream([{"role": "system", "content": SUPPORT}, {"role": "user", "content": user}], tok) if tok else ollama(SUPPORT, [{"role": "user", "content": user}])
    except Exception: return "Here are your recent orders:\n" + records


@traceable(name="execution_agent")
def fulfil(event):
    url = os.getenv("WEBHOOK_URL")
    if not url: return
    try: post(url, event, 8)
    except Exception as e: print("Webhook failed:", e)