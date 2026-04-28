# 🧪 LabBot — Lab Availability AI Agent

A conversational AI agent built for educational institutes. Staff can ask natural-language questions like *"Is Room 101 free at 2 PM Thursday?"* instead of messaging lab incharges manually.

Powered by **Google Gemini** + **Streamlit**, with the lab schedule loaded from your institute's `Lab_Status.xlsx` file.

---

## ✨ Features

- ✅ **Natural-language queries** — *"Is G01 free at 10 AM Monday?"*
- 🚫 **Strictly on-topic** — politely refuses anything unrelated to lab availability
- 🏢 **Suggests alternatives** — if the asked lab is busy, recommends other free labs at the same time
- 📅 **Lists free slots** for a given lab/day, and **lists free labs** for a given day/time
- 🎯 **Real data** — parses your actual `Lab_Status.xlsx` (27 labs across CAMPUS I & II)

---

## 📁 Project Structure

```
lab_agent/
├── Lab_Status.xlsx         # Your institute's source schedule (input)
├── parse_excel.py          # Converts the Excel into clean JSON
├── lab_schedule.json       # Normalized schedule (auto-generated)
├── schedule_manager.py     # Fast lookups (free/busy, alternatives)
├── agent.py                # Gemini-powered conversational agent
├── app.py                  # Streamlit web UI
├── requirements.txt
└── README.md
```

---

## 🚀 Setup & Run

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Get a free Gemini API key
Go to **https://aistudio.google.com/apikey** and create one (it takes 10 seconds).

### 3. Generate the schedule JSON from your Excel
```bash
python parse_excel.py
```
This produces `lab_schedule.json` (already done — re-run whenever the Excel is updated).

### 4. Launch the Streamlit app
```bash
streamlit run app.py
```
Open the URL it prints (usually http://localhost:8501), paste your **Gemini API key** in the sidebar, and start chatting.

> Tip: you can also set the key once via environment variable:
> ```bash
> export GEMINI_API_KEY="your_key_here"
> streamlit run app.py
> ```

---

## 💬 Example Conversations

**Check availability**
> 🧑 *Is Room 101 free at 2 PM on Thursday?*  
> 🧪 Sorry, **Room 101 (CAMPUS I)** is **busy** at 1:00 PM – 3:00 PM on Thursday. However, **G01 (CAMPUS I)** and **B01 (CAMPUS II)** are free at that time.

**Find any free lab**
> 🧑 *Which labs are free at 3 PM Monday?*  
> 🧪 At 3:00 PM – 5:00 PM on Monday, the following labs are free: **G01**, **Room 101**, **Room 104**, …

**List free slots for a specific lab**
> 🧑 *Free slots in G01 on Wednesday?*  
> 🧪 G01 (CAMPUS I) has these free slots on Wednesday: **1:00 PM – 3:00 PM**.

**Off-topic refusal**
> 🧑 *What's the weather in Karachi?*  
> 🧪 I'm LabBot — I can only help with lab availability. Try: *Is G01 free at 10 AM Monday?*

---

## 🧠 How it works

1. **`parse_excel.py`** reads the **Lab Occupancy** sheet of `Lab_Status.xlsx` and converts the symbol grid (`✔` Free, `⨯` Busy, `𝒩` NAVTTC, `⏲` Reserved) into 972 normalized JSON records (27 labs × 6 days × 6 time slots).
2. **`agent.py`** sends each user message to Gemini with a strict system prompt that forces it to return a small JSON intent (`check_availability`, `list_free_slots`, `off_topic`, etc.) — no hallucinated data.
3. **`schedule_manager.py`** does the actual lookup against the JSON.
4. Gemini is then used a second time to phrase the final reply — but only with lookup data, never invented info.
5. Off-topic messages are caught at the intent-parsing step and answered with a polite redirect.

---

## 📅 Time slot reference

The institute uses 6 two-hour blocks per day:

| Code | Time          |
|------|---------------|
| B    | 09:00 – 11:00 |
| C    | 11:00 – 13:00 |
| D    | 13:00 – 15:00 |
| E    | 15:00 – 17:00 |
| F    | 17:00 – 19:00 |
| G    | 19:00 – 21:00 |

Days: Monday – Saturday (M/W/F and T/T/S groups in the source sheet).

---

## 🔄 Updating the schedule

When the institute updates `Lab_Status.xlsx`, just re-run:
```bash
python parse_excel.py
```
and restart the Streamlit app. No code changes needed.
