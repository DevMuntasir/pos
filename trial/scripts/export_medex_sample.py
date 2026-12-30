"""Export a varied sample of MedEx brands to JSON for the ERPNext trial import.

Usage (host, read-only on the source DB):
    python3 -I trial/scripts/export_medex_sample.py ../medex-data-scraper/data/medex.db trial/data/medex-sample.json

Pack parsing (from MedEx "packages"):
    Unit Price info "(5 x 10: ৳ 200.50)" -> strip 10, box 50
    Unit Price info "(100's pack: ৳ 400.00)" -> box 100, no strip
    "100 ml bottle" (no Unit Price) -> sold per bottle (base unit Bottle)

Category is a TRIAL classification only, not a clinical one:
    MedEx antibiotic warning -> antibiotic; a few known sedatives/opioids -> controlled (to test the register);
    antacids, vitamins and similar -> otc; everything else -> prescription.
"""

import json
import re
import sqlite3
import sys

# (dosage form LIKE pattern, how many) — keeps the sample varied.
QUOTAS = [
    ("Tablet%", 230),
    ("Capsule%", 80),
    ("Chewable Tablet%", 10),
    ("Syrup%", 45),
    ("Oral Suspension%", 25),
    ("Powder for Suspension%", 20),
    ("Oral Solution%", 15),
    ("%Injection%", 35),
    ("Cream%", 15),
    ("Ointment%", 10),
    ("Eye Drop%", 10),
    ("Suppository%", 5),
]
CONTROLLED_GENERICS = ("diazepam", "clonazepam", "alprazolam", "midazolam", "lorazepam", "tramadol", "pethidine", "morphine")
OTC_CLASSES = ("Antacids", "Vitamin", "Mineral", "Calcium", "Oral rehydration", "Iron", "Laxative", "Antihistamine")

UNIT_INFO = re.compile(r"\((\d+)\s*x\s*(\d+)\s*:")
PACK_INFO = re.compile(r"\((\d+)'s pack")


def parse_pack(packages: list[dict]) -> dict:
	unit = next((p for p in packages if p.get("label") == "Unit Price"), None)
	if unit:
		info = unit.get("info") or ""
		if m := UNIT_INFO.search(info):
			strips, per_strip = int(m[1]), int(m[2])
			return {"base_uom": "Pcs", "unit_price": unit["price"], "strip_size": per_strip, "box_size": strips * per_strip}
		if m := PACK_INFO.search(info):
			return {"base_uom": "Pcs", "unit_price": unit["price"], "strip_size": None, "box_size": int(m[1])}
		return {"base_uom": "Pcs", "unit_price": unit["price"], "strip_size": None, "box_size": None}
	first = packages[0]
	label = (first.get("label") or "").lower()
	base = "Bottle" if any(w in label for w in ("bottle", "ml", "drop")) else ("Tube" if "tube" in label else "Pcs")
	return {"base_uom": base, "unit_price": first["price"], "strip_size": None, "box_size": None, "pack_label": first.get("label")}


def classify(row, classes: set[str]) -> str:
	if (row["rx_warning"] or "").lower().startswith("antibiotic"):
		return "antibiotic"
	if any(g in (row["generic_name"] or "").lower() for g in CONTROLLED_GENERICS):
		return "controlled"
	if any(any(k.lower() in c.lower() for k in OTC_CLASSES) for c in classes):
		return "otc"
	return "prescription"


def main(db_path: str, out_path: str):
	con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
	con.row_factory = sqlite3.Row
	classes_by_generic: dict[int, set[str]] = {}
	for gid, name in con.execute(
		"select g.generic_id, d.name from generic_drug_classes g join drug_classes d on d.id = g.drug_class_id"
	):
		classes_by_generic.setdefault(gid, set()).add(name)

	base_sql = """select id, name, strength, dosage_form, generic_name, generic_id, company_name, packages, rx_warning
		from brands where detail_status = 'done' and packages like '[{%' and coalesce(availability, '') = ''
		and coalesce(generic_name, '') <> '' and dosage_form like ? order by company_id, id limit ?"""
	seen, out = set(), []

	def add(row):
		packages = json.loads(row["packages"])
		if not packages or not packages[0].get("price"):
			return
		pack = parse_pack(packages)
		classes = classes_by_generic.get(row["generic_id"], set())
		out.append(
			{
				"medex_id": row["id"],
				"brand": row["name"],
				"strength": row["strength"] or "",
				"dosage_form": row["dosage_form"],
				"generic": row["generic_name"],
				"manufacturer": row["company_name"],
				"drug_classes": sorted(classes),
				"category": classify(row, classes),
				**pack,
			}
		)
		seen.add(row["id"])

	# Always include the controlled generics so the register can be tested.
	for g in CONTROLLED_GENERICS:
		for row in con.execute(
			base_sql.replace("dosage_form like ?", "lower(generic_name) like ?"), (f"%{g}%", 2)
		):
			if row["id"] not in seen:
				add(row)
	for pattern, n in QUOTAS:
		for row in con.execute(base_sql, (pattern, n * 3)):
			if sum(1 for r in out if _matches(r["dosage_form"], pattern)) >= n:
				break
			if row["id"] not in seen:
				add(row)

	with open(out_path, "w", encoding="utf-8") as f:
		json.dump(out, f, ensure_ascii=False, indent=1)
	counts: dict[str, int] = {}
	for r in out:
		counts[r["category"]] = counts.get(r["category"], 0) + 1
	print(f"{len(out)} items -> {out_path}; by category: {counts}")


def _matches(value: str, pattern: str) -> bool:
	return re.fullmatch(pattern.replace("%", ".*"), value or "", re.I) is not None


if __name__ == "__main__":
	main(*sys.argv[1:3])
