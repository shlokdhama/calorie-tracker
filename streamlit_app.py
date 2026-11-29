from __future__ import annotations

import csv
import io
import json
import os
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

MEALS = ("Breakfast", "Lunch", "Snacks", "Dinner")
NUTRIENTS = ("calories", "protein", "carbs", "fat", "fibre")
LABELS = {"calories": "Calories (kcal)", "protein": "Protein (g)", "carbs": "Carbohydrates (g)", "fat": "Fat (g)", "fibre": "Fibre (g)"}
DEFAULTS = {"calories": 2550.0, "protein": 120.0, "carbs": 370.0, "fat": 65.0, "fibre": 30.0}
BASELINE_DATE = "2026-12-01"


def get_db_url() -> tuple[str, bool]:
    url = os.getenv("DATABASE_URL", "")
    if not url:
        try:
            url = str(st.secrets.get("database", {}).get("url", ""))
        except Exception:
            pass
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    if url:
        return url, True
    db_path = Path(os.getenv("BULK_SQLITE_PATH", "bulk.db")).resolve()
    return f"sqlite:///{db_path.as_posix()}", False


@st.cache_resource
def make_engine(url: str) -> Engine:
    return create_engine(url, future=True, pool_pre_ping=True)


def initialize(engine: Engine) -> None:
    ddl = [
        "CREATE TABLE IF NOT EXISTS foods (id TEXT PRIMARY KEY, date TEXT NOT NULL, meal TEXT NOT NULL, name TEXT NOT NULL, serving TEXT NOT NULL, calories DOUBLE PRECISION NOT NULL, protein DOUBLE PRECISION NOT NULL, carbs DOUBLE PRECISION NOT NULL, fat DOUBLE PRECISION NOT NULL, fibre DOUBLE PRECISION NOT NULL)",
        "CREATE INDEX IF NOT EXISTS foods_by_date ON foods(date)",
        "CREATE TABLE IF NOT EXISTS weights (date TEXT PRIMARY KEY, kg DOUBLE PRECISION NOT NULL)",
        "CREATE TABLE IF NOT EXISTS targets (key TEXT PRIMARY KEY, value DOUBLE PRECISION NOT NULL)",
    ]
    with engine.begin() as conn:
        for statement in ddl:
            conn.execute(text(statement))
        if conn.execute(text("SELECT COUNT(*) FROM targets")).scalar_one() == 0:
            for key, value in DEFAULTS.items():
                conn.execute(text("INSERT INTO targets(key,value) VALUES (:key,:value)"), {"key": key, "value": value})
        if conn.execute(text("SELECT COUNT(*) FROM weights WHERE date=:date"), {"date": BASELINE_DATE}).scalar_one() == 0:
            conn.execute(text("INSERT INTO weights(date,kg) VALUES (:date,64)"), {"date": BASELINE_DATE})


def get_targets(engine: Engine) -> dict[str, float]:
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT key,value FROM targets")).all()
    return {key: float(value) for key, value in rows}


def set_targets(engine: Engine, targets: dict[str, float]) -> None:
    with engine.begin() as conn:
        for key in NUTRIENTS:
            conn.execute(text("UPDATE targets SET value=:value WHERE key=:key"), {"key": key, "value": targets[key]})


def foods_on(engine: Engine, day: date) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT * FROM foods WHERE date=:date ORDER BY meal,name"), {"date": day.isoformat()}).mappings().all()
    return [dict(row) for row in rows]


def every_food(engine: Engine) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT * FROM foods ORDER BY date,meal,name")).mappings().all()
    return [dict(row) for row in rows]


def upsert_food(engine: Engine, item: dict[str, Any]) -> None:
    query = """INSERT INTO foods(id,date,meal,name,serving,calories,protein,carbs,fat,fibre)
    VALUES(:id,:date,:meal,:name,:serving,:calories,:protein,:carbs,:fat,:fibre)
    ON CONFLICT(id) DO UPDATE SET date=excluded.date,meal=excluded.meal,name=excluded.name,serving=excluded.serving,
    calories=excluded.calories,protein=excluded.protein,carbs=excluded.carbs,fat=excluded.fat,fibre=excluded.fibre"""
    with engine.begin() as conn:
        conn.execute(text(query), item)


def remove_food(engine: Engine, food_id: str) -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM foods WHERE id=:id"), {"id": food_id})


def get_weights(engine: Engine) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT date,kg FROM weights ORDER BY date")).mappings().all()
    return [dict(row) for row in rows]


def upsert_weight(engine: Engine, day: date, kg: float) -> None:
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO weights(date,kg) VALUES(:date,:kg) ON CONFLICT(date) DO UPDATE SET kg=excluded.kg"), {"date": day.isoformat(), "kg": kg})


def remove_weight(engine: Engine, day: str) -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM weights WHERE date=:date"), {"date": day})


def sums(items: list[dict[str, Any]]) -> dict[str, float]:
    return {key: sum(float(item[key]) for item in items) for key in NUTRIENTS}


def fmt(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".rstrip("0").rstrip(".")


def valid_backup(data: Any) -> bool:
    if not isinstance(data, dict) or not isinstance(data.get("foods"), list) or not isinstance(data.get("weights"), list) or not isinstance(data.get("targets"), dict):
        return False
    if any(not isinstance(data["targets"].get(k), (int, float)) or data["targets"][k] < 0 for k in NUTRIENTS):
        return False
    for item in data["foods"]:
        if not isinstance(item, dict) or item.get("meal") not in MEALS or not all(item.get(k) for k in ("id", "date", "name", "serving")):
            return False
        if any(not isinstance(item.get(k), (int, float)) or item[k] < 0 for k in NUTRIENTS):
            return False
    return all(isinstance(w, dict) and w.get("date") and isinstance(w.get("kg"), (int, float)) and w["kg"] >= 0 for w in data["weights"])


def restore(engine: Engine, data: dict[str, Any]) -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM foods"))
        conn.execute(text("DELETE FROM weights"))
        for item in data["foods"]:
            conn.execute(text("INSERT INTO foods(id,date,meal,name,serving,calories,protein,carbs,fat,fibre) VALUES(:id,:date,:meal,:name,:serving,:calories,:protein,:carbs,:fat,:fibre)"), item)
        for item in data["weights"]:
            conn.execute(text("INSERT INTO weights(date,kg) VALUES(:date,:kg) ON CONFLICT(date) DO UPDATE SET kg=excluded.kg"), item)
        for key in NUTRIENTS:
            conn.execute(text("UPDATE targets SET value=:value WHERE key=:key"), {"key": key, "value": data["targets"][key]})


st.set_page_config(page_title="BULK · Nutrition tracker", page_icon="🥑", layout="wide")
st.markdown("""<style>
.block-container{max-width:1280px;padding-top:1.5rem;padding-bottom:3rem}
[data-testid="stSidebar"]{background:#101410;border-right:1px solid #252c26}
.metric-card{padding:1.2rem 1.3rem;border:1px solid #293129;border-radius:13px;background:linear-gradient(145deg,#171d18,#111512);height:100%}
.metric-label{font:500 10px monospace;letter-spacing:1px;color:#899286}
.metric-number{font:600 28px sans-serif;margin:.35rem 0;color:#e7eae5}
.metric-sub{font-size:11px;color:#8b9488}
.stProgress>div>div>div>div{background:#a6d98a}
div[data-testid="stMetric"]{background:#151a16;border:1px solid #293129;padding:14px 16px;border-radius:12px}
</style>""", unsafe_allow_html=True)

db_url, is_remote = get_db_url()
try:
    engine = make_engine(db_url)
    initialize(engine)
except Exception as error:
    st.error("Could not connect to the configured database. Check the Streamlit secret `database.url` or DATABASE_URL.")
    st.exception(error)
    st.stop()

if not is_remote:
    st.sidebar.warning("Using local SQLite (`bulk.db`). Streamlit Community Cloud does not guarantee persistence for local files. Configure a hosted SQL database before relying on cloud storage.")

if "selected_day" not in st.session_state:
    st.session_state.selected_day = date.today()
if "food_draft" not in st.session_state:
    st.session_state.food_draft = None

with st.sidebar:
    st.markdown("# BULK<span style='color:#a6d98a'>.</span>", unsafe_allow_html=True)
    st.caption("PERSONAL NUTRITION")
    page = st.radio("Journal", ("Overview", "Weight"))
    st.divider()
    back, today_col, forward = st.columns(3)
    if back.button("←", use_container_width=True):
        st.session_state.selected_day -= timedelta(days=1)
    if today_col.button("Today", use_container_width=True):
        st.session_state.selected_day = date.today()
    if forward.button("→", use_container_width=True):
        st.session_state.selected_day += timedelta(days=1)
    selected = st.date_input("Selected day", value=st.session_state.selected_day)
    st.session_state.selected_day = selected
    st.divider()
    targets = get_targets(engine)
    st.markdown("**Daily targets**")
    with st.form("targets_form"):
        target_values = {}
        cols = st.columns(2)
        for index, key in enumerate(NUTRIENTS):
            with cols[index % 2]:
                target_values[key] = st.number_input(LABELS[key], min_value=0.0, value=float(targets[key]), step=1.0)
        if st.form_submit_button("Save targets", use_container_width=True):
            set_targets(engine, target_values)
            st.success("Targets saved.")

    all_items = every_food(engine)
    weights = get_weights(engine)
    st.divider()
    backup = json.dumps({"foods": all_items, "weights": weights, "targets": targets}, indent=2)
    st.download_button("Export JSON backup", backup, file_name="bulk-backup.json", mime="application/json", use_container_width=True)
    csv_buffer = io.StringIO()
    writer = csv.writer(csv_buffer)
    writer.writerow(["date", "meal", "food", "serving", "calories_kcal", "protein_g", "carbs_g", "fat_g", "fibre_g"])
    for item in all_items:
        writer.writerow([item[k] for k in ("date", "meal", "name", "serving", *NUTRIENTS)])
    st.download_button("Export food CSV", csv_buffer.getvalue(), file_name="bulk-foods.csv", mime="text/csv", use_container_width=True)
    uploaded = st.file_uploader("Restore JSON backup", type="json")
    if uploaded and st.button("Import backup", use_container_width=True):
        try:
            payload = json.loads(uploaded.getvalue())
            if not valid_backup(payload):
                raise ValueError("The backup data is invalid.")
            restore(engine, payload)
            st.success("Backup restored.")
            st.rerun()
        except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
            st.error(f"Backup not imported: {error}")

st.title("Your day, in balance." if page == "Overview" else "The long game.")
st.caption(selected.strftime("%A, %B %d, %Y").replace(" 0", " "))
day_items = foods_on(engine, selected)
day_totals = sums(day_items)
weights = get_weights(engine)
logged_today = next((float(w["kg"]) for w in weights if w["date"] == selected.isoformat()), None)
last_weight = next((float(w["kg"]) for w in reversed(weights) if w["date"] <= selected.isoformat()), 64.0)

if page == "Overview":
    st.markdown("<div class='metric-label'>DAILY NUTRITION</div>", unsafe_allow_html=True)
    energy, body = st.columns([1.35, 1])
    with energy:
        st.markdown(f"<div class='metric-card'><div class='metric-label'>ENERGY INTAKE</div><div class='metric-number'>{fmt(day_totals['calories'])} <span style='font-size:15px;color:#a4ada2'>kcal</span></div><div class='metric-sub'>Daily target · {fmt(targets['calories'])} kcal</div></div>", unsafe_allow_html=True)
        calorie_pct = day_totals["calories"] / targets["calories"] if targets["calories"] else 0
        st.progress(min(1.0, calorie_pct))
        remain = targets["calories"] - day_totals["calories"]
        st.caption(f"{round(calorie_pct*100)}% of goal · {fmt(abs(remain))} kcal {'over' if remain < 0 else 'remaining'}")
    with body:
        shown_weight = logged_today if logged_today is not None else last_weight
        st.markdown(f"<div class='metric-card'><div class='metric-label'>CURRENT WEIGHT</div><div class='metric-number'>{fmt(shown_weight,2)} <span style='font-size:15px;color:#a4ada2'>kg</span></div><div class='metric-sub'>Starting 64 kg · Goal 67 kg by Feb 28</div></div>", unsafe_allow_html=True)
        with st.form("quick_weight"):
            new_weight = st.number_input("Weight for selected date (kg)", min_value=0.0, value=float(shown_weight), step=0.1, format="%.2f")
            if st.form_submit_button("Save weigh-in"):
                upsert_weight(engine, selected, new_weight)
                st.rerun()

    st.subheader("Macros & micros")
    macro_cols = st.columns(4)
    for column, key in zip(macro_cols, ("protein", "carbs", "fat", "fibre")):
        amount, goal = day_totals[key], targets[key]
        with column:
            delta = f"{fmt(amount-goal)} g" if amount >= goal else f"{fmt(goal-amount)} g to go"
            st.metric(key.title(), f"{fmt(amount)} g", delta, delta_color="normal" if amount >= goal else "off")
            st.progress(min(1.0, amount / goal if goal else 0))
            st.caption(f"{round(amount/goal*100) if goal else 0}% of {fmt(goal)} g")

    st.subheader("Meals")
    for meal in MEALS:
        meal_items = [item for item in day_items if item["meal"] == meal]
        meal_sums = sums(meal_items)
        with st.container(border=True):
            head, add = st.columns([5, 1])
            head.markdown(f"**{meal}** · {fmt(meal_sums['calories'])} kcal")
            if add.button("＋ Add", key=f"add_{meal}", use_container_width=True):
                st.session_state.food_draft = {"id": "", "date": selected.isoformat(), "meal": meal, "name": "", "serving": "", **{key: 0.0 for key in NUTRIENTS}}
            if meal_items:
                for item in meal_items:
                    cols = st.columns([3, 1.1, 1.2, .5, .5])
                    cols[0].markdown(f"**{item['name']}**  \n{item['serving']}")
                    cols[1].write(f"{fmt(item['calories'])} kcal")
                    cols[2].caption(f"P {fmt(item['protein'])} · C {fmt(item['carbs'])} · F {fmt(item['fat'])}")
                    if cols[3].button("✎", key=f"edit_{item['id']}", help="Edit food"):
                        st.session_state.food_draft = item
                    if cols[4].button("×", key=f"remove_{item['id']}", help="Delete food"):
                        remove_food(engine, item["id"])
                        st.rerun()
            else:
                st.caption("Nothing logged yet.")
            st.caption(f"Meal total · {fmt(meal_sums['calories'])} kcal · P {fmt(meal_sums['protein'])} · C {fmt(meal_sums['carbs'])} · F {fmt(meal_sums['fat'])} · Fibre {fmt(meal_sums['fibre'])} g")

    if st.session_state.food_draft is not None:
        item = st.session_state.food_draft
        st.subheader("Edit food entry" if item["id"] else "Add food entry")
        with st.form("food_entry"):
            name_col, serving_col = st.columns(2)
            name = name_col.text_input("Food name", value=item["name"])
            serving = serving_col.text_input("Serving / quantity", value=item["serving"])
            meal_col, date_col = st.columns(2)
            meal = meal_col.selectbox("Meal", MEALS, index=MEALS.index(item["meal"]))
            food_date = date_col.date_input("Date", value=date.fromisoformat(item["date"]))
            values = {}
            nutrient_cols = st.columns(5)
            for column, key in zip(nutrient_cols, NUTRIENTS):
                with column:
                    values[key] = st.number_input(LABELS[key], min_value=0.0, value=float(item[key]), step=0.1, format="%.2f", key=f"food_{key}")
            save_col, cancel_col = st.columns(2)
            submitted = save_col.form_submit_button("Save food", type="primary", use_container_width=True)
            cancelled = cancel_col.form_submit_button("Cancel", use_container_width=True)
            if cancelled:
                st.session_state.food_draft = None
                st.rerun()
            if submitted:
                if not name.strip() or not serving.strip():
                    st.error("Enter a food name and serving description.")
                else:
                    upsert_food(engine, {"id": item["id"] or str(uuid.uuid4()), "date": food_date.isoformat(), "meal": meal, "name": name.strip(), "serving": serving.strip(), **values})
                    st.session_state.food_draft = None
                    st.rerun()

else:
    st.markdown("<div class='metric-label'>WEIGHT JOURNAL</div>", unsafe_allow_html=True)
    weight_df = pd.DataFrame(weights)
    if not weight_df.empty:
        weight_df["date"] = pd.to_datetime(weight_df["date"])
    week_start = selected - timedelta(days=selected.weekday())
    this_week = [float(w["kg"]) for w in weights if week_start.isoformat() <= w["date"] <= selected.isoformat()]
    weekly_average = sum(this_week) / len(this_week) if this_week else None
    latest = float(weights[-1]["kg"]) if weights else 64.0
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Starting weight", "64 kg")
    c2.metric("Latest logged", f"{fmt(latest,2)} kg")
    c3.metric("Target · Feb 28", "67 kg")
    c4.metric("This week's average", f"{fmt(weekly_average,2)} kg" if weekly_average is not None else "—")
    if not weight_df.empty:
        st.subheader("Steady progress")
        st.line_chart(weight_df.set_index("date")["kg"], color="#a6d98a", height=300)
    st.markdown("**Milestones** · Dec 31: 65 kg · Jan 31: 66 kg · Feb 28: 67 kg")
    st.subheader("Log a weigh-in")
    with st.form("weight_entry"):
        date_col, value_col = st.columns(2)
        weigh_date = date_col.date_input("Date", value=selected)
        old_value = next((float(w["kg"]) for w in weights if w["date"] == weigh_date.isoformat()), latest)
        kg = value_col.number_input("Weight (kg)", min_value=0.0, value=old_value, step=0.1, format="%.2f")
        if st.form_submit_button("Save weigh-in", type="primary"):
            upsert_weight(engine, weigh_date, kg)
            st.rerun()
    st.subheader("Weight history")
    for entry in reversed(weights):
        date_col, value_col, delete_col = st.columns([3, 2, 1])
        date_col.write(entry["date"])
        value_col.write(f"**{fmt(float(entry['kg']),2)} kg**")
        if delete_col.button("Delete", key=f"delete_weight_{entry['date']}"):
            remove_weight(engine, entry["date"])
            st.rerun()
