"""
schedule_manager.py
All read operations on the lab schedule JSON.
"""
import json
import re
from datetime import datetime


class ScheduleManager:
    def __init__(self, json_path="lab_schedule.json"):
        with open(json_path, "r", encoding="utf-8") as f:
            self.data = json.load(f)

    # ---------- discovery helpers ----------
    def get_all_labs(self):
        seen = []
        for r in self.data:
            key = (r["campus"], r["lab"])
            if key not in seen:
                seen.append(key)
        return seen  # list of (campus, lab)

    def get_all_days(self):
        return ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

    def get_all_slots(self):
        seen = []
        for r in self.data:
            if r["time_slot"] not in seen:
                seen.append(r["time_slot"])
        return seen

    # ---------- matching helpers ----------
    @staticmethod
    def _normalize(s):
        return str(s).strip().lower().replace(" ", "")

    def _find_lab(self, lab_query, campus_query=None):
        """Fuzzy-match a lab name. Returns list of matching (campus, lab) tuples.

        Priority:
          1. Exact match on lab name (e.g. 'G01' -> only G01)
          2. Contains match (e.g. 'g0' inside 'g01')
          3. Number-based fuzzy match for casual phrasing ('lab 3' -> G03, B03, Room 103)
        """
        if not lab_query:
            return []
        q = self._normalize(lab_query)
        # Strip leading "lab" since it's a generic prefix (e.g., "lab 3" -> "3")
        q_stripped = re.sub(r"^lab", "", q).strip()
        # Pull out the trailing number from query, if any
        q_digits = re.search(r"\d+", q_stripped)
        q_num = q_digits.group(0) if q_digits else None

        cq = self._normalize(campus_query) if campus_query else None
        all_labs = self.get_all_labs()

        def campus_ok(campus):
            if not cq:
                return True
            return cq == self._normalize(campus)

        # --- pass 1: exact match ---
        exact = [(c, l) for c, l in all_labs
                 if campus_ok(c) and (self._normalize(l) == q or self._normalize(l) == q_stripped)]
        if exact:
            return exact

        # --- pass 2: substring match (only if query is a code-like token) ---
        # Avoid matching "Room 101" by user typing just "1"
        if len(q_stripped) >= 2 and not q_stripped.isdigit():
            contains = [(c, l) for c, l in all_labs
                        if campus_ok(c) and q_stripped in self._normalize(l)]
            if contains:
                return contains

        # --- pass 3: number-based fuzzy match ('lab 3' -> *03 endings) ---
        if q_num:
            num_matches = []
            for c, l in all_labs:
                if not campus_ok(c):
                    continue
                lab_num_match = re.search(r"\d+", self._normalize(l))
                if not lab_num_match:
                    continue
                lab_num = lab_num_match.group(0)
                # Exact digit match (e.g., 101 -> Room 101)
                if lab_num == q_num:
                    num_matches.append((c, l))
                # Trailing-digits match for short queries: '3' -> '03', '01' -> '01'
                elif len(q_num) <= 2 and lab_num.endswith(q_num.zfill(2)):
                    num_matches.append((c, l))
            if num_matches:
                return num_matches

        return []

    @staticmethod
    def _time_in_slot(query_time, start, end):
        try:
            q = datetime.strptime(query_time.strip(), "%H:%M").time()
            s = datetime.strptime(start, "%H:%M").time()
            e = datetime.strptime(end, "%H:%M").time()
            return s <= q < e
        except Exception:
            return False

    def _find_slot(self, time_query):
        """Find slot that contains this time. Returns time_slot string or None."""
        for r in self.data:
            if self._time_in_slot(time_query, r["start_time"], r["end_time"]):
                return r["time_slot"]
        return None

    # ---------- core query API ----------
    def check_availability(self, lab_query, day, time_query, campus_query=None):
        """Returns a structured result dict."""
        # Normalize day
        day_norm = day.strip().title() if day else None

        # Find labs matching the query
        labs = self._find_lab(lab_query, campus_query)
        if not labs:
            return {
                "ok": False,
                "error": "lab_not_found",
                "message": f"I couldn't find a lab matching '{lab_query}'.",
            }
        if len(labs) > 1 and not campus_query:
            # Ambiguous - same lab number exists in both campuses
            return {
                "ok": False,
                "error": "ambiguous_lab",
                "message": f"'{lab_query}' exists in multiple campuses. Please specify a campus.",
                "options": labs,
            }
        campus, lab = labs[0]

        # Find the matching slot
        slot_label = self._find_slot(time_query)
        if not slot_label:
            return {
                "ok": False,
                "error": "invalid_time",
                "message": f"'{time_query}' is outside the lab operating hours (09:00 - 21:00).",
            }

        # Locate record
        for r in self.data:
            if (r["campus"] == campus and r["lab"] == lab
                    and r["day"] == day_norm and r["time_slot"] == slot_label):
                return {
                    "ok": True,
                    "campus": campus,
                    "lab": lab,
                    "day": day_norm,
                    "time_slot": slot_label,
                    "status": r["status"],
                    "is_free": r["status"] == "Free",
                    "capacity": r.get("capacity"),
                }

        return {
            "ok": False,
            "error": "no_record",
            "message": f"No schedule data for {lab} on {day_norm} at {time_query}.",
        }

    def free_slots_for_lab_day(self, lab_query, day, campus_query=None):
        labs = self._find_lab(lab_query, campus_query)
        if not labs:
            return []
        results = []
        for campus, lab in labs:
            slots = [r for r in self.data
                     if r["campus"] == campus and r["lab"] == lab
                     and r["day"].lower() == day.lower() and r["status"] == "Free"]
            results.append({"campus": campus, "lab": lab,
                            "free_slots": [s["time_slot"] for s in slots]})
        return results

    def alternative_labs_at(self, day, time_query, exclude=None):
        """Return all labs that are FREE at given day+time."""
        slot_label = self._find_slot(time_query)
        if not slot_label:
            return []
        results = []
        for r in self.data:
            if r["day"].lower() == day.lower() and r["time_slot"] == slot_label and r["status"] == "Free":
                key = (r["campus"], r["lab"])
                if exclude and key == exclude:
                    continue
                results.append({"campus": r["campus"], "lab": r["lab"], "time_slot": r["time_slot"]})
        return results
