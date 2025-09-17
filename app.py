# app.py
from dotenv import load_dotenv
import os
from openai import OpenAI

# Load .env
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

# Create OpenAI client
client = OpenAI(api_key=OPENAI_API_KEY)

from openai import OpenAI
client = OpenAI()
import streamlit as st
import pandas as pd
import re
import difflib
import matplotlib.pyplot as plt

# ---------------------------
# Helpers / Configuration
# ---------------------------
DATA_PATH = "data/nutrition.csv"

PIECE_WEIGHTS = {
    "egg": 50,
    "apple": 182,
    "banana": 118,
    "slice bread": 30,
    "avocado": 150,
    "slice cheese": 20
}

CUP_MAP = {
    "rice": 158,
    "milk": 240,
    "oats": 90,
    "chicken": 140
}

DEFAULT_RDA = {"calories": 2000, "protein": 50, "carbs": 275, "fat": 70}

# ---------------------------
# Load nutrition DB
# ---------------------------
@st.cache_data
def load_db(path=DATA_PATH):
    df = pd.read_csv(path)
    df["food_key"] = df["food"].str.lower().str.replace(r"[^a-z0-9 ]", "", regex=True).str.strip()
    return df

db = load_db()
FOOD_KEYS = db["food_key"].tolist()

# ---------------------------
# Parsing functions
# ---------------------------
ALL_UNIT_ALIASES = {
    "g": ["g", "gram", "grams"],
    "kg": ["kg", "kilogram", "kilograms"],
    "ml": ["ml", "milliliter", "millilitre", "milliliters"],
    "cup": ["cup", "cups"],
    "tbsp": ["tbsp", "tablespoon", "tablespoons"],
    "tsp": ["tsp", "teaspoon", "teaspoons"],
    "slice": ["slice", "slices"],
    "piece": ["piece", "pieces"],
    "whole": ["whole"]
}
ALIAS_TO_UNIT = {a: k for k, aliases in ALL_UNIT_ALIASES.items() for a in aliases}

def canonical_unit(u):
    if not u: 
        return ""
    u = u.lower().strip()
    return ALIAS_TO_UNIT.get(u, "")

def parse_ingredient_segment(seg):
    seg = seg.strip().lower()
    seg = seg.replace(" of ", " ")
    m = re.match(r"(?P<qty>\d+(\.\d+)?)\s*(?P<u>\w+)?\s*(?P<item>.*)", seg)
    if not m:
        return None
    qty = float(m.group("qty"))
    raw_u = (m.group("u") or "").lower()
    item = (m.group("item") or "").strip()
    if raw_u and canonical_unit(raw_u) == "" and item == "":
        item = raw_u
        raw_u = ""
    if raw_u and canonical_unit(raw_u) == "" and item:
        item = raw_u + " " + item
        raw_u = ""
    unit = canonical_unit(raw_u)
    return qty, unit, item

def to_grams(qty, unit, item):
    if unit == "g":
        return qty
    if unit == "kg":
        return qty * 1000
    if unit == "ml":
        return qty
    if unit == "tbsp":
        return qty * 15
    if unit == "tsp":
        return qty * 5
    if unit == "cup":
        for k, g in CUP_MAP.items():
            if k in item:
                return qty * g
        return qty * 240
    if unit in ("slice", "piece", "whole") or unit == "":
        for k, w in PIECE_WEIGHTS.items():
            if k in item:
                return qty * w
        return qty * 100
    return qty * 100

# ---------------------------
# Main UI
# ---------------------------
st.title("🍽️ Nutrition Analysis — Simple App")
st.markdown("Enter meal items (e.g., `2 eggs and 1 cup rice` or `150 g chicken breast, 1 apple`)")

rda = DEFAULT_RDA.copy()
with st.sidebar:
    st.header("Settings")
    rda["calories"] = st.number_input("Daily calories RDA", value=DEFAULT_RDA["calories"], step=100)
    rda["protein"] = st.number_input("Protein RDA (g)", value=DEFAULT_RDA["protein"])
    rda["carbs"] = st.number_input("Carbs RDA (g)", value=DEFAULT_RDA["carbs"])
    rda["fat"] = st.number_input("Fat RDA (g)", value=DEFAULT_RDA["fat"])
    st.markdown("---")
    st.write("Nutrition DB items:", len(FOOD_KEYS))
    if st.button("Show DB sample"):
        st.dataframe(db.head(20))

text = st.text_input("Describe your meal (comma/and separated):", value="2 eggs and 1 cup rice")
if st.button("Analyze") and text.strip():
    segments = re.split(r",| and |;|\n", text)
    parsed = []
    not_found = []
    breakdown_rows = []
    totals = {"calories": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}

    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        p = parse_ingredient_segment(seg)
        if not p:
            st.warning(f"Could not parse segment: '{seg}'")
            continue
        qty, unit, item = p
        item_key = re.sub(r"[^a-z0-9 ]", "", item)
        item_key = item_key.strip()
        if not item_key:
            st.warning(f"Empty food name for segment '{seg}'")
            continue

        match = difflib.get_close_matches(item_key, FOOD_KEYS, n=1, cutoff=0.5)
        if not match:
            not_found.append((seg, item))
            continue
        food_key = match[0]
        row = db[db["food_key"] == food_key].iloc[0]
        grams = to_grams(qty, unit, item)
        factor = grams / 100.0
        cals = float(row["calories"]) * factor
        prot = float(row["protein"]) * factor
        carbs = float(row["carbs"]) * factor
        fat = float(row["fat"]) * factor

        totals["calories"] += cals
        totals["protein"] += prot
        totals["carbs"] += carbs
        totals["fat"] += fat

        breakdown_rows.append({
            "input_segment": seg,
            "matched_food": row["food"],
            "grams": round(grams, 1),
            "calories": round(cals, 1),
            "protein_g": round(prot, 2),
            "carbs_g": round(carbs, 2),
            "fat_g": round(fat, 2)
        })

    if not_found:
        st.warning("Some items were not found in the DB (add them to data/nutrition.csv):")
        for s, it in not_found:
            st.write(f"- `{s}` -> `{it}`")

    if breakdown_rows:
        df_break = pd.DataFrame(breakdown_rows)
        st.subheader("Per-item breakdown")
        st.dataframe(df_break)

        st.subheader("Totals")
        totals_rounded = {k: round(v, 2) for k, v in totals.items()}
        st.table(pd.DataFrame([totals_rounded]))

        cal_pct = totals["calories"] / rda["calories"] * 100 if rda["calories"] else 0
        prot_pct = totals["protein"] / rda["protein"] * 100 if rda["protein"] else 0
        carbs_pct = totals["carbs"] / rda["carbs"] * 100 if rda["carbs"] else 0
        fat_pct = totals["fat"] / rda["fat"] * 100 if rda["fat"] else 0

        st.markdown("### Summary")
        st.write(f"**Total calories:** {totals['calories']:.0f} kcal — {cal_pct:.1f}% of {rda['calories']} kcal/day")
        st.write(f"**Protein:** {totals['protein']:.1f} g — {prot_pct:.1f}% of {rda['protein']} g/day")
        st.write(f"**Carbs:** {totals['carbs']:.1f} g — {carbs_pct:.1f}% of {rda['carbs']} g/day")
        st.write(f"**Fat:** {totals['fat']:.1f} g — {fat_pct:.1f}% of {rda['fat']} g/day")

        suggestions = []
        if cal_pct > 110:
            suggestions.append("⚠️ Calories exceed daily RDA (consider smaller portions).")
        if prot_pct < 30:
            suggestions.append("🔸 Protein is low — add a protein source (chicken, egg, beans).")
        if fat_pct > 100:
            suggestions.append("⚠️ High fat — watch oil/cheese portions.")
        if not suggestions:
            suggestions.append("✅ Macronutrients are within typical ranges (based on provided RDA).")
        for s in suggestions:
            st.write(s)

        fig1 = plt.figure(figsize=(6,4))
        ax1 = fig1.add_subplot(111)
        labels = ["protein (g)", "carbs (g)", "fat (g)"]
        values = [totals["protein"], totals["carbs"], totals["fat"]]
        ax1.bar(labels, values)
        ax1.set_title("Macronutrients (grams)")
        st.pyplot(fig1)

        prot_kcal = totals["protein"] * 4
        carbs_kcal = totals["carbs"] * 4
        fat_kcal = totals["fat"] * 9
        fig2 = plt.figure(figsize=(5,5))
        ax2 = fig2.add_subplot(111)
        sizes = [prot_kcal, carbs_kcal, fat_kcal]
        if sum(sizes) > 0:
            ax2.pie(sizes, labels=["protein (kcal)", "carbs (kcal)", "fat (kcal)"], autopct="%1.1f%%")
            ax2.set_title("Macro calorie distribution")
            st.pyplot(fig2)
        else:
            st.info("No macro calories to plot.")
    else:
        st.info("No ingredients parsed. Try typing examples like: '2 eggs and 1 cup rice' or '150 g chicken, 1 apple'")

# ---------------------------
# Chatbot Section
# ---------------------------

# ====== BEGIN: Free Offline Chatbot (HuggingFace DialoGPT) ======
import streamlit as st
from transformers import AutoModelForCausalLM, AutoTokenizer
import torch
import requests

# Load HuggingFace model (DialoGPT-medium)
@st.cache_resource
def load_chatbot_model():
    tokenizer = AutoTokenizer.from_pretrained("microsoft/DialoGPT-medium")
    model = AutoModelForCausalLM.from_pretrained("microsoft/DialoGPT-medium")
    return tokenizer, model

tokenizer, model = load_chatbot_model()

# YouTube video search (still works with your API key)
def search_youtube(query, max_results=3):
    import os
    YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
    if not YOUTUBE_API_KEY:
        return []
    url = "https://www.googleapis.com/youtube/v3/search"
    params = {
        "part": "snippet",
        "q": query,
        "type": "video",
        "maxResults": max_results,
        "key": YOUTUBE_API_KEY
    }
    r = requests.get(url, params=params, timeout=10)
    data = r.json()
    videos = []
    for item in data.get("items", []):
        vid = item["id"]["videoId"]
        title = item["snippet"]["title"]
        link = f"https://www.youtube.com/watch?v={vid}"
        videos.append({"title": title, "link": link})
    return videos

# Streamlit UI
st.markdown("---")
st.header("🤖 Free Nutrition Chatbot (Offline HuggingFace Model + YouTube)")

if "chat_history" not in st.session_state:
    st.session_state.chat_history = None

user_q = st.text_input("Ask me anything about food, meals, or nutrition:")

if st.button("Ask") and user_q.strip():
    # Encode user input
    new_input_ids = tokenizer.encode(user_q + tokenizer.eos_token, return_tensors="pt")

    # Append previous history if available
    bot_input_ids = torch.cat([st.session_state.chat_history, new_input_ids], dim=-1) if st.session_state.chat_history is not None else new_input_ids

    # Generate response
    st.session_state.chat_history = model.generate(bot_input_ids, max_length=1000, pad_token_id=tokenizer.eos_token_id)
    response = tokenizer.decode(st.session_state.chat_history[:, bot_input_ids.shape[-1]:][0], skip_special_tokens=True)

    # Search YouTube for related videos
    yt_query = f"{user_q} nutrition tutorial"
    videos = search_youtube(yt_query, max_results=2)

    # Display response
    st.markdown(f"**🤖 Bot:** {response}")
    if videos:
        st.markdown("### 🎥 Suggested Videos:")
        for v in videos:
            st.markdown(f"- [{v['title']}]({v['link']})")
            st.video(v["link"])
# ====== END: Free Offline Chatbot ======
