from backend.engine import check
H = {"allergies":"","illnesses":"","medications":"","pregnancy":"no","sex":"male","age":30}
def drug(g, rx=""): return {"generic_name": g, "prescription_required": rx}
def test_clear(): assert check(drug("Paracetamol"), H) == []
def test_allergy(): assert check(drug("Amoxicillin"), {**H, "allergies":"penicillin"})
def test_condition(): assert check(drug("Ibuprofen"), {**H, "illnesses":"kidney disease"})
def test_ordinary_drug_passes(): assert check(drug("Azithromycin (500mg)"), {**H, "illnesses":"asthma"}) == []
def test_sleeping_pill_needs_review(): assert check(drug("Zolpidem (10mg)"), H)
