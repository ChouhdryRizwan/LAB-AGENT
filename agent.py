"""
agent.py
LabBot - strict-scope conversational agent for lab availability.
Uses Gemini when available, with rule-based fallbacks when Gemini is overloaded.
"""

import json
import re
from google import genai
from google.genai import types
from schedule_manager import ScheduleManager


def configure_gemini(api_key: str):
    """Returns a configured Gemini client."""
    return genai.Client(api_key=api_key)


PARSER_SYSTEM_PROMPT = """You are the intent parser for LabBot.
Return JSON only.

Return this JSON:
{
  "intent": "check_availability" | "list_free_slots" | "list_free_labs" | "greeting" | "help" | "off_topic",
  "lab": string or null,
  "campus": "CAMPUS I" or "CAMPUS II" or null,
  "day": "Monday" | "Tuesday" | "Wednesday" | "Thursday" | "Friday" | "Saturday" | "MWF" | "TTS" | null,
  "time": "HH:MM" or null,
  "time_range": [start, end] or null
}

Rules:
- Lab availability questions are on-topic.
- "7 to 9" means ["19:00", "21:00"].
- "10 AM" means "10:00".
- Campus 1 = CAMPUS I.
- Campus 2 = CAMPUS II.
- Return JSON only.
"""


RESPONSE_SYSTEM_PROMPT = """You are LabBot.
You only answer lab availability questions.
Be brief, friendly, and professional.
Use only the lookup data.
"""


DAY_GROUPS = {
    "MWF": ["Monday", "Wednesday", "Friday"],
    "TTS": ["Tuesday", "Thursday", "Saturday"],
}


def expand_day(day):
    if not day:
        return []
    d = day.strip().upper().replace("/", "")
    if d in DAY_GROUPS:
        return DAY_GROUPS[d]
    return [day.strip().title()]


class LabAgent:
    def __init__(
        self,
        client,
        schedule_path="lab_schedule.json",
        model_name="gemini-2.5-flash",
        debug=False,
    ):
        self.client = client
        self.model_name = model_name
        self.schedule = ScheduleManager(schedule_path)
        self.debug = debug
        self._last_intent = None

    # ============================================================
    # Gemini parser with fallback
    # ============================================================
    def _parse_intent(self, user_message: str) -> dict:
        prompt = (
            f"{PARSER_SYSTEM_PROMPT}\n\n"
            f'User message: """{user_message}"""\n\n'
            f"JSON:"
        )

        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                ),
            )

            raw = (response.text or "").strip()
            text = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()
            parsed = json.loads(text)

            self._last_intent = {"raw": raw, "parsed": parsed}
            return parsed

        except Exception as e:
            parsed = self._fallback_parse(user_message)
            parsed["_llm_error"] = str(e)

            self._last_intent = {"raw": "", "parsed": parsed}
            return parsed

    # ============================================================
    # Rule-based parser fallback
    # ============================================================
    def _fallback_parse(self, msg: str) -> dict:
        text = msg.lower().strip()

        if text in ["hi", "hello", "hey", "salam", "assalamualaikum"]:
            return self._intent("greeting")

        if any(x in text for x in ["help", "what can you do", "how to use"]):
            return self._intent("help")

        lab_words = ["lab", "room", "g01", "g02", "g03", "b01", "b02", "b03", "b04", "b05", "b06", "seminar"]
        availability_words = ["free", "available", "availability", "busy", "open"]

        is_lab_related = any(w in text for w in lab_words)
        is_availability_related = any(w in text for w in availability_words)

        intent = "check_availability" if is_lab_related or is_availability_related else "off_topic"

        lab = self._extract_lab(text)
        campus = self._extract_campus(text)
        day = self._extract_day(text)
        time, time_range = self._extract_time(text)

        return {
            "intent": intent,
            "lab": lab,
            "campus": campus,
            "day": day,
            "time": time,
            "time_range": time_range,
        }

    def _intent(self, kind: str) -> dict:
        return {
            "intent": kind,
            "lab": None,
            "campus": None,
            "day": None,
            "time": None,
            "time_range": None,
        }

    def _extract_lab(self, text: str):
        match = re.search(
            r"\b(g\d{2}|b\d{2}|room\s*\d{3}|lab\s*\d{3}|seminar)\b",
            text,
            re.IGNORECASE,
        )

        if not match:
            return None

        lab = match.group(1).strip()

        if lab.lower().startswith("lab"):
            number = re.findall(r"\d{3}", lab)
            if number:
                return f"Room {number[0]}"

        if lab.lower().startswith("room"):
            number = re.findall(r"\d{3}", lab)
            if number:
                return f"Room {number[0]}"

        if lab.lower() == "seminar":
            return "Seminar"

        return lab.upper()

    def _extract_campus(self, text: str):
        if re.search(r"\bcampus\s*(1|i)\b", text):
            return "CAMPUS I"

        if re.search(r"\bcampus\s*(2|ii)\b", text):
            return "CAMPUS II"

        return None

    def _extract_day(self, text: str):
        if re.search(r"\bmwf\b|m/w/f|mon\s+wed\s+fri", text):
            return "MWF"

        if re.search(r"\btts\b|t/t/s|tue\s+thu\s+sat", text):
            return "TTS"

        day_map = {
            "monday": "Monday",
            "mon": "Monday",
            "tuesday": "Tuesday",
            "tue": "Tuesday",
            "wednesday": "Wednesday",
            "wed": "Wednesday",
            "thursday": "Thursday",
            "thu": "Thursday",
            "thur": "Thursday",
            "friday": "Friday",
            "fri": "Friday",
            "saturday": "Saturday",
            "sat": "Saturday",
        }

        for key, value in day_map.items():
            if re.search(rf"\b{key}\b", text):
                return value

        return None

    def _extract_time(self, text: str):
        range_match = re.search(
            r"\b(\d{1,2})\s*(?::\d{2})?\s*(am|pm)?\s*(?:to|-)\s*(\d{1,2})\s*(?::\d{2})?\s*(am|pm)?\b",
            text,
        )

        if range_match:
            start_hour = int(range_match.group(1))
            start_suffix = range_match.group(2)
            end_hour = int(range_match.group(3))
            end_suffix = range_match.group(4)

            if end_suffix and not start_suffix:
                start_suffix = end_suffix

            start_hour = self._normalize_hour(start_hour, start_suffix, is_range_start=True)
            end_hour = self._normalize_hour(end_hour, end_suffix, is_range_start=False)

            start = f"{start_hour:02d}:00"
            end = f"{end_hour:02d}:00"

            return start, [start, end]

        single_match = re.search(r"\b(\d{1,2})\s*(?::\d{2})?\s*(am|pm)\b", text)

        if single_match:
            hour = int(single_match.group(1))
            suffix = single_match.group(2)
            hour = self._normalize_hour(hour, suffix)
            return f"{hour:02d}:00", None

        return None, None

    def _normalize_hour(self, hour: int, suffix=None, is_range_start=True):
        if suffix == "pm" and hour != 12:
            return hour + 12

        if suffix == "am" and hour == 12:
            return 0

        if suffix == "am":
            return hour

        # No AM/PM given.
        # Institute hours are 09:00–21:00.
        if hour < 9:
            return hour + 12

        return hour

    # ============================================================
    # Gemini response with fallback
    # ============================================================
    def _generate_reply(self, user_message: str, lookup_result: dict) -> str:
        prompt = (
            f"{RESPONSE_SYSTEM_PROMPT}\n\n"
            f'User asked: """{user_message}"""\n\n'
            f"Lookup result:\n{json.dumps(lookup_result, indent=2)}\n\n"
            f"Reply:"
        )

        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.4),
            )

            return (response.text or "").strip()

        except Exception:
            return self._format_lookup_reply(lookup_result)

    def _format_lookup_reply(self, payload: dict) -> str:
        query_type = payload.get("query")

        if query_type == "check_availability":
            results = payload.get("results_per_day", [])
            lines = []

            for r in results:
                lab = r.get("lab") or payload.get("user_lab")
                day = r.get("queried_day") or payload.get("user_day")

                if not r.get("ok"):
                    lines.append(f"I couldn't find {lab}. Please check the lab name or campus.")
                elif r.get("is_free"):
                    lines.append(f"Yes, {lab} is free on {day} at that time.")
                else:
                    lines.append(f"No, {lab} is busy on {day} at that time.")

                    alternatives = r.get("alternatives") or []
                    if alternatives:
                        alt_names = []
                        for alt in alternatives[:4]:
                            alt_lab = alt.get("lab")
                            alt_campus = alt.get("campus")
                            if alt_lab and alt_campus:
                                alt_names.append(f"{alt_lab} ({alt_campus})")

                        if alt_names:
                            lines.append("Alternatives: " + ", ".join(alt_names) + ".")

            return " ".join(lines) if lines else "I couldn't check availability right now."

        if query_type == "list_free_slots":
            results = payload.get("results", [])
            if not results:
                return "I couldn't find free slots for that lab and day."

            return "I found free slots for that lab. Please check the displayed schedule details."

        if query_type == "list_free_labs":
            free_by_day = payload.get("free_by_day", [])
            lines = []

            for item in free_by_day:
                day = item.get("day")
                labs = item.get("free_labs", [])

                names = []
                for lab in labs[:5]:
                    lab_name = lab.get("lab")
                    campus = lab.get("campus")
                    if lab_name and campus:
                        names.append(f"{lab_name} ({campus})")

                if names:
                    lines.append(f"Free labs on {day}: " + ", ".join(names) + ".")
                else:
                    lines.append(f"I couldn't find free labs on {day} at that time.")

            return " ".join(lines)

        return "I checked the schedule, but couldn't generate a detailed reply."

    # ============================================================
    # Schedule helpers
    # ============================================================
    def _check_for_days(self, lab, days, time, campus=None):
        results = []

        for d in days:
            r = self.schedule.check_availability(lab, d, time, campus_query=campus)
            r["queried_day"] = d
            results.append(r)

        return results

    # ============================================================
    # Main handler
    # ============================================================
    def handle(self, user_message: str) -> str:
        if not user_message or not user_message.strip():
            return "Please ask me about lab availability — for example, Is Room 101 free at 2 PM on Thursday?"

        intent = self._parse_intent(user_message)
        kind = intent.get("intent", "off_topic")

        if kind == "off_topic":
            return (
                "I'm LabBot — I can only help with lab availability. "
                "Try: Is G01 free at 10 AM Saturday?"
            )

        if kind == "greeting":
            return (
                "Hello! I'm LabBot 👋. Ask me about lab availability — "
                "for example, Is Room 101 free at 2 PM Thursday?"
            )

        if kind == "help":
            return (
                "I can answer questions like:\n\n"
                "- Is Room 101 free at 2 PM Thursday?\n"
                "- Is G01 available 7 to 9 TTS?\n"
                "- Which labs are free at 3 PM Wednesday?\n"
                "- What slots are free in G01 on Monday?\n\n"
                "Operating hours: 09:00–21:00, Monday–Saturday."
            )

        if kind == "check_availability":
            lab = intent.get("lab")
            day = intent.get("day")
            time = intent.get("time")
            time_range = intent.get("time_range")
            campus = intent.get("campus")

            missing = []

            if not lab:
                missing.append("lab name")
            if not day:
                missing.append("day")
            if not time and not time_range:
                missing.append("time")

            if missing:
                return (
                    f"I need a bit more info — please tell me the {', '.join(missing)}. "
                    f"Example: Is Room 101 free at 2 PM on Thursday?"
                )

            days = expand_day(day)
            check_time = time_range[0] if time_range else time

            results = self._check_for_days(lab, days, check_time, campus=campus)

            for r in results:
                if r.get("ok") and not r.get("is_free"):
                    alternatives = self.schedule.alternative_labs_at(
                        r["queried_day"],
                        check_time,
                        exclude=(r["campus"], r["lab"]),
                    )
                    r["alternatives"] = alternatives[:5]

            payload = {
                "query": "check_availability",
                "user_lab": lab,
                "user_day": day,
                "user_time": time or check_time,
                "user_time_range": time_range,
                "results_per_day": results,
            }

            return self._generate_reply(user_message, payload)

        if kind == "list_free_slots":
            lab = intent.get("lab")
            day = intent.get("day")
            campus = intent.get("campus")

            if not lab or not day:
                return "Please tell me the lab and day — for example, Free slots in G01 on Monday?"

            days = expand_day(day)
            all_results = []

            for d in days:
                got = self.schedule.free_slots_for_lab_day(lab, d, campus_query=campus)

                for g in got:
                    g["day"] = d

                all_results.extend(got)

            payload = {
                "query": "list_free_slots",
                "user_lab": lab,
                "user_day": day,
                "results": all_results,
            }

            return self._generate_reply(user_message, payload)

        if kind == "list_free_labs":
            day = intent.get("day")
            time = intent.get("time")
            time_range = intent.get("time_range")
            check_time = time_range[0] if time_range else time

            if not day or not check_time:
                return "Please tell me the day and time — for example, Which labs are free at 3 PM Wednesday?"

            days = expand_day(day)
            free_by_day = []

            for d in days:
                free = self.schedule.alternative_labs_at(d, check_time, exclude=None)
                free_by_day.append({"day": d, "free_labs": free})

            payload = {
                "query": "list_free_labs",
                "user_day": day,
                "user_time": time or check_time,
                "free_by_day": free_by_day,
            }

            return self._generate_reply(user_message, payload)

        return "I can only help with lab availability. Try: Is Room 101 free at 2 PM Thursday?"