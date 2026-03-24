"""
Run once to parse the xlsx and build data/entries.json.
Usage: python data_loader.py path/to/file.xlsx
"""
import sys, re, json, os, zipfile, hashlib, shutil
from pathlib import Path
import pandas as pd
from PIL import Image


def parse_pub_info(text: str):
    writer, date, pages = "", "", ""
    m = re.search(r"\bby\s+([A-Z][^\n]+?)(?:\n|$)", text)
    if not m:
        m = re.search(r"\bby\s+([A-Z].+?)(?:[,;](?:\s|$)|$)", text)
    if m:
        writer = re.sub(r"[,.]$", "", m.group(1).strip())

    months = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    m = re.search(rf"({months}\.?\s+\d+\.?,?\s*\d{{4}})", text)
    if m:
        date = m.group(1).strip().rstrip(".,")

    m = re.search(r"\bp(?:age)?s?\.?\s*(\d[\d\s\-,]+)(?:\.|,|$)", text)
    if m:
        pages = "p. " + m.group(1).strip().rstrip(".,")

    return writer, date, pages


def extract_logos(xlsx_path: str, static_logos_dir: str) -> dict:
    """Extract unique newspaper logo images from xlsx, return row->hash map."""
    import openpyxl
    os.makedirs(static_logos_dir, exist_ok=True)

    wb = openpyxl.load_workbook(xlsx_path)
    ws = wb.active

    row_hash = {}
    hash_file = {}

    for img in ws._images:
        try:
            row = img.anchor._from.row
            col = img.anchor._from.col
            if col != 1:  # only col B = newspaper logo
                continue
            img.ref.seek(0)
            data = img.ref.read()
            h = hashlib.md5(data).hexdigest()[:8]
            fmt = img.format or "jpeg"
            row_hash[row] = h
            if h not in hash_file:
                fname = f"logo_{h}.{fmt}"
                dest = os.path.join(static_logos_dir, fname)
                with open(dest, "wb") as f:
                    f.write(data)
                hash_file[h] = fname
        except Exception:
            pass

    return {"row_hash": row_hash, "hash_file": hash_file}


def build_entries(xlsx_path: str) -> list:
    df = pd.read_excel(xlsx_path, sheet_name="Sheet1", header=None)
    entries = []
    for i, row in df.iterrows():
        fields_raw = []
        for j in range(11):
            v = row[j]
            if pd.notna(v) and str(v).strip():
                fields_raw.append({"col": j, "value": str(v).strip()})
        if not fields_raw:
            continue

        fmap = {f["col"]: f["value"] for f in fields_raw}
        pub_raw = fmap.get(4, "")
        article_title = fmap.get(3, "") or fmap.get(2, "")
        writer, date, pages = parse_pub_info(pub_raw)

        content = []
        seen = {pub_raw, article_title, fmap.get(0, "")}
        for col in [5, 6, 7, 8, 9, 10]:
            v = fmap.get(col, "")
            if v and v not in seen:
                content.append(v)
                seen.add(v)

        entries.append({
            "id": int(i),
            "subject": fmap.get(0, ""),
            "article_title": article_title,
            "writer": writer,
            "date": date,
            "pages": pages,
            "pub_raw": pub_raw,
            "content": content,
        })
    return entries


def main():
    xlsx_path = sys.argv[1] if len(sys.argv) > 1 else "data/source.xlsx"
    if not os.path.exists(xlsx_path):
        print(f"ERROR: {xlsx_path} not found")
        sys.exit(1)

    base = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(base, "data")
    os.makedirs(data_dir, exist_ok=True)

    print("Parsing entries...")
    entries = build_entries(xlsx_path)
    with open(os.path.join(data_dir, "entries.json"), "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False)
    print(f"  → {len(entries)} entries saved")

    print("Extracting newspaper logos...")
    logo_data = extract_logos(xlsx_path, os.path.join(base, "static", "logos"))
    with open(os.path.join(data_dir, "logo_map.json"), "w") as f:
        json.dump(logo_data, f)
    print(f"  → {len(logo_data['hash_file'])} unique logos extracted")

    print("Done! Now run: uvicorn main:app --reload")


if __name__ == "__main__":
    main()
