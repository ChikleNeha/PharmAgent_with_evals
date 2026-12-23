"""Contraindication rules and refill scoring. No LLM. Fails closed: unknown means review."""
import random, re
from datetime import date, timedelta
from sklearn.ensemble import RandomForestClassifier

# ingredient: (allergy words, condition words, interacting medicines, pregnancy/nursing caution)
# DEMO RULES: a pharmacist must verify and extend these before any real use.
RULES = {
 "paracetamol": (["paracetamol","acetaminophen"], ["liver","hepatitis","cirrhosis"], ["paracetamol","acetaminophen"], False),
 "ibuprofen": (["ibuprofen","nsaid","aspirin"], ["kidney","renal","ulcer","hypertension","blood pressure","asthma","heart","liver"], ["warfarin","aspirin","clopidogrel","ibuprofen","diclofenac","naproxen","lithium","methotrexate"], True),
 "cetirizine": (["cetirizine","hydroxyzine"], ["kidney","renal"], ["alprazolam","diazepam","cetirizine"], True),
 "amoxicillin": (["amoxicillin","penicillin"], ["kidney","renal","mononucleosis"], ["methotrexate","warfarin"], True),
 "metformin": (["metformin"], ["kidney","renal","liver","heart failure"], ["insulin","glimepiride"], True),
}
# Always needs a pharmacist: sedatives/sleeping pills, opioids, psychiatric, epilepsy, blood thinners,
# cancer drugs, abortion drugs, steroids and anything injected. Extend with a pharmacist.
HIGH_RISK = re.compile(r"zolpidem|zopiclone|melatonin|[a-z]+zepam|alprazolam|chlordiazepoxide|clobazam|barbit|tramadol|codeine|morphine|fentanyl|tapentadol|buprenorphine|ketamine|amitriptyline|sertraline|fluoxetine|escitalopram|olanzapine|quetiapine|risperidone|lithium|phenytoin|valpro|carbamazepine|pregabalin|gabapentin|warfarin|heparin|acenocoumarol|methotrexate|[a-z]+mab\b|[a-z]+tinib|cyclophosphamide|cisplatin|mifepristone|misoprostol|prednisolone|dexamethasone|isotretinoin")
NONE = {"", "none", "no", "nil", "na", "n/a"}

def terms(text):
    text = (text or "").lower().replace("amoxycillin","amoxicillin")
    return [t for t in (x.strip().lower() for x in re.split(r"[,;\n]", text or "")) if t not in NONE]

def check(drug, h):
    """Return reasons this drug needs pharmacist review ([] = auto-approvable)."""
    flags = []
    rx = (drug["prescription_required"] or "").strip().lower()
    if rx and rx not in ("no","not required","otc","false","0","nan","none") and "not req" not in rx and "no rx" not in rx:
        flags.append("Prescription-only medicine")
    allergies, ills, meds = (terms(h.get(k)) for k in ("allergies","illnesses","medications"))
    preg, age = h.get("pregnancy","unknown"), h.get("age")
    generic = re.sub(r"\([^)]*\)|\d+(\.\d+)?\s*(mg|mcg|g|ml|%)(\s*/\s*\d*\s*(ml|g))?", " ", (drug["generic_name"] or "").lower()).replace("acetaminophen","paracetamol").replace("amoxycillin","amoxicillin")
    parts = [p.strip() for p in re.split(r"\+|,|/| and ", generic) if p.strip()]
    form = str(drug.get("med_name","")).lower()
    for part in [p.strip() for p in re.split(r"\+|,|/| and ", generic) if p.strip()] or ["unknown"]:
        name = next((k for k in RULES if k in part), None)
        for a in allergies:
            if len(a) > 2 and a in part: flags.append(f"Allergy: {a}")
        if not name:
            continue
        al, cond, inter, preg_risk = RULES[name]
        flags += [f"Allergy: {a} (relates to {name})" for a in allergies if any(w in a for w in al)]
        flags += [f"Condition: {i} with {name}" for i in ills if any(w in i for w in cond)]
        flags += [f"Current medicine: {m} with {name}" for m in meds if any(w in m for w in inter)]
        if preg_risk and preg == "yes": flags.append(f"Pregnancy/nursing: check {name}")
    if HIGH_RISK.search(f"{generic} {form}") or re.search("injection|infusion", form):
        flags.append("High-risk medicine: pharmacist approval needed")
    if age is not None and age < 12: flags.append("Patient is under 12")
    return sorted(set(flags))

def _model():
    """RandomForest on synthetic adherence data: [order_count, medicines, tenure_days]."""
    r = random.Random(42)
    X = [[r.randint(1,12), r.randint(1,6), r.randint(1,720)] for _ in range(600)]
    y = [int(x[0]/12 - x[1]/20 + x[2]/2000 + r.gauss(0,.15) > .4) for x in X]
    return RandomForestClassifier(n_estimators=60, min_samples_leaf=8, random_state=42).fit(X, y)

MODEL = _model()

def refill(last_order, days_supply, order_count, medicines, tenure):
    due = date.fromisoformat(last_order) + timedelta(days=days_supply or 30)
    p = float(MODEL.predict_proba([[order_count, medicines, tenure]])[0][1])
    if order_count < 2 or .35 < p < .65:
        risk, method = ("due" if due <= date.today() else "upcoming"), "rule"
    else:
        risk, method = ("low" if p >= .65 else "high"), "model (synthetic training)"
    return {"next_refill": due.isoformat(), "risk": risk, "method": method}
