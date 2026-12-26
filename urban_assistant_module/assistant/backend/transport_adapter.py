# -*- coding: utf-8 -*-
"""Phase 12 TASK 13 - read-only adapter over the twin project's SUMO traffic outputs.

WHAT IS ACTUALLY THERE, after inspecting the files rather than the README:

  traffic_model/traffic_summary.json   one calibrated SUMO run, Queen Rania Street
  traffic_model/traffic_telemetry.csv  23 five-minute steps of that same run
  web_app/.../digital_twin.py          a FastAPI route that serves the above plus a
                                       hard-coded list of four scenario descriptors

So the honest scope is: ONE corridor (Queen Rania Al-Abdullah Street; the simulated network holds
about 2.6 km of it per direction, not the 11.2 km the project text mentions),
SIMULATED, compared with one TomTom reading taken at 23:25 on 4 October 2026. (Phase 13: the
Google request in api_validation_report.json was REQUEST_DENIED. The file's
"google_maps_ground_truth_time_min": 7.8 is the TomTom travel time, so it is no longer reported
as a Google value.)

It is therefore NOT:
  * live or real-time traffic
  * city-wide coverage
  * a measurement of today's conditions

Those three sentences are returned with every answer, because a speed in km/h reads
like a live number unless it is told otherwise.

This module only READS. It never writes, never posts, and never calls the twin backend
(which may not be running); it reads the same files that backend reads. No complaints
database exists in this project, so there is no complaints adapter - see
Remaining_Limitations.md for the contract that would be needed.
"""
import csv
import io
import json
import os

import config

ROOT = config.TWIN_PROJECT_DIR
SUMMARY = os.path.join(ROOT, "traffic_model", "traffic_summary.json")
TELEMETRY = os.path.join(ROOT, "traffic_model", "traffic_telemetry.csv")

CORRIDOR_AR = "شارع الملكة رانيا العبدالله"
CAVEATS_AR = [
    "هاي نتائج محاكاة SUMO، مش قياس سير لحظي.",
    "بتغطي ممرّاً واحداً بس (%s)، مش كل عمّان." % CORRIDOR_AR,
    "مرجع المعايرة قراءة وحدة من TomTom أُخذت ليلاً (4-10-2026)، فما بتثبت دقة المحاكاة بوقت الذروة.",
]


def status():
    """Is the adapter usable, and on what exactly."""
    ok = os.path.exists(SUMMARY)
    return {
        "available": bool(ok),
        "kind": "simulated_calibrated",
        "coverage": "single_corridor",
        "corridor_ar": CORRIDOR_AR,
        "corridor_en": "Queen Rania Al-Abdullah Street",
        "realtime": False,
        "source": "SUMO microsimulation, Amman Urban Digital Twin project",
        "files": {"summary": SUMMARY, "telemetry": TELEMETRY},
        "reason": None if ok else "traffic_summary.json not found at the expected path",
        "write_access": "none (read-only adapter)",
    }


def summary():
    if not os.path.exists(SUMMARY):
        return {"status": "UNAVAILABLE", "reason": "traffic_summary.json not found"}
    try:
        with io.open(SUMMARY, encoding="utf-8") as f:
            d = json.load(f)
    except Exception as e:
        return {"status": "UNAVAILABLE", "reason": "%s: %s" % (type(e).__name__, e)}
    return {
        "status": "OK",
        "kind": "simulated_calibrated",
        "realtime": False,
        "corridor_ar": CORRIDOR_AR,
        "scenario_id": d.get("scenario_id"),
        "avg_speed_kmh": d.get("avg_speed_kmh"),
        "avg_travel_time_min": d.get("avg_travel_time_min"),
        "vehicles_served": d.get("total_vehicles_served"),
        "vehicles_completed": d.get("total_vehicles_completed"),
        "simulation_duration_hours": d.get("simulation_duration_hours"),
        # the calibration references, kept separate from the simulated values so the two
        # are never read as the same measurement
        "ground_truth": {
            "tomtom_speed_kmh": d.get("tomtom_ground_truth_speed_kmh"),
            "tomtom_travel_time_min": d.get("google_maps_ground_truth_time_min"),
            "calibration_error_pct": d.get("calibration_error_percentage"),
            "calibration_status": d.get("calibration_status"),
            "note_ar": "مرجع المعايرة وقت التشغيل — مش قراءة حالية.",
        },
        "caveats_ar": CAVEATS_AR,
        "provenance": {"model": "SUMO microsimulation",
                       "owner": "Amman Urban Digital Twin project",
                       "integration": "read-only adapter; the assistant does not run it",
                       "human_verified": False},
    }


def telemetry():
    """The per-step series of that one run. Returned as-is; nothing is interpolated."""
    if not os.path.exists(TELEMETRY):
        return {"status": "UNAVAILABLE", "reason": "traffic_telemetry.csv not found"}
    rows = []
    try:
        with io.open(TELEMETRY, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                rows.append({k: (float(v) if _num(v) else v) for k, v in r.items()})
    except Exception as e:
        return {"status": "UNAVAILABLE", "reason": "%s: %s" % (type(e).__name__, e)}
    return {"status": "OK", "n_steps": len(rows), "step_minutes": 5, "rows": rows,
            "realtime": False, "caveats_ar": CAVEATS_AR}


# --------------------------------------------------------------------- Phase 13: saved runs
RUNS_DIR = os.path.join(ROOT, "traffic_model", "Sumo_Latest_Update")
# id -> (summary file, telemetry file, arabic, english, what was changed ar, en)
_RUNS = (
    ("baseline", "traffic_summary.json", "traffic_telemetry.csv", "الوضع الأساسي", "Baseline",
     "بدون أي تغيير على الشارع", "No change to the street"),
    ("closure", "traffic_summary_closure.json", "traffic_telemetry_closure.csv",
     "إغلاق مسرب", "Lane closure",
     "إغلاق المسرب الأيمن بشارع فيه 3 مسارب أو أكثر", "Right lane closed on a street with 3+ lanes"),
    ("accident", "traffic_summary_accident.json", "traffic_telemetry_accident.csv",
     "حادث مفاجئ", "Accident", "تعطّل مركبة لمدة 20 دقيقة", "A 20-minute vehicle breakdown"),
    ("flood", "traffic_summary_flood.json", "traffic_telemetry_flood.csv",
     "فيضان وإغلاق شارع", "Flash flood and closure",
     "إغلاق كامل لمقطع شارع مع تخفيض السرعة بسبب المطر", "One street section closed, wet-road speeds"),
    ("fire", "traffic_summary_fire.json", "traffic_telemetry_fire.csv",
     "حريق وممر طوارئ", "Fire and emergency corridor",
     "إغلاق حول موقع الحريق مع ممر مخصص للطوارئ", "Closure around a fire with an emergency corridor"),
    ("brt_priority", "traffic_summary_brt_priority.json", "traffic_telemetry_brt_priority.csv",
     "أولوية الباص السريع", "BRT signal priority",
     "الإشارات بتعطي أولوية للباص السريع", "Signals give priority to BRT buses"),
    ("future_demand", "traffic_summary_future_demand.json", "traffic_telemetry_future_demand.csv",
     "زيادة الطلب 25%", "25% more demand",
     "نفس الشارع مع عدد مركبات أكثر بـ 25%", "Same street with 25% more vehicles"),
    ("divergence", "traffic_summary_divergence.json", "traffic_telemetry_divergence.csv",
     "تحويل للشوارع الجانبية", "Side-street diversion",
     "تحويل حوالي 15% من المركبات لشوارع جانبية", "About 15% of vehicles use side streets"),
)
# The scripts that produced three of the runs do not name a road: they take the FIRST edge of the
# network list with enough lanes (control_closure.py:50-55, control_flash_flood.py:51-56,
# control_fire_emergency.py:50-57). Applying the same rule to osm.net.xml.gz gives the streets
# below, not the place in the file's own description. The numbers are kept, the place is not.
_PLACE_DOUBT = {
    "closure": ("شارع المدينة المنورة", "Al-Madina Al-Munawara Street"),
    "flood": ("شارع خليل الساكت", "Khalil Al-Saket Street"),
    "fire": ("شارع خليل الساكت", "Khalil Al-Saket Street"),
}
RUN_NOTES = {
    "ar": ["نتائج محاكاة SUMO محفوظة لممر واحد هو شارع الملكة رانيا، مش قياس لحركة السير الحالية.",
           "مرجع المعايرة من TomTom مأخوذ ليلاً (4-10-2026 الساعة 23:25) على مقطع 4.5 كم بدون تأخير، "
           "والمحاكاة لساعتين من ذروة الصباح. تقارب الرقمين ما بيثبت دقة المحاكاة بوقت الذروة.",
           "السرعة هي متوسط كل المركبات بشبكة الشوارع المحاكاة، مش مركبات شارع الملكة رانيا لحاله.",
           "تشغيلة الأساس حسبت المتوسط بطريقة مختلفة عن السيناريوهات، فالمقارنة بينهم تقريبية.",
           "كل سيناريو إله تشغيلة وحدة محفوظة، فما في هامش خطأ محسوب."],
    "en": ["Saved SUMO results for one corridor, Queen Rania Street. Not a measurement of current traffic.",
           "The TomTom reference was taken at night (4 Oct 2026, 23:25) on a 4.5 km section with no "
           "delay, while the simulation covers two morning-peak hours. The close match does not "
           "prove peak-hour accuracy.",
           "Speed is the mean of all vehicles in the simulated street network, not of Queen Rania "
           "Street alone.",
           "The baseline run averaged speed differently from the scenario runs, so comparisons are "
           "approximate.",
           "Each scenario has a single saved run, so no error margin is available."]}


def _first(d, *keys):
    for k in keys:
        if isinstance(d, dict) and d.get(k) is not None:
            return d[k]
    return None


def runs():
    """The saved simulation runs exactly as their files record them. Nothing is computed except
    the difference from the baseline run, and a value a file does not record stays None."""
    out = []
    for rid, sf, tf, ar, en, dar, den in _RUNS:
        p = os.path.join(RUNS_DIR, sf)
        if not os.path.exists(p):
            continue
        try:
            with io.open(p, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            continue
        cars = (d.get("results") or {}).get("private_passenger_cars") or {}
        bus = (d.get("results") or {}).get("brt_buses") or {}
        series, t = [], os.path.join(RUNS_DIR, tf)
        if os.path.exists(t):
            with io.open(t, encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    mins = (float(r["time_min"]) if r.get("time_min") else
                            float(r["time_sec"]) / 60 if r.get("time_sec") else None)
                    v = r.get("avg_speed_kmh") or r.get("avg_car_speed_kmh")
                    if mins is not None and v and _num(v):
                        series.append([round(mins, 1), round(float(v), 2)])
        out.append({"id": rid, "name_ar": ar, "name_en": en, "what_ar": dar, "what_en": den,
                    "avg_speed_kmh": _first(d, "avg_speed_kmh", "average_speed_kmh")
                    or cars.get("average_speed_kmh"),
                    "avg_waiting_s": _first(d, "average_waiting_time_sec")
                    if not cars else cars.get("average_waiting_time_sec"),
                    "vehicles_served": d.get("total_vehicles_served"),
                    "avg_travel_time_min": d.get("avg_travel_time_min"),
                    "bus_speed_kmh": bus.get("average_speed_kmh"),
                    "speed_is_cars_only": bool(cars), "series": series,
                    "place_warning": ({"ar": "وصف الموقع بالملف مش مؤكد: كود المحاكاة بيختار أول "
                                             "شارع مناسب بقائمة الشبكة، وعلى الأغلب طلع %s."
                                             % _PLACE_DOUBT[rid][0],
                                       "en": "The place in the file is not confirmed: the script "
                                             "takes the first suitable street in the network list, "
                                             "most likely %s." % _PLACE_DOUBT[rid][1]}
                                      if rid in _PLACE_DOUBT else None),
                    "source_file": "traffic_model/Sumo_Latest_Update/" + sf})
    if not out:
        return {"status": "UNAVAILABLE", "reason_ar": "ملفات المحاكاة مش موجودة على هاد الجهاز."}
    base = next((r for r in out if r["id"] == "baseline"), None)
    for r in out:
        r["speed_change_kmh"] = (round(r["avg_speed_kmh"] - base["avg_speed_kmh"], 2)
                                 if base and r is not base and r["avg_speed_kmh"] is not None
                                 else None)
    return {"status": "OK", "kind": "saved_simulation", "realtime": False, "runs": out,
            "corridor_ar": CORRIDOR_AR, "corridor_en": "Queen Rania Al-Abdullah Street",
            "notes": RUN_NOTES}


def _num(v):
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False

def complaints_status(query: str = ""):
    """Query the merged local public complaints dataset (amman_complaints_master.csv)."""
    try:
        from complaints_store import query_complaints
        res = query_complaints(query=query)
        if res.get("error") == "dataset_missing":
            raise FileNotFoundError("amman_complaints_master.csv not found")
        count = res["count"]
        cat = res["category"]
        loc = res["location"]
        where = f"في منطقة {loc}" if loc else "في عمّان"
        what = f"عن «{cat}»" if cat else "في قاعدة بيانات الشكاوى العامة"
        lines = [f"تم العثور على **{count}** بلاغ/شكوى {what} {where}."]
        if res["items"]:
            lines.append("أحدث البلاغات المسجّلة:")
            for it in res["items"][:3]:
                title = it.get("title", "")
                date = it.get("date", "")
                street = it.get("street", "")
                status = it.get("status", "غير محدد")
                lines.append(f"- ({date}) {title} — {street} [الحالة: {status}]")
        return {
            "available": True,
            "count": count,
            "category": cat,
            "location": loc,
            "items": res["items"],
            "reason_ar": "\n".join(lines),
        }
    except Exception:
        return {
            "available": False,
            "reason_ar": ("ما في قاعدة بيانات شكاوى بلدية متاحة لهاد المشروع، "
                          "فما بقدر أجاوب عن الشكاوى ولا أقدّم عيّنة وأسمّيها قاعدة."),
            "required_to_enable": [
                "a read endpoint for municipal complaints with category, location and date",
                "a documented category vocabulary to map COMPLAINT_CATEGORY onto",
                "a statement of which complaints are public and may be shown",
            ],
        }