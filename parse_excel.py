"""
parse_excel.py
Parses the institute's Lab_Status.xlsx into a clean normalized JSON file.

Source layout (sheet: 'Lab Occupancy'):
  Header row 3: LABS | CAPACITY | B - (09:00-11:00) | C - (11:00-01:00) | D | E | F | G
  Header row 4: each slot has two sub-columns -> M/W/F | T/T/S
  Rows 5+    : Campus | Lab name | Capacity | 12 status cells (6 slots * 2 day-groups)

Symbols:
  ✔  -> Free
  ⨯  -> Busy
  𝒩  -> NAVTTC (treated as Busy/Occupied)
  ⏲  -> Upcoming/Reserved (treated as Busy)
"""
import json
from openpyxl import load_workbook


# Time slot definitions (24-hour). The sheet uses C-(11:00-01:00) style which means 11AM-1PM.
SLOTS = [
    {"code": "B", "label": "09:00-11:00", "start": "09:00", "end": "11:00"},
    {"code": "C", "label": "11:00-13:00", "start": "11:00", "end": "13:00"},
    {"code": "D", "label": "13:00-15:00", "start": "13:00", "end": "15:00"},
    {"code": "E", "label": "15:00-17:00", "start": "15:00", "end": "17:00"},
    {"code": "F", "label": "17:00-19:00", "start": "17:00", "end": "19:00"},
    {"code": "G", "label": "19:00-21:00", "start": "19:00", "end": "21:00"},
]

DAY_GROUPS = {
    "M/W/F": ["Monday", "Wednesday", "Friday"],
    "T/T/S": ["Tuesday", "Thursday", "Saturday"],
}

STATUS_MAP = {
    "✔": "Free",
    "⨯": "Busy",
    "𝒩": "Busy",      # NAVTTC class
    "⏲": "Busy",      # Upcoming reservation
}


def _format_lab_name(raw, campus):
    """Lab cell can be a string ('G01') or a float (101.0). Normalize."""
    if raw is None:
        return None
    if isinstance(raw, float):
        # Numeric room codes like 101.0 -> "Room 101"
        return f"Room {int(raw)}"
    return str(raw).strip()


def parse_status(cell):
    if cell is None:
        return "Unknown"
    s = str(cell).strip()
    return STATUS_MAP.get(s, "Unknown")


def parse_workbook(xlsx_path, json_out_path):
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    ws = wb["Lab Occupancy"]

    rows = list(ws.iter_rows(values_only=True))
    # Data starts at row index 5 (0-based). Stop when both campus & lab are empty.
    data_rows = []
    current_campus = None
    for i in range(5, len(rows)):
        row = rows[i]
        if not row:
            continue
        campus_cell = row[1]
        lab_cell = row[2]
        capacity = row[3]

        if campus_cell:
            current_campus = str(campus_cell).strip()

        if lab_cell is None:
            continue

        lab_name = _format_lab_name(lab_cell, current_campus)
        if lab_name is None:
            continue

        # Status cells: columns 4-15 (12 cells = 6 slots x 2 day-groups)
        status_cells = row[4:16]
        if len(status_cells) < 12:
            continue

        records = []
        for slot_idx, slot in enumerate(SLOTS):
            mwf_cell = status_cells[slot_idx * 2]
            tts_cell = status_cells[slot_idx * 2 + 1]

            mwf_status = parse_status(mwf_cell)
            tts_status = parse_status(tts_cell)

            for day in DAY_GROUPS["M/W/F"]:
                records.append({
                    "campus": current_campus,
                    "lab": lab_name,
                    "capacity": int(capacity) if isinstance(capacity, (int, float)) else None,
                    "day": day,
                    "slot_code": slot["code"],
                    "time_slot": slot["label"],
                    "start_time": slot["start"],
                    "end_time": slot["end"],
                    "status": mwf_status,
                })
            for day in DAY_GROUPS["T/T/S"]:
                records.append({
                    "campus": current_campus,
                    "lab": lab_name,
                    "capacity": int(capacity) if isinstance(capacity, (int, float)) else None,
                    "day": day,
                    "slot_code": slot["code"],
                    "time_slot": slot["label"],
                    "start_time": slot["start"],
                    "end_time": slot["end"],
                    "status": tts_status,
                })
        data_rows.extend(records)

    with open(json_out_path, "w", encoding="utf-8") as f:
        json.dump(data_rows, f, indent=2, ensure_ascii=False)

    print(f"✓ Parsed {len(data_rows)} schedule entries -> {json_out_path}")
    # Quick summary
    labs = sorted({(r["campus"], r["lab"]) for r in data_rows})
    print(f"✓ Found {len(labs)} unique labs across campuses:")
    for c, l in labs:
        print(f"    {c} - {l}")


if __name__ == "__main__":
    parse_workbook("Lab_Status.xlsx", "lab_schedule.json")
