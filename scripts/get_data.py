"""Download dmedhi/indian-medicines into data/medicines.csv. Price, stock and expiry are MADE UP (not in the dataset)."""
import csv, hashlib, re
from datetime import date, timedelta
from datasets import load_dataset

split = lambda s: re.sub(r"\s+(?=[A-Z])", ", ", (s or "").strip())
cols = "med_name,generic_name,disease_name,drug_content,img_urls,final_price,stock,expiry".split(",")
with open("data/medicines.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(cols); n = 0
    for r in load_dataset("dmedhi/indian-medicines", split="train"):
        h = int(hashlib.md5(r["name"].encode()).hexdigest(), 16)
        w.writerow([r["name"], r["composition"], split(r["uses"]),
                    f"Uses\n{split(r['uses'])}.\n\nSide effects\n{split(r['side_effects'])}.", r["image_url"],
                    20 + h % 480, h % 120, date(2026, 12, 1) + timedelta(days=h % 900)])
        n += 1
print(n, "medicines written")
