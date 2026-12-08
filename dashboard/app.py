"""
destn.ai  --  AI Visibility Platform
Wilmington & Beaches CVB
"""

import json, sys, html as _html, base64, tempfile
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
from datetime import datetime, timedelta, date as date_type
import os as _os

# ── Write GA4 credentials from env var if present (Railway deployment) ─────────
_ga4_creds_b64 = _os.getenv("GA4_CREDENTIALS_B64")
if _ga4_creds_b64:
    _tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".json")
    _tmp.write(base64.b64decode(_ga4_creds_b64))
    _tmp.close()
    _os.environ["GA4_CREDENTIALS_PATH"] = _tmp.name

def _safe_text(val) -> str:
    """Return a clean string; treats NaN/None as empty."""
    if val is None:
        return ""
    s = str(val)
    return "" if s.lower() in ("nan", "none", "") else s

def _resp(row) -> tuple:
    """Return (escaped_text, is_full) for a probe row."""
    full = _safe_text(row.get("full_response"))
    if full:
        return _html.escape(full), True
    snip = _safe_text(row.get("raw_snippet"))
    if snip:
        return _html.escape(snip), False
    return "No response captured.", False

import re as _re

def _highlight_brands(escaped_text: str, brand_terms: list) -> str:
    """Wrap matched brand terms with a yellow highlight span."""
    result = escaped_text
    for term in sorted(brand_terms, key=len, reverse=True):
        result = _re.sub(
            _re.escape(_html.escape(term)),
            f'<mark style="background:#fef08a;padding:0 2px;border-radius:2px;'
            f'font-weight:700;">{_html.escape(term)}</mark>',
            result,
            flags=_re.IGNORECASE,
        )
    return result


try:
    from textblob import TextBlob
    def _sentiment(text: str) -> float:
        if not text: return 0.0
        return round(TextBlob(str(text)).sentiment.polarity, 3)
except ImportError:
    def _sentiment(text: str) -> float:
        return 0.0

# Allow importing from pipeline/
sys.path.insert(0, str(Path(__file__).parent.parent / "pipeline"))
try:
    from db import get_conn, get_engine, execute, fetchone as db_fetchone, PH, IS_POSTGRES, DB_PATH as _DB_PATH
    from sqlalchemy import text as _sa_text
    _HAS_DB = True
except ImportError:
    _HAS_DB = False

try:
    from queries import QUERY_CATEGORIES, OUR_DESTINATIONS, QUERIES as ACTIVE_QUERIES, signal_found
except ImportError:
    def signal_found(signal, content):
        return signal in content
    ACTIVE_QUERIES    = []
    QUERY_CATEGORIES  = {}
    OUR_DESTINATIONS  = {
        "Wilmington":         ["wilmington"],
        "Wrightsville Beach": ["wrightsville beach"],
        "Carolina Beach":     ["carolina beach"],
        "Kure Beach":         ["kure beach"],
        "Figure Eight":       ["figure eight island", "figure 8 island"],
        "Cape Fear Region":   ["cape fear"],
    }


def _detect_destinations(text: str) -> dict:
    """Return {destination: bool} from response text."""
    tl = (str(text) if text else "").lower()
    return {name: any(signal_found(sig, tl) for sig in sigs)
            for name, sigs in OUR_DESTINATIONS.items()}

import os as _os
DB_PATH = _DB_PATH if _HAS_DB else Path(_os.getenv("DB_PATH", str(Path(__file__).parent.parent / "data" / "traffic.db")))

st.set_page_config(
    page_title="destn.ai | Wilmington & Beaches",
    page_icon="",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Design tokens ─────────────────────────────────────────────────────────────
TEAL_DARK  = "#1a3c4d"
BLUE       = "#0576a6"
BLUE2      = "#1f6db6"
BLUE_LIGHT = "#57b8e0"
BLUE_PALE  = "#d6eef8"
GREEN      = "#a2ce37"
RED        = "#d2462a"
NAVY       = "#22302f"
WHITE      = "#ffffff"
GRAY_LIGHT = "#f4f7fa"
GRAY_MID   = "#dde4ea"
TEXT       = "#1b2a33"
MUTED      = "#4a5f6d"

PLOTLY = dict(
    template="plotly_white",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(color=TEXT, family="Inter, Segoe UI, sans-serif", size=13),
    margin=dict(l=8, r=8, t=36, b=8),
)

# ── Session state ─────────────────────────────────────────────────────────────
if "page" not in st.session_state:
    st.session_state.page = "overview"
if "selected_probe" not in st.session_state:
    st.session_state.selected_probe = None


# ── Global styles ─────────────────────────────────────────────────────────────
st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

:root {{ color-scheme: light; }}
*, html, body {{
  box-sizing: border-box;
  font-family: 'Inter', 'Segoe UI', Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
}}
[data-testid="stAppViewContainer"] {{
  background: {GRAY_LIGHT};
  color: {TEXT};
}}
[data-testid="stSidebar"] {{ display: none !important; }}
.block-container {{
  padding: 20px 32px 48px !important;
  max-width: 1500px !important;
}}
[data-testid="stCaptionContainer"], .stCaption {{ color: {MUTED} !important; font-size: 0.82rem !important; }}

/* ── Bordered containers = cards ─────────────────────── */
[data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stVerticalBlock"]:has(> .stElementContainer .card-title) {{
  background: {WHITE};
  border-color: {GRAY_MID} !important;
  border-radius: 14px !important;
  box-shadow: 0 1px 2px rgba(16,42,56,0.04), 0 4px 14px rgba(16,42,56,0.05);
}}
#MainMenu, footer, header {{ visibility: hidden; }}

/* ── Brand header ─────────────────────────────────────── */
.top-nav {{
  background: {WHITE};
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  height: 72px;
  border: 1px solid {GRAY_MID};
  border-bottom: none;
  border-radius: 14px 14px 0 0;
}}
.brand-badge {{
  background: {BLUE};
  color: #fff;
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 0.5px;
  padding: 5px 14px;
  border-radius: 6px;
  margin-right: 10px;
}}
.brand-sub {{
  color: {MUTED};
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.2px;
}}
/* nav + date row closes the header card */
[data-testid="stHorizontalBlock"]:has(.st-key-nav_radio) {{
  background: {WHITE};
  border: 1px solid {GRAY_MID};
  border-top: 1px solid {GRAY_LIGHT};
  border-radius: 0 0 14px 14px;
  padding: 4px 12px 8px;
  margin-bottom: 28px;
  align-items: center;
  box-shadow: 0 4px 14px rgba(16,42,56,0.05);
}}

/* ── Nav pill bar (scoped to key class) ──────────────── */

.st-key-nav_radio [data-testid="stWidgetLabel"] {{ display: none !important; }}
.st-key-nav_radio div[role="radiogroup"] {{
  display: flex !important;
  flex-direction: row !important;
  flex-wrap: nowrap !important;
  align-items: center !important;
  gap: 2px !important;
  background: {WHITE} !important;
  padding: 6px 0 !important;
  margin: 0 !important;
  max-height: none !important;
  overflow-y: visible !important;
  overflow-x: auto !important;
  border: none !important;
  border-radius: 0 !important;
}}
.st-key-nav_radio div[role="radiogroup"] label {{
  background: transparent !important;
  border: none !important;
  border-bottom: none !important;
  border-radius: 6px !important;
  color: {TEXT} !important;
  font-size: 14px !important;
  font-weight: 600 !important;
  padding: 8px 13px !important;
  cursor: pointer !important;
  white-space: nowrap !important;
  overflow: visible !important;
  text-overflow: clip !important;
  max-width: none !important;
  letter-spacing: 0.2px !important;
  transition: all 0.12s !important;
  display: inline-flex !important;
  align-items: center !important;
  text-shadow: none !important;
}}
.st-key-nav_radio div[role="radiogroup"] label:hover {{
  background: {GRAY_LIGHT} !important;
  color: {TEAL_DARK} !important;
}}
.st-key-nav_radio div[role="radiogroup"] label:has(input:checked) {{
  background: {BLUE} !important;
  color: {WHITE} !important;
  font-weight: 700 !important;
}}
.st-key-nav_radio div[role="radiogroup"] input {{ display: none !important; }}
.st-key-nav_radio div[role="radiogroup"] label > div:first-child {{ display: none !important; }}
/* newer Streamlit nests the radio circle beside the label text */
.st-key-nav_radio div[role="radiogroup"] label > div > div:not([data-testid="stMarkdownContainer"]),
.st-key-cat_toggle div[role="radiogroup"] label > div > div:not([data-testid="stMarkdownContainer"]),
.st-key-query_list div[role="radiogroup"] label > div > div:not([data-testid="stMarkdownContainer"]) {{ display: none !important; }}
.st-key-nav_radio div[role="radiogroup"] label p,
.st-key-cat_toggle div[role="radiogroup"] label p,
.st-key-query_list div[role="radiogroup"] label p {{ font-size: inherit !important; font-weight: inherit !important; }}
.st-key-nav_radio div[role="radiogroup"] label p,
.st-key-cat_toggle div[role="radiogroup"] label p {{ color: {TEXT} !important; }}
.st-key-nav_radio div[role="radiogroup"] label:has(input:checked) p,
.st-key-cat_toggle div[role="radiogroup"] label:has(input:checked) p {{ color: {WHITE} !important; }}
.st-key-query_list div[role="radiogroup"] label p {{ color: {TEXT} !important; }}
.st-key-query_list div[role="radiogroup"] label:has(input:checked) p {{ color: {BLUE2} !important; }}
.kpi {{ min-height: 118px; }}

/* ── Date range selectbox in nav ─────────────────────── */
.st-key-range_mode {{ padding: 0 !important; }}
.st-key-range_mode [data-testid="stWidgetLabel"] {{ display: none !important; }}
.st-key-range_mode [data-testid="stSelectbox"] > div {{
  background: {GRAY_LIGHT} !important;
  border: 1px solid {GRAY_MID} !important;
  border-radius: 6px !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  color: {TEXT} !important;
}}
.st-key-custom_dates [data-testid="stWidgetLabel"] {{ display: none !important; }}

/* ── Page wrapper ─────────────────────────────────────── */
.page-wrap {{
  padding: 26px 32px;
  animation: fadeUp 0.25s ease;
}}
@keyframes fadeUp {{
  from {{ opacity:0; transform:translateY(6px); }}
  to   {{ opacity:1; transform:translateY(0); }}
}}

/* ── Page header ── */
.page-header {{ margin-bottom: 22px; }}
.page-title  {{ font-size: 1.6rem; font-weight: 800; color: {TEXT}; margin: 0; letter-spacing: -0.4px; }}
.page-sub    {{ font-size: 0.92rem; color: {MUTED}; margin-top: 4px; }}

/* ── Cards ── */
.card {{
  background: {WHITE};
  border: 1px solid {GRAY_MID};
  border-radius: 12px;
  padding: 20px 22px;
  margin-bottom: 16px;
}}
.card-title {{
  font-size: 0.95rem;
  font-weight: 700;
  color: {TEXT};
  letter-spacing: -0.1px;
  margin: 2px 0 6px;
}}

/* ── KPI cards ── */
.kpi {{
  background: {WHITE};
  border: 1px solid {GRAY_MID};
  border-top: 4px solid {BLUE};
  border-radius: 14px;
  padding: 18px 20px;
  box-shadow: 0 1px 2px rgba(16,42,56,0.04), 0 4px 14px rgba(16,42,56,0.05);
  height: 100%;
}}
.kpi-val {{ font-size: 2rem; font-weight: 800; color: {TEXT}; line-height: 1.05; letter-spacing: -0.5px; }}
.kpi-lbl {{ font-size: 0.78rem; font-weight: 600; color: {MUTED}; margin-top: 8px; }}
.kpi-up  {{ color: #2e7d32; font-size: 0.82rem; font-weight: 700; margin-top: 6px; }}
.kpi-dn  {{ color: {RED};   font-size: 0.82rem; font-weight: 700; margin-top: 6px; }}

/* ── Category toggle ── */
.st-key-cat_toggle div[role="radiogroup"] {{
  display: flex !important;
  flex-direction: row !important;
  gap: 4px !important;
  background: transparent !important;
  padding: 0 !important;
  border: none !important;
  border-radius: 0 !important;
  max-height: none !important;
  overflow-y: visible !important;
}}
.st-key-cat_toggle div[role="radiogroup"] label {{
  background: {WHITE} !important;
  border: 1.5px solid {GRAY_MID} !important;
  border-radius: 20px !important;
  color: {TEXT} !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  padding: 6px 16px !important;
  cursor: pointer !important;
  white-space: nowrap !important;
  max-width: none !important;
  overflow: visible !important;
  letter-spacing: 0.2px !important;
  transition: all 0.12s !important;
  text-shadow: none !important;
}}
.st-key-cat_toggle div[role="radiogroup"] label:hover {{
  border-color: {BLUE_LIGHT} !important;
  color: {TEAL_DARK} !important;
}}
.st-key-cat_toggle div[role="radiogroup"] label:has(input:checked) {{
  background: {TEAL_DARK} !important;
  border-color: {TEAL_DARK} !important;
  color: {WHITE} !important;
  font-weight: 700 !important;
}}
.st-key-cat_toggle div[role="radiogroup"] input {{ display: none !important; }}
.st-key-cat_toggle [data-testid="stWidgetLabel"] {{ display: none !important; }}

/* ── Query list (citation page) ── */
.st-key-query_list div[role="radiogroup"] {{
  display: flex !important;
  flex-direction: column !important;
  max-height: 540px !important;
  overflow-y: auto !important;
  overflow-x: hidden !important;
  background: {WHITE} !important;
  border: 1px solid {GRAY_MID} !important;
  border-radius: 10px !important;
  padding: 4px 0 !important;
  gap: 0 !important;
}}
.st-key-query_list div[role="radiogroup"] label {{
  background: transparent !important;
  border: none !important;
  border-bottom: 1px solid {GRAY_MID} !important;
  border-radius: 0 !important;
  color: {TEXT} !important;
  font-size: 0.88rem !important;
  font-weight: 500 !important;
  padding: 10px 14px !important;
  cursor: pointer !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
  max-width: 100% !important;
  display: block !important;
  text-shadow: none !important;
  letter-spacing: 0 !important;
  transition: background 0.1s !important;
}}
.st-key-query_list div[role="radiogroup"] label:last-child {{
  border-bottom: none !important;
}}
.st-key-query_list div[role="radiogroup"] label:hover {{
  background: {GRAY_LIGHT} !important;
}}
.st-key-query_list div[role="radiogroup"] label:has(input:checked) {{
  background: {BLUE_PALE} !important;
  color: {BLUE2} !important;
  font-weight: 700 !important;
  border-left: 3px solid {BLUE} !important;
}}
.st-key-query_list div[role="radiogroup"] input {{ display: none !important; }}
.st-key-query_list [data-testid="stWidgetLabel"] {{ display: none !important; }}

/* ── Detail panel ── */
.detail-panel {{
  background: {WHITE};
  border: 1px solid {GRAY_MID};
  border-radius: 12px;
  padding: 20px;
  position: sticky;
  top: 70px;
  max-height: calc(100vh - 90px);
  overflow-y: auto;
}}

/* ── Misc overrides ── */
[data-testid="stHorizontalBlock"] {{ gap: 16px; }}
div.stButton > button {{
  background: {BLUE}; color: white; border: none;
  border-radius: 8px; font-size: 0.85rem; font-weight: 600;
  padding: 8px 16px; transition: background 0.15s;
}}
div.stButton > button:hover {{ background: {BLUE2}; color: white; }}
</style>
""", unsafe_allow_html=True)


# ── Sentiment label + color ───────────────────────────────────────────────────
def _sent_label(score: float) -> str:
    if score >= 0.15:  return "Positive"
    if score <= -0.15: return "Negative"
    return "Neutral"

def _sent_color(score: float) -> tuple:
    """Return (bg, text) hex pair."""
    if score >= 0.15:  return ("#dcfce7", "#166534")   # green
    if score <= -0.15: return ("#fee2e2", "#991b1b")   # red
    return ("#fdf6e3", "#6b5c3a")                       # beige for neutral

def _bar_color(score: float) -> str:
    if score >= 0.15:  return "#4ade80"   # green
    if score <= -0.15: return "#f87171"   # red
    return "#e5d5b0"                       # beige / neutral

def _content_suggestion(query: str) -> tuple:
    """Return (summary_paragraph, todo_list) tailored to the query."""
    ql = query.lower()

    is_drive      = any(c in ql for c in ["charlotte","raleigh","durham","greensboro","atlanta","driving distance","road trip"])
    is_bach       = any(x in ql for x in ["bachelorette","girls trip","girls weekend"])
    is_guys       = "guys trip" in ql
    is_couples    = any(x in ql for x in ["couple","romantic","romance","honeymoon"])
    is_family     = any(x in ql for x in ["famil","kids","children"])
    is_food       = any(x in ql for x in ["food","nightlife","foodie","dining","restaurant"])
    is_outdoor    = any(x in ql for x in ["outdoor","surf","kayak","hiking","activities"])
    is_history    = any(x in ql for x in ["history","culture","historic","heritage"])
    is_hidden     = any(x in ql for x in ["hidden","underrated","secret","undiscovered","off the beaten"])
    is_nc         = "north carolina" in ql or "nc beach" in ql or " nc " in ql
    is_east_coast = "east coast" in ql or "atlantic coast" in ql
    is_southeast  = any(x in ql for x in ["southeast","southern","south"])
    is_summer     = "summer" in ql
    is_weekend    = "weekend" in ql or "getaway" in ql or "long weekend" in ql
    is_swim       = "swim" in ql
    is_affordable = "affordable" in ql or "budget" in ql

    if is_drive:
        city = next((c for c in ["Charlotte","Raleigh","Durham","Greensboro","Atlanta"] if c.lower() in ql), "your city")
        blurb = f"Drive-market queries are the easiest wins — visitors from {city} are already looking for a quick beach trip and Wilmington is perfectly positioned. A dedicated page optimized for this intent can earn direct AI citation."
        todos = [
            f"Create a '{city} to Wilmington Beaches' landing page (driving time, distance, route tips)",
            f"Add a 'Why {city} residents choose Wrightsville Beach' section",
            "Build a 48-hour weekend itinerary (depart Friday, return Sunday)",
            "Include comparison table: Wilmington vs. closer alternatives for this market",
            f"Target meta title: 'Best Beach from {city} — Wilmington & Wrightsville Beach'",
            "Submit the new page to Google Search Console and request indexing",
        ]
    elif is_bach or is_guys:
        trip_type = "Bachelorette & Girls Trip" if is_bach else "Guys Trip"
        blurb = f"High-intent trip-planning queries where a single well-structured guide can dominate AI results. Wilmington's historic downtown nightlife + beach access is a natural fit that isn't well-represented in current AI training data."
        todos = [
            f"Publish '{trip_type} Guide to Wilmington, NC' as a standalone page",
            "Highlight downtown bar crawl route on the historic Cotton Exchange block",
            "Add spa / activity partner listings with booking links",
            "Include 'book your group rental' call-to-action with VRBO/Airbnb deep links",
            f"Target: '{trip_type.lower()} Wilmington NC', 'Wilmington beach party weekend'",
            "Pitch the guide to 3 wedding / travel influencers for organic reach",
        ]
    elif is_couples:
        blurb = "Romantic-getaway queries convert well and Wilmington's combination of a walkable historic downtown, sunset cruises, and uncrowded beaches is a strong narrative that current AI responses underutilize."
        todos = [
            "Create a 'Romantic Wilmington & Beaches' hub page",
            "Feature sunset sailing tours and private beachfront dinner packages",
            "Add a curated list of waterfront restaurants with outdoor seating",
            "Highlight historic bed & breakfast options in downtown Wilmington",
            "Build a '2-Night Romance Itinerary' with map embed",
            "Target: 'romantic getaway NC coast', 'couples trip Wilmington NC'",
        ]
    elif is_family:
        blurb = "Family-travel queries are highly competitive but Wilmington punches above its weight — the NC Aquarium, Carolina Beach State Park, and safe shallow beaches are strong hooks that need better content packaging."
        todos = [
            "Build a 'Wilmington NC with Kids' comprehensive guide page",
            "Feature NC Aquarium at Fort Fisher as the #1 family activity",
            "Add beach comparison: Carolina Beach (calm water, boardwalk) vs. Wrightsville (surf, nightlife)",
            "Create a printable 'Wilmington Family Summer Checklist'",
            "Target: 'Wilmington NC family vacation', 'best NC beaches for kids'",
            "Add safety info (lifeguard hours, parking, facilities) to each beach page",
        ]
    elif is_food:
        blurb = "AI tools consistently recommend destinations with robust dining content. Wilmington's seafood scene, craft breweries, and farm-to-table restaurants are under-documented — a structured food guide could unlock multiple citations."
        todos = [
            "Build a 'Wilmington Food & Drink Guide' hub page with category filters",
            "Create a 'Best Seafood Restaurants in Wilmington' listicle (AI loves lists)",
            "Add a Wilmington craft beer trail map",
            "Feature locally-owned restaurants with brief chef/story profiles",
            "Target: 'best seafood Wilmington NC', 'Wilmington restaurants waterfront'",
            "Add LocalBusiness structured data (schema.org) for top 10 restaurants",
        ]
    elif is_outdoor:
        blurb = "Outdoor and adventure travel is a fast-growing AI query category. Wilmington's surfing, paddleboarding, kayaking, and state park hiking are almost never cited — a dedicated adventures page would fill a real gap."
        todos = [
            "Create 'Outdoor Adventures in Wilmington & Beaches' landing page",
            "Feature surf schools at Wrightsville Beach with booking links",
            "Add kayak and paddleboard rental map with launch points",
            "Highlight Fort Fisher State Recreation Area and Carolina Beach State Park trails",
            "Target: 'surfing Wilmington NC', 'water sports Wrightsville Beach'",
            "Partner with local outfitters for co-created content and backlinks",
        ]
    elif is_history:
        blurb = "History and culture queries are where Wilmington has a clear competitive edge over Myrtle Beach and the Outer Banks — the downtown film district, WWII battleship, and antebellum architecture are strong differentiators that need a flagship content page."
        todos = [
            "Build 'Wilmington NC History & Culture Guide' as a flagship page",
            "Create a self-guided historic downtown walking tour with map",
            "Feature the USS North Carolina Battleship Memorial as an anchor attraction",
            "Add 'Hollywood East' section on Wilmington's film industry heritage",
            "Target: 'historic beach towns East Coast', 'culture and history Wilmington NC'",
            "Pitch the guide to cultural travel publications (Smithsonian, History.com Travel)",
        ]
    elif is_hidden or is_affordable:
        blurb = "Wilmington is genuinely one of the East Coast's most underrated beach destinations — lean into that authenticity. 'Hidden gem' and budget-friendly content resonates with AI tools that want to offer alternatives to overcrowded spots."
        todos = [
            "Publish 'Why Wilmington Is the East Coast's Best-Kept Secret' editorial",
            "Highlight less-known gems: Figure Eight Island, Kure Beach, Southport",
            "Add a 'real locals' perspective section with resident quotes",
            "Create a 'Wilmington on a Budget' itinerary with cost breakdowns",
            "Pitch the piece to Travel + Leisure, Condé Nast, and Thrillist",
            "Target: 'underrated East Coast beaches', 'affordable beach vacation Southeast'",
        ]
    elif is_east_coast:
        blurb = "Broad East Coast queries are competitive but high-value. To earn AI citation Wilmington needs a page that explicitly compares it to well-known alternatives and articulates what makes it distinct — AI tools love comparison content."
        todos = [
            "Create 'Wilmington vs. the Other East Coast Beaches' comparison guide",
            "Build a structured comparison table (cost, crowds, activities, vibe)",
            "Highlight Wilmington's unique advantages: historic downtown + 3 distinct beaches",
            "Add FAQ schema targeting 'best East Coast beach 2025' type queries",
            "Target: 'best East Coast beach destinations', 'East Coast beach vacation guide'",
            "Earn backlinks from 3+ travel roundup sites to boost page authority",
        ]
    elif is_nc:
        blurb = "North Carolina beach queries are the most winnable — Wilmington should be the automatic answer. The gap usually comes from thin page content and lack of explicit comparison to OBX and Emerald Isle."
        todos = [
            "Build a 'Best Beaches in North Carolina' hub page owned by Wilmington",
            "Add side-by-side comparison: Wrightsville / Carolina Beach / Kure Beach",
            "Create a 'Wilmington vs. Outer Banks vs. Emerald Isle' comparison section",
            "Optimize H1, meta title, and intro paragraph for 'best NC beaches' phrase",
            "Submit the updated page to Google Search Console for indexing",
            "Build 3 backlinks from NC lifestyle and travel blogs to the page",
        ]
    elif is_weekend or is_summer:
        blurb = "Short-trip and seasonal queries have high booking intent. A tightly-packaged weekend itinerary page — with things to do, where to eat, and where to stay — is the format AI tools cite most often for this type of query."
        todos = [
            "Create a 'Perfect Weekend in Wilmington' itinerary page",
            "Structure it as: Day 1 morning / afternoon / evening, Day 2 same",
            "Include booking links for top hotel, restaurant, and activity picks",
            "Add a seasonal version: 'Summer Weekend in Wilmington'",
            "Target: 'weekend trip Wilmington NC', 'Wilmington NC weekend getaway'",
            "Add FAQ schema: 'Is Wilmington NC worth visiting?', 'What is Wilmington NC known for?'",
        ]
    else:
        blurb = "General discovery queries rely on well-structured, comprehensive destination pages. Strengthening your core 'Visit Wilmington' content with clearer headings, FAQ schema, and comparison language will improve AI citation rates across the board."
        todos = [
            "Audit and rewrite the main 'Visit Wilmington' landing page intro",
            "Add a 'Why Wilmington?' section with 5 clear differentiators",
            "Build a comprehensive 'Things to Do' hub with filterable categories",
            "Add FAQ schema to key pages targeting common travel questions",
            "Implement TouristDestination structured data (schema.org) site-wide",
            "Run a content gap analysis vs. VisitMyrtleBeach.com to identify missing pages",
        ]

    return blurb, todos


def _extract_quote(text: str, score: float, max_len: int = 320) -> str:
    """Return the sentence from *text* most representative of the sentiment."""
    text = _safe_text(text)
    if not text:
        return "No response captured."
    try:
        from textblob import TextBlob
        sents = TextBlob(str(text)).sentences
        if not sents:
            return text[:max_len]
        if score >= 0.15:
            best = max(sents, key=lambda s: s.sentiment.polarity)
        elif score <= -0.15:
            best = min(sents, key=lambda s: s.sentiment.polarity)
        else:
            best = min(sents, key=lambda s: abs(s.sentiment.polarity))
        q = str(best).strip()
        return q if len(q) <= max_len else q[:max_len] + "..."
    except Exception:
        return text[:max_len]


# ── Helper: query category ────────────────────────────────────────────────────
def _query_cat(q: str) -> str:
    """Classify query as local / regional / national. Keywords checked first."""
    ql = q.lower()
    # Local drive-market queries
    if any(s in ql for s in ["charlotte", "raleigh", "durham", "greensboro", "fayetteville",
                               "winston-salem", "chapel hill", "asheville", "piedmont",
                               "from atlanta", "road trip from", "driving distance"]):
        return "local"
    # Regional NC queries
    if any(s in ql for s in ["north carolina", "nc beach", " nc ", "nc coast"]):
        return "regional"
    # Fall back to QUERY_CATEGORIES dict, then national
    return QUERY_CATEGORIES.get(q, "national")


# ── Data loaders ──────────────────────────────────────────────────────────────
def _today_probe_count() -> int:
    """Return how many probe rows exist for today (no cache — always fresh)."""
    try:
        conn = get_conn()
        today = datetime.today().strftime("%Y-%m-%d")
        row = db_fetchone(conn, f"SELECT COUNT(*) FROM probe_runs WHERE run_date = {PH}", (today,))
        conn.close()
        return row[0] if row else 0
    except Exception:
        return 0


def _probe_run_info() -> dict:
    """Return metadata about the most recent probe run (no cache)."""
    try:
        conn = get_conn()
        row = db_fetchone(conn, """
            SELECT run_date,
                   COUNT(*)                        AS total_rows,
                   COUNT(DISTINCT query)            AS unique_queries,
                   COUNT(DISTINCT source)           AS sources,
                   SUM(mentioned)                  AS cited,
                   MAX(fetched_at)                 AS last_fetched
            FROM probe_runs
            WHERE run_date = (SELECT MAX(run_date) FROM probe_runs)
        """)
        conn.close()
        if row and row[0]:
            return {
                "run_date":       row[0],
                "total_rows":     row[1],
                "unique_queries": row[2],
                "sources":        row[3],
                "cited":          row[4],
                "last_fetched":   row[5],
            }
    except Exception:
        pass
    return {}


def load_custom_queries_df() -> pd.DataFrame:
    """Load all custom queries (active + inactive) from DB — no cache so edits show instantly."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            return pd.read_sql(_sa_text("SELECT id, query, category, active, created_at FROM custom_queries ORDER BY created_at DESC"), conn)
    except Exception:
        return pd.DataFrame(columns=["id","query","category","active","created_at"])


def _cq_write(sql: str, params: tuple):
    """Helper for custom-query writes (insert / update / delete)."""
    conn = get_conn()
    execute(conn, sql, params)
    conn.close()


@st.cache_data(ttl=60)
def load_all_time_probe_stats():
    """All-time cumulative cited counts per query — not filtered by date."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            df = pd.read_sql(_sa_text("""
                SELECT query,
                       SUM(mentioned)      AS all_cited,
                       COUNT(*)            AS all_runs
                FROM probe_runs
                GROUP BY query
            """), conn)
        return df
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=60)
def load_run_history():
    """Summary of every probe run date for the history log."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            df = pd.read_sql(_sa_text("""
                SELECT run_date,
                       COUNT(DISTINCT source)  AS sources,
                       COUNT(DISTINCT query)   AS queries,
                       SUM(mentioned)          AS cited,
                       COUNT(*)                AS total_rows,
                       ROUND(SUM(mentioned) * 100.0 / COUNT(*), 1) AS mention_rate,
                       MIN(fetched_at)         AS started_at,
                       MAX(fetched_at)         AS finished_at
                FROM probe_runs
                GROUP BY run_date
                ORDER BY run_date DESC
            """), conn)
        return df
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=300)
def load_traffic(start_date: str, end_date: str):
    """start_date / end_date in YYYYMMDD format."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            df = pd.read_sql(
                f"SELECT * FROM ai_traffic WHERE date >= '{start_date}' AND date <= '{end_date}' ORDER BY date",
                conn
            )
            sm = pd.read_sql(
                f"SELECT * FROM daily_summary WHERE date >= '{start_date}' AND date <= '{end_date}' ORDER BY date",
                conn
            )
        for f in [df, sm]:
            if not f.empty:
                f["date"] = pd.to_datetime(f["date"], format="%Y%m%d", errors="coerce")
        return df, sm
    except Exception as _e:
        st.session_state["_traffic_err"] = str(_e)
        return pd.DataFrame(), pd.DataFrame()


@st.cache_data(ttl=60)
def load_probes(start_date: str, end_date: str):
    """start_date / end_date in YYYY-MM-DD format."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            df = pd.read_sql(
                f"SELECT * FROM probe_runs WHERE run_date >= '{start_date}' AND run_date <= '{end_date}' ORDER BY run_date DESC, id",
                conn
            )
    except Exception:
        df = pd.DataFrame()
    if not df.empty:
        df["run_date"]    = pd.to_datetime(df["run_date"])

        def _jload(x, fallback):
            """Safe json.loads — returns fallback for NaN, None, or empty."""
            if x is None: return fallback
            if not isinstance(x, str): return fallback
            s = x.strip()
            return json.loads(s) if s else fallback

        df["competitors"] = df["competitors"].apply(lambda x: _jload(x, {}))
        df["cited_urls"]  = df["cited_urls"].apply(lambda x: _jload(x, []))
        df["citations"]   = df["citations"].apply(lambda x: _jload(x, []))
        df["brand_terms"] = df["brand_terms"].apply(lambda x: _jload(x, []))

        # our_destinations: use stored value or compute on-the-fly from full_response
        if "our_destinations" in df.columns:
            df["our_destinations"] = df.apply(
                lambda r: _jload(r["our_destinations"], None)
                          or _detect_destinations(_safe_text(r.get("full_response"))
                                                  or _safe_text(r.get("raw_snippet","")))
                , axis=1)
        else:
            resp_col = "full_response" if "full_response" in df.columns else "raw_snippet"
            df["our_destinations"] = df[resp_col].apply(lambda x: _detect_destinations(_safe_text(x)))
        # Compute sentiment if column missing or all-zero (old rows)
        if "sentiment_score" not in df.columns or df["sentiment_score"].fillna(0).abs().sum() == 0:
            resp_col = "full_response" if "full_response" in df.columns else "raw_snippet"
            df["sentiment_score"] = df[resp_col].apply(_sentiment)
        else:
            df["sentiment_score"] = df["sentiment_score"].fillna(0).apply(
                lambda v: _sentiment(v) if v == 0 else v
            )
    return df


# ── Brand header ──────────────────────────────────────────────────────────────
_logo_path = Path(__file__).parent / "destin.ai logo.png"
_logo_html = ""
if _logo_path.exists():
    _logo_b64 = base64.b64encode(_logo_path.read_bytes()).decode()
    _logo_html = f'<img src="data:image/png;base64,{_logo_b64}" style="height:60px; display:block;" alt="destn.ai">'
else:
    _logo_html = '<div class="brand-badge">destn.ai</div>'

st.markdown(f"""
<div class="top-nav">
  <div style="display:flex;align-items:center;">{_logo_html}</div>
  <div class="brand-sub">Wilmington &amp; Beaches CVB &nbsp;&mdash;&nbsp; AI Visibility Platform</div>
</div>
""", unsafe_allow_html=True)

# ── Nav bar + date range ──────────────────────────────────────────────────────
pages_def  = ["Overview", "AI Citations", "Traffic Trends", "Geography", "Landing Pages", "Queries", "About"]
pages_keys = ["overview", "citations", "traffic", "geo", "lp", "queries", "about"]

nav_col, date_col = st.columns([6, 1.3])

with nav_col:
    selected_label = st.radio(
        "nav", pages_def,
        index=pages_keys.index(st.session_state.page),
        horizontal=True,
        label_visibility="collapsed",
        key="nav_radio",
    )
    new_key = pages_keys[pages_def.index(selected_label)]
    if new_key != st.session_state.page:
        st.session_state.page = new_key
        st.session_state.selected_probe = None
        st.rerun()

with date_col:
    st.markdown(f"""
    <div style="font-size:11px; font-weight:700; text-transform:uppercase;
         letter-spacing:0.8px; color:{MUTED}; padding-top:6px;">Date range</div>""", unsafe_allow_html=True)

    range_mode = st.selectbox(
        "range",
        ["Last 7 days", "Last 14 days", "Last 30 days", "Last 60 days", "Last 90 days", "Custom"],
        index=4,
        label_visibility="collapsed",
        key="range_mode",
    )

    today = datetime.today().date()
    if range_mode == "Custom":
        date_range = st.date_input(
            "Custom dates",
            value=(today - timedelta(days=90), today),
            label_visibility="collapsed",
            key="custom_dates",
        )
        if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
            start_d, end_d = date_range[0], date_range[1]
        elif isinstance(date_range, (list, tuple)) and len(date_range) == 1:
            start_d, end_d = date_range[0], today
        else:
            start_d, end_d = today - timedelta(days=90), today
    else:
        n = int(range_mode.split()[1])   # "Last 30 days" -> 30
        start_d = today - timedelta(days=n)
        end_d   = today

# Convert to string keys used by loaders
traffic_start = start_d.strftime("%Y%m%d")
traffic_end   = end_d.strftime("%Y%m%d")
probe_start   = start_d.strftime("%Y-%m-%d")
probe_end     = end_d.strftime("%Y-%m-%d")

# ── Load data ─────────────────────────────────────────────────────────────────
df, summary = load_traffic(traffic_start, traffic_end)
probe_df    = load_probes(probe_start, probe_end)
# Filter to active built-in + active custom queries
_cq_active = set(load_custom_queries_df().query("active == 1")["query"].tolist()) if _HAS_DB else set()
if ACTIVE_QUERIES and not probe_df.empty:
    probe_df = probe_df[probe_df["query"].isin(set(ACTIVE_QUERIES) | _cq_active)]
page        = st.session_state.page

# Pre-compute traffic aggregates
if not df.empty:
    total_ai   = int(df["sessions"].sum())
    total_conv = int(df["conversions"].sum())
    avg_share  = summary["ai_share_pct"].mean() if not summary.empty else 0
    eng_total  = int(df["engaged_sessions"].sum())
    eng_rate   = eng_total / total_ai * 100 if total_ai else 0
    n_sources  = df["source_name"].nunique()
    mid        = datetime.combine(start_d + (end_d - start_d) / 2, datetime.min.time())
    prev_s     = df[df["date"] < mid]["sessions"].sum()
    curr_s     = df[df["date"] >= mid]["sessions"].sum()
    growth     = (curr_s - prev_s) / max(prev_s, 1) * 100
    src = (df.groupby("source_name")
             .agg(sessions=("sessions","sum"), conversions=("conversions","sum"),
                  engaged=("engaged_sessions","sum"))
             .reset_index()
             .assign(share=lambda x: x.sessions/x.sessions.sum()*100,
                     eng_rate=lambda x: x.engaged/x.sessions*100,
                     conv_rate=lambda x: x.conversions/x.sessions*100)
             .sort_values("sessions", ascending=False).reset_index(drop=True))
else:
    total_ai=total_conv=eng_rate=n_sources=growth=avg_share=0
    src=pd.DataFrame()

probe_total  = len(probe_df)
probe_cited  = int((probe_df.groupby("query")["mentioned"].max() > 0).sum()) if probe_total else 0
probe_rate   = probe_df["mentioned"].sum() / probe_total * 100 if probe_total else 0


def card_title(text: str):
    st.markdown(f'<div class="card-title">{_html.escape(text)}</div>', unsafe_allow_html=True)


# ── KPI helper ────────────────────────────────────────────────────────────────
def kpi(col, val, lbl, delta=None, suffix="", accent=BLUE):
    d = ""
    if delta is not None:
        cls  = "kpi-up" if delta >= 0 else "kpi-dn"
        sign = "+" if delta >= 0 else ""
        d = f'<div class="{cls}">{sign}{delta:.1f}%</div>'
    col.markdown(
        f'<div class="kpi" style="border-top-color:{accent}">'
        f'<div class="kpi-val">{val}{suffix}</div>'
        f'<div class="kpi-lbl">{lbl}</div>{d}</div>',
        unsafe_allow_html=True
    )




# ==============================================================================
# OVERVIEW
# ==============================================================================
if page == "overview":
    st.markdown(
        '<div class="page-header">'
        '<div class="page-title">Overview</div>'
        f'<div class="page-sub">AI visibility at a glance &mdash; {start_d.strftime("%b %d")} to {end_d.strftime("%b %d, %Y")}</div>'
        '</div>', unsafe_allow_html=True
    )

    c1,c2,c3,c4,c5 = st.columns(5)
    kpi(c1, f"{total_ai:,}",     "AI Sessions",       delta=growth)
    kpi(c2, f"{avg_share:.1f}",  "AI Traffic Share",  suffix="%", accent=BLUE_LIGHT)
    kpi(c3, f"{eng_rate:.1f}",   "Engaged Rate",      suffix="%", accent="#2e7d32")
    kpi(c4, f"{total_conv:,}",   "Conversions",       accent="#7b1fa2")
    kpi(c5, f"{probe_rate:.1f}", "AI Mention Rate",   suffix="%", accent=GREEN)

    st.markdown("<br>", unsafe_allow_html=True)
    col_l, col_r = st.columns([3, 2])

    with col_l:
        with st.container(border=True):
            card_title('AI Sessions Over Time')
            if not df.empty:
                fig = px.area(
                    df.groupby(["date","source_name"])["sessions"].sum().reset_index(),
                    x="date", y="sessions", color="source_name",
                    color_discrete_sequence=[BLUE, BLUE_LIGHT, "#a2ce37", "#f97316", "#9c27b0"],
                    labels={"sessions":"Sessions","date":"","source_name":"Source"}
                )
                fig.update_layout(height=240, hovermode="x unified", legend_title="", **PLOTLY)
                fig.update_traces(line_width=1.5)
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.caption("No traffic data for this period.")

    with col_r:
        with st.container(border=True):
            card_title('By AI Tool')
            if not src.empty:
                fig2 = px.pie(src, values="sessions", names="source_name", hole=0.58,
                              color_discrete_sequence=[BLUE, BLUE_LIGHT, "#a2ce37", "#f97316", "#9c27b0"])
                fig2.update_layout(height=240, **PLOTLY)
                st.plotly_chart(fig2, use_container_width=True)
            else:
                st.caption("No traffic data for this period.")

    col_a, col_b = st.columns(2)
    with col_a:
        with st.container(border=True):
            card_title('AI Traffic Share Trend')
            if not summary.empty:
                fig3 = px.line(summary, x="date", y="ai_share_pct", markers=True,
                               labels={"ai_share_pct":"Share (%)","date":""})
                fig3.update_traces(line_color=BLUE, line_width=2,
                                   fill="tozeroy", fillcolor="rgba(5,118,166,0.07)")
                fig3.update_layout(height=190, **PLOTLY)
                st.plotly_chart(fig3, use_container_width=True)

    with col_b:
        with st.container(border=True):
            card_title('AI Mention Rate Trend')
            if not probe_df.empty:
                dr = (probe_df.groupby("run_date")
                      .agg(t=("mentioned","count"), c=("mentioned","sum"))
                      .assign(rate=lambda x: x.c/x.t*100).reset_index())
                fig4 = px.line(dr, x="run_date", y="rate", markers=True,
                               labels={"rate":"Mention %","run_date":""})
                fig4.update_traces(line_color=GREEN, line_width=2,
                                   fill="tozeroy", fillcolor="rgba(162,206,55,0.08)")
                fig4.update_layout(height=190, **PLOTLY)
                st.plotly_chart(fig4, use_container_width=True)


# ==============================================================================
# AI CITATION MONITOR
# ==============================================================================
elif page == "citations":
    st.markdown(
        '<div class="page-header">'
        '<div class="page-title">AI Citation Monitor</div>'
        '<div class="page-sub">Select any query to see the full AI response and cited sources</div>'
        '</div>', unsafe_allow_html=True
    )

    # ── Run status bar ────────────────────────────────────────────────────────
    _today_count  = _today_probe_count()
    _run_info     = _probe_run_info()
    _n_sources    = 1 + bool(_os.getenv("OPENAI_API_KEY")) + bool(_os.getenv("ANTHROPIC_API_KEY"))
    _expected     = (len(ACTIVE_QUERIES) or 120) * _n_sources
    _pct          = min(int(_today_count / _expected * 100), 100)
    _still_running = _today_count < _expected

    hdr_col, btn_col, run_col = st.columns([5, 1, 1.4])
    with btn_col:
        if st.button("↻ Refresh", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
    with run_col:
        if st.button("▶ Run Probe Now", use_container_width=True):
            import subprocess, sys
            with st.spinner("Running probe bot… this takes 5–8 minutes"):
                subprocess.run(
                    [sys.executable, "pipeline/probe_bot.py"],
                    cwd="/app"
                )
            st.cache_data.clear()
            st.rerun()

    with hdr_col:
        if _run_info:
            _rd       = _run_info["run_date"]
            _uq       = _run_info["unique_queries"]
            _src      = _run_info["sources"]
            _ct       = _run_info["cited"]
            _fetched  = _run_info["last_fetched"]
            # Format the fetched_at timestamp nicely
            try:
                _ft = datetime.fromisoformat(_fetched).strftime("%b %d, %Y at %-I:%M %p UTC")
            except Exception:
                try:
                    _ft = datetime.fromisoformat(_fetched).strftime("%b %d, %Y at %I:%M %p UTC")
                except Exception:
                    _ft = _fetched

            if _still_running and _today_count > 0:
                _banner_bg, _banner_border, _banner_color = "#fef9c3", "#fde68a", "#713f12"
                _status_icon = "⏳"
                _status_text = f"<b>Probe bot running…</b> &nbsp; {_today_count} / {_expected} queries collected ({_pct}%) — refresh to update"
            else:
                _banner_bg, _banner_border, _banner_color = "#f0fdf4", "#bbf7d0", "#166534"
                _status_icon = "✅"
                _status_text = f"<b>Last run complete</b>"

            st.markdown(
                f'<div style="background:{_banner_bg}; border:1px solid {_banner_border}; '
                f'border-radius:8px; padding:10px 16px; font-size:0.82rem; '
                f'color:{_banner_color}; margin-bottom:8px; display:flex; gap:16px; flex-wrap:wrap; align-items:center;">'
                f'{_status_icon} &nbsp;{_status_text}'
                f'<span style="opacity:0.7;">|</span>'
                f'<span>🗓 <b>Run date:</b> {_rd}</span>'
                f'<span style="opacity:0.7;">|</span>'
                f'<span>🕐 <b>Last updated:</b> {_ft}</span>'
                f'<span style="opacity:0.7;">|</span>'
                f'<span>🔍 <b>Queries run:</b> {_uq}</span>'
                f'<span style="opacity:0.7;">|</span>'
                f'<span>🤖 <b>AI sources:</b> {_src}</span>'
                f'<span style="opacity:0.7;">|</span>'
                f'<span>📍 <b>Times cited:</b> {_ct}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        elif _today_count == 0:
            st.markdown(
                f'<div style="background:#fef3c7; border:1px solid #fcd34d; border-radius:8px; '
                f'padding:10px 16px; font-size:0.82rem; color:#92400e; margin-bottom:8px;">'
                f'⏳ <b>No probe results yet today.</b> &nbsp; '
                f'A run takes about 15 minutes after 7 a.m. ET on weekdays. '
                f'If this stays empty, check for a red warning below.'
                f'</div>',
                unsafe_allow_html=True,
            )

        # ChatGPT / Claude probe health — failures are otherwise only visible in server logs
        _ps_path = DB_PATH.parent / "probe_status.json"
        try:
            _ps = json.loads(_ps_path.read_text()).get("sources", {}) if _ps_path.exists() else {}
        except Exception:
            _ps = {}
        # ChatGPT and Claude are optional (off unless a key is added); Perplexity is expected
        for _src, _name, _key, _required in [("perplexity", "Perplexity", "PERPLEXITY_API_KEY", True),
                                             ("chatgpt", "ChatGPT", "OPENAI_API_KEY", False),
                                             ("claude", "Claude", "ANTHROPIC_API_KEY", False)]:
            _st = _ps.get(_src, {})
            if not _os.getenv(_key):
                if not _required:
                    continue
                _err = f"{_key} is not set in Railway."
            elif _st.get("failed") and not _st.get("ok"):
                _err = f"Every {_name} request failed on the last run: {_html.escape(_st.get('last_error', ''))}"
            else:
                continue
            st.markdown(
                f'<div style="background:#fef2f2; border:1px solid #fecaca; border-radius:8px; '
                f'padding:10px 16px; font-size:0.82rem; color:#991b1b; margin-bottom:8px;">'
                f'⚠️ <b>{_name} is not being checked.</b> &nbsp;{_err}</div>',
                unsafe_allow_html=True,
            )

    if probe_df.empty:
        st.stop()

    # ── Historic run log dropdown ─────────────────────────────────────────────
    _run_hist = load_run_history()
    if not _run_hist.empty:
        with st.expander(f"📋 Run History  ({len(_run_hist)} run{'s' if len(_run_hist)!=1 else ''} on record)"):
            hist_display = pd.DataFrame({
                "Run Date":     _run_hist["run_date"],
                "Queries":      _run_hist["queries"].astype(int),
                "AI Sources":   _run_hist["sources"].astype(int),
                "Times Cited":  _run_hist["cited"].astype(int),
                "Mention Rate": (_run_hist["mention_rate"].astype(float).round(1).astype(str) + "%"),
                "Started":      _run_hist["started_at"].apply(
                    lambda x: datetime.fromisoformat(x).strftime("%b %d %I:%M %p UTC") if x else ""),
                "Finished":     _run_hist["finished_at"].apply(
                    lambda x: datetime.fromisoformat(x).strftime("%b %d %I:%M %p UTC") if x else ""),
            })
            st.dataframe(
                hist_display,
                hide_index=True,
                use_container_width=True,
                column_config={
                    "Run Date":     st.column_config.TextColumn(width=100),
                    "Queries":      st.column_config.NumberColumn(width=80),
                    "AI Sources":   st.column_config.NumberColumn(width=90),
                    "Times Cited":  st.column_config.NumberColumn(width=100),
                    "Mention Rate": st.column_config.TextColumn(width=110),
                    "Started":      st.column_config.TextColumn(width=160),
                    "Finished":     st.column_config.TextColumn(width=160),
                },
            )

    # KPIs
    avg_sent   = probe_df["sentiment_score"].mean() if not probe_df.empty else 0.0
    sent_lbl   = _sent_label(avg_sent)
    sent_acc   = {"Positive":"#2e7d32","Neutral":MUTED,"Negative":RED}.get(sent_lbl, MUTED)

    # Sentiment as 0-100%  (-1..+1  →  0..100)
    import math
    _raw = avg_sent if (avg_sent is not None and not math.isnan(float(avg_sent))) else 0.0
    sent_pct = round((float(_raw) + 1.0) / 2.0 * 100.0, 1)

    c1,c2,c3,c4,c5 = st.columns(5)
    kpi(c1, f"{probe_rate:.1f}", "Mention Rate",    suffix="%")
    kpi(c2, f"{probe_cited}/{probe_df['query'].nunique()}", "Cited / Queries", accent=BLUE_LIGHT)

    with c3:
        gauge_color = sent_acc
        fig_g = go.Figure(go.Indicator(
            mode="gauge+number",
            value=sent_pct,
            number={"suffix": "%", "valueformat": ".1f",
                    "font": {"size": 24, "color": TEXT}},
            title={"text": "AVG SENTIMENT",
                   "font": {"size": 10, "color": MUTED}},
            gauge={
                "axis": {
                    "range": [0, 100],
                    "tickvals": [0, 35, 65, 100],
                    "ticktext": ["Neg", "", "", "Pos"],
                    "tickfont": {"size": 9, "color": MUTED},
                    "tickwidth": 1,
                    "tickcolor": GRAY_MID,
                },
                "bar":        {"color": gauge_color, "thickness": 0.3},
                "bgcolor":    WHITE,
                "borderwidth": 0,
                "steps": [
                    {"range": [0,  35],  "color": "#fecaca"},
                    {"range": [35, 65],  "color": "#fdf6e3"},
                    {"range": [65, 100], "color": "#bbf7d0"},
                ],
            },
        ))
        fig_g.update_layout(
            height=150,
            margin=dict(l=16, r=16, t=32, b=4),
            paper_bgcolor=WHITE,
            font=dict(family="Inter, Segoe UI, sans-serif", color=TEXT),
        )
        st.markdown(
            f'<div style="background:{WHITE}; border:1px solid {GRAY_MID}; '
            f'border-top:3px solid {gauge_color}; border-radius:10px; '
            f'padding:2px 0 0; overflow:hidden;">',
            unsafe_allow_html=True,
        )
        st.plotly_chart(fig_g, use_container_width=True,
                        config={"displayModeBar": False}, key="sent_gauge")
        st.markdown('</div>', unsafe_allow_html=True)

    kpi(c4, str(probe_df["run_date"].nunique()), "Probe Days (in range)", accent="#2e7d32")
    kpi(c5, str(probe_df["source"].nunique()), "AI Tools Probed", accent="#7b1fa2")

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Category toggle ───────────────────────────────────────────────────────
    toggle_col, filter_cols = st.columns([2, 4])

    with toggle_col:
        cat_filter = st.radio(
            "Category",
            ["All", "Local Drive", "Regional NC", "National"],
            horizontal=True,
            key="cat_toggle",
            label_visibility="collapsed",
        )

    # Source / Status / Search filters
    with filter_cols:
        fc1, fc2, fc3 = st.columns(3)
        with fc1:
            src_f = st.selectbox("AI Source", ["All"] + sorted(probe_df["source"].unique().tolist()),
                                 label_visibility="collapsed")
        with fc2:
            status_f = st.selectbox("Status", ["All", "Cited only", "Gaps only"],
                                    label_visibility="collapsed")
        with fc3:
            search_f = st.text_input("Search", placeholder="Filter queries...",
                                     label_visibility="collapsed")

    # All-time cumulative stats (not date-filtered — grows with every run)
    _alltime = load_all_time_probe_stats()
    _alltime_map = {} if _alltime.empty else {
        r["query"]: (int(r["all_cited"]), int(r["all_runs"]))
        for _, r in _alltime.iterrows()
    }

    # Apply pre-agg filters
    filt = probe_df.copy()
    cat_map = {"Local Drive": "local", "Regional NC": "regional", "National": "national"}
    if cat_filter != "All":
        filt = filt[filt["query"].apply(_query_cat) == cat_map[cat_filter]]
    if src_f != "All":
        filt = filt[filt["source"] == src_f]
    if search_f:
        filt = filt[filt["query"].str.contains(search_f, case=False, na=False)]

    # ── Aggregate: one row per unique query ──────────────────────────────────
    agg = filt.groupby("query").agg(
        cited_count  =("mentioned",       "sum"),
        total_runs   =("mentioned",       "count"),
        avg_sentiment=("sentiment_score", "mean"),
        latest_date  =("run_date",        "max"),
    ).reset_index()

    # Build a query -> best raw row lookup for the detail panel
    # Use most recent row but merge citations from all runs
    def _build_lookup_row(grp):
        best = grp.sort_values("run_date", ascending=False).iloc[0].copy()
        # Merge citations from all rows for this query
        all_cits = []
        for cits in grp["citations"]:
            if isinstance(cits, list): all_cits.extend(cits)
        best["citations"] = list(dict.fromkeys(all_cits))  # deduplicated
        # Prefer cited row's response if available
        cited_rows = grp[grp["mentioned"] == 1]
        if not cited_rows.empty:
            cr = cited_rows.sort_values("run_date", ascending=False).iloc[0]
            if _safe_text(cr.get("full_response")):
                best["full_response"] = cr["full_response"]
                best["brand_terms"]   = cr["brand_terms"]
        return best
    latest_lookup = {q: _build_lookup_row(grp) for q, grp in filt.groupby("query")}

    # Post-agg status filter
    if status_f == "Cited only":
        agg = agg[agg["cited_count"] > 0]
    elif status_f == "Gaps only":
        agg = agg[agg["cited_count"] == 0]

    agg = agg.sort_values(["cited_count","avg_sentiment"], ascending=[False,False]).reset_index(drop=True)

    cited_n  = int((agg["cited_count"] > 0).sum())
    total_n  = len(agg)
    st.markdown(
        f'<div style="font-size:0.75rem; color:{MUTED}; margin:8px 0 16px;">'
        f'{total_n} queries &nbsp;&middot;&nbsp; '
        f'<span style="color:#166534; font-weight:600;">{cited_n} cited</span> &nbsp;&middot;&nbsp; '
        f'{total_n - cited_n} gaps</div>',
        unsafe_allow_html=True
    )

    # ── Two-column layout: query list | detail panel ─────────────────────────
    list_col, detail_col = st.columns([1, 1])

    with list_col:
        if filt.empty:
            st.info("No queries match the current filters.")
            chosen_row = None
        else:
            # Destination abbreviation helper
            DEST_ABBR = {
                "Wilmington":         "WIL",
                "Wrightsville Beach": "WB",
                "Carolina Beach":     "CB",
                "Kure Beach":         "KB",
                "Figure Eight":       "F8",
                "Cape Fear Region":   "CF",
            }

            def _dest_str(d: dict) -> str:
                hits = [DEST_ABBR.get(k, k) for k, v in d.items() if v]
                return "  ".join(hits) if hits else "—"

            # Build aggregated display dataframe
            def _cited_str(query, cited_count):
                """Show all-time cited/runs if available, else fall back to date range."""
                if query in _alltime_map:
                    ac, ar = _alltime_map[query]
                    return f"{ac}/{ar}"
                return f"{int(cited_count)}/{int(agg.loc[agg['query']==query,'total_runs'].iloc[0])}"

            list_df = pd.DataFrame({
                "Status":       ["✅ Cited" if ((_alltime_map.get(q,(0,1))[0]) > 0) else "— Not cited"
                                 for q in agg["query"]],
                "Query":        agg["query"].tolist(),
                "Cited (all time)": [_cited_str(q, c) for q, c in zip(agg["query"], agg["cited_count"])],
                "Destinations": [_dest_str(latest_lookup[q].get("our_destinations", {}) if q in latest_lookup else {})
                                 for q in agg["query"]],
                "Sentiment":    [_sent_label(s) for s in agg["avg_sentiment"]],
                "Last Run":     agg["latest_date"].dt.strftime("%b %d").tolist(),
            })

            st.caption(f"{total_n} unique queries  |  click a row to see the latest AI response")

            event = st.dataframe(
                list_df,
                hide_index=True,
                use_container_width=True,
                height=520,
                on_select="rerun",
                selection_mode="single-row",
                column_config={
                    "Status":           st.column_config.TextColumn("Status",         width=100),
                    "Query":            st.column_config.TextColumn("Query",          width="large"),
                    "Cited (all time)": st.column_config.TextColumn("Cited (all time)", width=110),
                    "Destinations":     st.column_config.TextColumn("Destinations",   width=110),
                    "Sentiment":        st.column_config.TextColumn("Sentiment",      width=90),
                    "Last Run":         st.column_config.TextColumn("Last Run",       width=75),
                },
            )

            sel_rows = event.selection.rows
            if sel_rows:
                chosen_row = agg.iloc[sel_rows[0]]
            else:
                chosen_row = None

    with detail_col:
        if chosen_row is None:
            st.markdown(
                f'<div style="background:{WHITE}; border:1px solid {GRAY_MID}; '
                f'border-radius:12px; padding:60px 20px; text-align:center; color:{MUTED}; margin-top:30px;">'
                f'<div style="font-weight:600; font-size:0.9rem; color:{TEXT};">Select a query</div>'
                f'<div style="font-size:0.78rem; margin-top:6px;">Click any row in the table to see the full AI response and sources</div>'
                f'</div>',
                unsafe_allow_html=True
            )
        else:
            agg_row  = chosen_row
            raw_row  = latest_lookup.get(agg_row["query"], agg_row)
            cited    = int(agg_row.get("cited_count", 0)) > 0
            cited_ct = int(agg_row.get("cited_count", 0))
            total_ct = int(agg_row.get("total_runs", 1))
            src_lbl  = {"perplexity": "Perplexity", "claude": "Claude"}.get(raw_row.get("source"), "ChatGPT")
            def _safe_list(val):
                if val is None: return []
                if isinstance(val, list): return val
                if isinstance(val, str) and val.strip(): return json.loads(val)
                return []
            def _safe_dict(val):
                if val is None: return {}
                if isinstance(val, dict): return val
                if isinstance(val, str) and val.strip(): return json.loads(val)
                return {}
            all_urls  = _safe_list(raw_row.get("citations"))
            our_urls  = _safe_list(raw_row.get("cited_urls"))
            comp_hits = [k for k,v in _safe_dict(raw_row.get("competitors")).items() if v]
            resp_text, is_full = _resp(raw_row)
            brand_terms_row    = _safe_list(raw_row.get("brand_terms"))
            row = raw_row  # use raw row for remaining detail panel references
            resp_highlighted   = _highlight_brands(resp_text, brand_terms_row)
            s_col    = "#166534" if cited else "#6b7280"
            s_bg     = "#dcfce7" if cited else "#f3f4f6"
            cat_tag  = _query_cat(row["query"]).title()
            _raw_sent = agg_row.get("avg_sentiment") or raw_row.get("sentiment_score")
            sent_score = float(_raw_sent) if _raw_sent and str(_raw_sent).lower() not in ("nan","none","") else _sentiment(_safe_text(raw_row.get("full_response")) or _safe_text(raw_row.get("raw_snippet","")))
            sent_lbl_r = _sent_label(sent_score)
            sent_bg_r, sent_fg_r = _sent_color(sent_score)

            st.markdown(f"""
            <div style="background:{WHITE}; border:1px solid {GRAY_MID}; border-radius:12px;
                 padding:16px 18px; margin-bottom:12px;">
              <div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center; margin-bottom:10px;">
                <span style="background:{s_bg}; color:{s_col}; border-radius:999px;
                     padding:3px 12px; font-size:0.7rem; font-weight:700;">
                  {"Cited" if cited else "Not Cited"} &nbsp;{cited_ct}/{int(agg_row.get("total_runs", 0))}</span>
                <span style="background:{BLUE_PALE}; color:{BLUE2}; border-radius:999px;
                     padding:3px 12px; font-size:0.7rem; font-weight:700;">{src_lbl}</span>
                <span style="background:{sent_bg_r}; color:{sent_fg_r}; border-radius:999px;
                     padding:3px 12px; font-size:0.7rem; font-weight:700;">
                  {sent_lbl_r} ({sent_score:+.2f})</span>
                <span style="background:#f0fdf4; color:#166534; border-radius:999px;
                     padding:3px 12px; font-size:0.7rem; font-weight:700;">{cat_tag}</span>
                <span style="color:{MUTED}; font-size:0.7rem;">
                  Last run: {row.get('latest_date', row.get('run_date', '')).strftime('%b %d, %Y')}</span>
              </div>
              <div style="font-size:0.95rem; font-weight:700; color:{TEXT}; line-height:1.4;">
                {row['query']}</div>
            </div>
            """, unsafe_allow_html=True)

            # ── Sentiment quote ───────────────────────────────────────────────
            resp_plain = (_safe_text(row.get("full_response"))
                          or _safe_text(row.get("raw_snippet")) or "")
            quote = _html.escape(_extract_quote(resp_plain, sent_score))
            st.markdown(
                f'<div style="background:{sent_bg_r}; border:1.5px solid {sent_fg_r}40; '
                f'border-radius:8px; padding:14px 16px; margin-bottom:14px;">'
                f'<div style="font-size:0.65rem; font-weight:800; text-transform:uppercase; '
                f'letter-spacing:0.9px; color:{sent_fg_r}; margin-bottom:6px;">'
                f'{sent_lbl_r} &nbsp;({sent_score:+.2f})</div>'
                f'<div style="font-size:0.85rem; line-height:1.75; color:{TEXT}; font-style:italic;">'
                f'&ldquo;{quote}&rdquo;</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            # ── Full AI response with brand-term highlights ───────────────────
            resp_label = "Full AI Response" if is_full else "AI Response Preview"
            st.markdown(f"**{resp_label}**")
            if not is_full:
                st.caption("Only a 300-char preview is stored. Full responses are captured on the next probe run.")
            st.markdown(
                f'<div style="background:{GRAY_LIGHT}; border:1px solid {GRAY_MID}; '
                f'border-radius:8px; padding:14px; font-size:0.82rem; line-height:1.85; '
                f'color:{TEXT}; white-space:pre-wrap;">'
                f'{resp_highlighted}</div>',
                unsafe_allow_html=True,
            )

            st.markdown(f"**Sources Cited** ({len(all_urls)})")
            if all_urls:
                for u in all_urls:
                    is_ours = any(s in u.lower() for s in ["wilmingtonandbeaches","visitwilmington"])
                    prefix  = "Our page: " if is_ours else ""
                    color   = "#166534" if is_ours else BLUE
                    weight  = "700" if is_ours else "400"
                    st.markdown(
                        f'<a href="{u}" target="_blank" style="display:block; color:{color}; '
                        f'font-size:0.74rem; font-weight:{weight}; padding:4px 0; '
                        f'border-bottom:1px solid {GRAY_MID}; text-decoration:none; '
                        f'overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">'
                        f'{prefix}{u}</a>',
                        unsafe_allow_html=True
                    )
            else:
                st.caption("No sources captured for this response.")

            # Destination mentions
            dest_hits_row = _safe_dict(raw_row.get("our_destinations"))
            dest_mentioned = [k for k, v in dest_hits_row.items() if v]
            if dest_mentioned:
                DEST_COLORS = {
                    "Wilmington":         ("#e0f2f1", "#00695c"),
                    "Wrightsville Beach": ("#e3f2fd", "#1565c0"),
                    "Carolina Beach":     ("#f3e5f5", "#6a1b9a"),
                    "Kure Beach":         ("#fff8e1", "#e65100"),
                    "Figure Eight":       ("#fce4ec", "#880e4f"),
                    "Cape Fear Region":   ("#e8f5e9", "#2e7d32"),
                }
                st.markdown("**Our Destinations Mentioned**")
                dest_badges = " ".join(
                    f'<span style="background:{DEST_COLORS.get(d,("#f5f5f5","#333"))[0]}; '
                    f'color:{DEST_COLORS.get(d,("#f5f5f5","#333"))[1]}; '
                    f'border-radius:999px; padding:3px 11px; font-size:0.7rem; '
                    f'font-weight:700; margin:2px; display:inline-block;">{d}</span>'
                    for d in dest_mentioned
                )
                st.markdown(dest_badges, unsafe_allow_html=True)

            if comp_hits:
                st.markdown("**Competitors mentioned**")
                badges = " ".join(
                    f'<span style="background:#fff8e1; color:#856404; border-radius:999px; '
                    f'padding:3px 10px; font-size:0.7rem; font-weight:700; '
                    f'margin:2px; display:inline-block;">{c}</span>'
                    for c in comp_hits
                )
                st.markdown(badges, unsafe_allow_html=True)

    # ── Destination + Competitor + Gap charts ────────────────────────────────
    col_dest, col_comp, col_gap = st.columns(3)

    with col_dest:
        with st.container(border=True):
            card_title('Our Destinations Mentioned')
            dest_counts = {d: {"c": 0, "t": 0} for d in OUR_DESTINATIONS}
            for _, row in probe_df.iterrows():
                dmap = row.get("our_destinations") or {}
                for d in OUR_DESTINATIONS:
                    dest_counts[d]["t"] += 1
                    if dmap.get(d):
                        dest_counts[d]["c"] += 1
            dest_rows = [{"Destination": d,
                          "Rate": round(v["c"] / max(v["t"], 1) * 100, 1)}
                         for d, v in dest_counts.items()
                         if v["c"] > 0]
            dest_rows.sort(key=lambda x: x["Rate"])
            if dest_rows:
                ddf = pd.DataFrame(dest_rows)
                DEST_BAR_COLORS = {
                    "Wilmington":         BLUE,
                    "Wrightsville Beach": "#1565c0",
                    "Carolina Beach":     "#6a1b9a",
                    "Kure Beach":         "#e65100",
                    "Figure Eight":       "#880e4f",
                    "Cape Fear Region":   GREEN,
                }
                fig_d = px.bar(ddf, x="Rate", y="Destination", orientation="h",
                               labels={"Rate": "Mention Rate (%)"})
                fig_d.update_traces(
                    marker_color=[DEST_BAR_COLORS.get(d, BLUE) for d in ddf["Destination"]]
                )
                fig_d.update_layout(height=280, **PLOTLY)
                st.plotly_chart(fig_d, use_container_width=True)
            else:
                st.caption("No destination mentions detected yet.")

    with col_comp:
        with st.container(border=True):
            card_title('Competitor Mention Rate')
            comp_counts = {}
            for _, row in probe_df.iterrows():
                for comp, hit in row["competitors"].items():
                    comp_counts.setdefault(comp, {"c":0,"t":0})
                    comp_counts[comp]["t"] += 1
                    if hit: comp_counts[comp]["c"] += 1
            comp_rows = [{"Destination":"Wilmington & Beaches","Rate":round(probe_rate,1),"ours":True}]
            for comp, v in comp_counts.items():
                comp_rows.append({"Destination":comp,"Rate":round(v["c"]/max(v["t"],1)*100,1),"ours":False})
            cdf = pd.DataFrame(comp_rows).sort_values("Rate", ascending=True)
            fig_c = px.bar(cdf, x="Rate", y="Destination", orientation="h",
                           labels={"Rate":"Mention Rate (%)"})
            fig_c.update_traces(marker_color=[BLUE if r else GRAY_MID for r in cdf["ours"]])
            fig_c.update_layout(height=300, **PLOTLY)
            st.plotly_chart(fig_c, use_container_width=True)

    with col_gap:
        with st.container(border=True):
            card_title('Gap Analysis — click a row for content ideas')

            # Build gap table ranked by opportunity
            gap_raw = (probe_df[probe_df["mentioned"]==0]
                       .groupby("query").size().reset_index(name="missed"))
            total_runs = (probe_df.groupby("query").size().reset_index(name="total"))
            gap_raw = gap_raw.merge(total_runs, on="query", how="left")
            gap_raw["category"]  = gap_raw["query"].apply(_query_cat)
            cat_w = {"local": 1.3, "regional": 1.1, "national": 0.9}
            gap_raw["opp_score"] = (
                gap_raw["missed"] / gap_raw["total"].clip(lower=1) * 100
                * gap_raw["category"].map(cat_w).fillna(1.0)
            ).round(0).astype(int)
            gap_raw = gap_raw.sort_values("opp_score", ascending=False).head(16).reset_index(drop=True)
            gap_raw["rank"] = [f"#{i+1}" for i in range(len(gap_raw))]

            if gap_raw.empty:
                st.success("Cited in every tracked query!")
                gap_sel = None
            else:
                gap_display = pd.DataFrame({
                    "Rank":       gap_raw["rank"],
                    "Query":      gap_raw["query"],
                    "Category":   gap_raw["category"].str.title(),
                    "Missed":     gap_raw["missed"],
                    "Opportunity":gap_raw["opp_score"].astype(str) + "%",
                })
                gap_evt = st.dataframe(
                    gap_display,
                    hide_index=True,
                    use_container_width=True,
                    height=360,
                    on_select="rerun",
                    selection_mode="single-row",
                    key="gap_table",
                    column_config={
                        "Rank":        st.column_config.TextColumn(width=55),
                        "Query":       st.column_config.TextColumn(width="large"),
                        "Category":    st.column_config.TextColumn(width=80),
                        "Missed":      st.column_config.NumberColumn(width=65),
                        "Opportunity": st.column_config.TextColumn(width=90),
                    },
                )
                sel = gap_evt.selection.rows
                gap_sel = gap_raw.iloc[sel[0]] if sel else None


    # ── Content suggestion panel (full width, below both charts) ─────────────
    if gap_sel is not None:
        blurb, todos = _content_suggestion(gap_sel["query"])
        cat_r    = gap_sel["category"]
        cat_bg   = {"local":"#e0f2f1","regional":"#e8f5e9","national":"#e3f2fd"}.get(cat_r,"#f5f5f5")
        cat_fg   = {"local":"#00695c","regional":"#2e7d32","national":"#1565c0"}.get(cat_r,"#555")
        opp_r    = int(gap_sel["opp_score"])

        _todo_item = '<div style="display:flex;align-items:flex-start;gap:10px;padding:7px 0;border-bottom:1px solid {gm};"><span style="width:16px;height:16px;border:2px solid {bl};border-radius:3px;flex-shrink:0;margin-top:2px;display:inline-block;"></span><span style="font-size:0.82rem;color:{tx};line-height:1.5;">{td}</span></div>'
        _todos_html = "".join(_todo_item.format(gm=GRAY_MID, bl=BLUE, tx=TEXT, td=todo) for todo in todos)

        st.markdown(f"""
        <div style="background:{WHITE}; border:1px solid {GRAY_MID}; border-left:4px solid {BLUE};
             border-radius:12px; padding:20px 24px; margin-top:6px;">
          <div style="display:flex; align-items:center; gap:10px; margin-bottom:12px; flex-wrap:wrap;">
            <span style="font-size:0.8rem; font-weight:800; color:{TEXT};">Content Opportunity</span>
            <span style="background:{cat_bg}; color:{cat_fg}; border-radius:999px;
                 padding:3px 10px; font-size:0.68rem; font-weight:700;">{cat_r.title()}</span>
            <span style="background:{BLUE_PALE}; color:{BLUE2}; border-radius:999px;
                 padding:3px 10px; font-size:0.68rem; font-weight:700;">
              Opportunity score: {opp_r}%</span>
            <span style="font-size:0.8rem; color:{MUTED}; font-style:italic;">
              &ldquo;{gap_sel['query']}&rdquo;</span>
          </div>
          <div style="font-size:0.83rem; line-height:1.75; color:{TEXT}; margin-bottom:16px;">
            {blurb}</div>
          <div style="font-size:0.72rem; font-weight:800; text-transform:uppercase;
               letter-spacing:0.9px; color:{MUTED}; margin-bottom:10px;">Action Items</div>
          {_todos_html}
        </div>
        """, unsafe_allow_html=True)

    # ── Top Websites Citing Our Destinations ─────────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    with st.container(border=True):
        card_title('Top Websites Mentioning Our Destinations')

        from urllib.parse import urlparse
        domain_data = {}
        for _, row in probe_df.iterrows():
            cits = row.get("citations", [])
            if not isinstance(cits, list): continue
            dests = row.get("our_destinations", {})
            if not isinstance(dests, dict): continue
            dest_list = [k for k, v in dests.items() if v]
            for url in cits:
                try:
                    domain = urlparse(url).netloc.replace("www.", "")
                    if not domain: continue
                    if domain not in domain_data:
                        domain_data[domain] = {"appearances": 0, "destinations": set(), "queries": set(), "urls": []}
                    domain_data[domain]["appearances"] += 1
                    domain_data[domain]["destinations"].update(dest_list)
                    domain_data[domain]["queries"].add(row.get("query",""))
                    if url not in domain_data[domain]["urls"]:
                        domain_data[domain]["urls"].append(url)
                except Exception:
                    continue

        if domain_data:
            src_rows = [
                {
                    "Domain":       d,
                    "Appearances":  v["appearances"],
                    "Destinations": ", ".join(sorted(v["destinations"])) or "—",
                    "Queries":      len(v["queries"]),
                    "Sample URL":   v["urls"][0] if v["urls"] else "",
                }
                for d, v in domain_data.items()
            ]
            src_df = pd.DataFrame(src_rows).sort_values("Appearances", ascending=False).reset_index(drop=True)
            st.dataframe(
                src_df,
                hide_index=True,
                use_container_width=True,
                height=400,
                column_config={
                    "Domain":       st.column_config.TextColumn("Domain",        width="medium"),
                    "Appearances":  st.column_config.NumberColumn("Appearances", width=110),
                    "Destinations": st.column_config.TextColumn("Destinations",  width="large"),
                    "Queries":      st.column_config.NumberColumn("Queries",     width=90),
                    "Sample URL":   st.column_config.LinkColumn("Sample URL",    width="large"),
                },
            )
        else:
            st.caption("No citation data yet — citations populate after probe runs.")


# ==============================================================================
# TRAFFIC TRENDS
# ==============================================================================
elif page == "traffic":
    st.markdown(
        '<div class="page-header">'
        '<div class="page-title">Traffic Trends</div>'
        f'<div class="page-sub">AI-referred sessions from GA4 &mdash; {start_d.strftime("%b %d")} to {end_d.strftime("%b %d, %Y")}</div>'
        '</div>', unsafe_allow_html=True
    )
    # ── GA4 diagnostics ───────────────────────────────────────────────────────
    _ga4_status_path = DB_PATH.parent / "ga4_status.json"
    with st.expander("🔧 GA4 Sync Diagnostics", expanded=True):
        st.markdown(f"**DB path:** `{DB_PATH}`  \n**DB exists (SQLite):** `{DB_PATH.exists()}`")
        st.markdown(f"**db.py loaded:** `{_HAS_DB}`  \n**IS_POSTGRES:** `{IS_POSTGRES if _HAS_DB else 'N/A'}`")
        st.markdown(f"**DATABASE_URL set:** `{bool(_os.getenv('DATABASE_URL'))}`")
        st.markdown(f"**GA4_OAUTH_TOKEN_B64 set:** `{bool(_os.getenv('GA4_OAUTH_TOKEN_B64'))}`")
        st.markdown(f"**GA4_CREDENTIALS_B64 set:** `{bool(_os.getenv('GA4_CREDENTIALS_B64'))}`")
        st.markdown(f"**GA4_PROPERTY_ID:** `{_os.getenv('GA4_PROPERTY_ID','not set')}`")
        # Live row count + sample dates from DB
        try:
            _eng = get_engine()
            with _eng.connect() as _c:
                _tc = pd.read_sql(_sa_text("SELECT COUNT(*) AS n FROM ai_traffic"), _c).iloc[0]["n"]
                _sc = pd.read_sql(_sa_text("SELECT COUNT(*) AS n FROM daily_summary"), _c).iloc[0]["n"]
                _dates = pd.read_sql(_sa_text("SELECT DISTINCT date FROM ai_traffic ORDER BY date DESC LIMIT 5"), _c)
            st.success(f"✅ DB readable — ai_traffic: **{int(_tc):,} rows**, daily_summary: **{int(_sc):,} rows**")
            st.markdown(f"**Sample dates in ai_traffic:** `{list(_dates['date'])}`")
            st.markdown(f"**Dashboard querying:** `{traffic_start}` → `{traffic_end}`")
        except Exception as _db_ex:
            st.error(f"❌ DB read failed: `{_db_ex}`")
        if st.session_state.get("_traffic_err"):
            st.error(f"❌ load_traffic error: `{st.session_state['_traffic_err']}`")
        st.markdown(f"**ga4_status.json exists:** `{_ga4_status_path.exists()}`")
        if _ga4_status_path.exists():
            st.json(json.loads(_ga4_status_path.read_text()))
        else:
            st.warning("ga4_status.json not found — ga4_client.py has not run or crashed on import.")

        if st.button("▶ Run GA4 Sync Now"):
            import subprocess, sys
            with st.spinner("Running GA4 sync…"):
                result = subprocess.run(
                    [sys.executable, "pipeline/ga4_client.py"],
                    capture_output=True, text=True, cwd="/app"
                )
                st.code(result.stdout or "(no stdout)")
                if result.stderr:
                    st.code(result.stderr, language="")
                st.cache_data.clear()
                st.rerun()

    if df.empty:
        st.stop()

    c1,c2,c3,c4 = st.columns(4)
    kpi(c1, f"{total_ai:,}", "AI Sessions", delta=growth)
    kpi(c2, f"{avg_share:.1f}", "AI Share", suffix="%", accent=BLUE_LIGHT)
    kpi(c3, f"{eng_rate:.1f}", "Engaged Rate", suffix="%", accent="#2e7d32")
    kpi(c4, str(n_sources), "Active Sources", accent="#7b1fa2")
    st.markdown("<br>", unsafe_allow_html=True)

    with st.container(border=True):
        card_title('Sessions by AI Source Over Time')
        fig = px.area(
            df.groupby(["date","source_name"])["sessions"].sum().reset_index(),
            x="date", y="sessions", color="source_name",
            color_discrete_sequence=[BLUE, BLUE_LIGHT, GREEN, "#f97316", "#9c27b0"],
            labels={"sessions":"Sessions","date":"","source_name":"Source"}
        )
        fig.update_layout(height=300, hovermode="x unified", legend_title="", **PLOTLY)
        st.plotly_chart(fig, use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            card_title('Share by AI Tool')
            fig2 = px.pie(src, values="sessions", names="source_name", hole=0.55,
                          color_discrete_sequence=[BLUE, BLUE_LIGHT, GREEN, "#f97316", "#9c27b0"])
            fig2.update_layout(height=260, **PLOTLY)
            st.plotly_chart(fig2, use_container_width=True)
    with c2:
        with st.container(border=True):
            card_title('AI Traffic Share Trend')
            if not summary.empty:
                fig3 = px.line(summary, x="date", y="ai_share_pct", markers=True,
                               labels={"ai_share_pct":"Share (%)","date":""})
                fig3.update_traces(line_color=BLUE, line_width=2,
                                   fill="tozeroy", fillcolor="rgba(5,118,166,0.07)")
                fig3.update_layout(height=260, **PLOTLY)
                st.plotly_chart(fig3, use_container_width=True)

    with st.container(border=True):
        card_title('Source Performance Table')
        disp = src.copy()
        disp["eng_rate"]  = disp["eng_rate"].round(1).astype(str) + "%"
        disp["conv_rate"] = disp["conv_rate"].round(1).astype(str) + "%"
        disp["share"]     = disp["share"].round(1).astype(str) + "%"
        st.dataframe(
            disp.rename(columns={
                "source_name":"AI Tool","sessions":"Sessions","share":"Share",
                "conversions":"Conversions","engaged":"Engaged",
                "eng_rate":"Engaged Rate","conv_rate":"Conv Rate"
            })[["AI Tool","Sessions","Share","Engaged","Engaged Rate","Conversions","Conv Rate"]],
            hide_index=True, use_container_width=True
        )


# ==============================================================================
# GEOGRAPHY
# ==============================================================================
elif page == "geo":
    st.markdown(
        '<div class="page-header">'
        '<div class="page-title">Geography</div>'
        '<div class="page-sub">Where AI-referred visitors originate</div>'
        '</div>', unsafe_allow_html=True
    )
    if df.empty:
        st.info("No traffic data.")
        st.stop()

    with st.container(border=True):
        geo = df.groupby("country")["sessions"].sum().reset_index()
        fig_map = px.choropleth(
            geo, locations="country", locationmode="country names",
            color="sessions", hover_name="country",
            color_continuous_scale=[[0, BLUE_PALE], [1, NAVY]],
            title="Visitors by Country"
        )
        fig_map.update_layout(
            height=380,
            geo=dict(showframe=False, bgcolor="rgba(0,0,0,0)",
                     showcoastlines=True, coastlinecolor=GRAY_MID),
            **PLOTLY
        )
        st.plotly_chart(fig_map, use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            card_title('Top US States')
            us = df[df["country"]=="United States"]
            if not us.empty:
                r = us.groupby("region")["sessions"].sum().reset_index().sort_values("sessions",ascending=False).head(14)
                fig_r = px.bar(r, x="sessions", y="region", orientation="h",
                               color="sessions", color_continuous_scale=[[0,BLUE_PALE],[1,BLUE]])
                fig_r.update_layout(height=360, yaxis={"categoryorder":"total ascending"}, **PLOTLY)
                st.plotly_chart(fig_r, use_container_width=True)
    with c2:
        with st.container(border=True):
            card_title('Top Cities')
            cities = df.groupby("city")["sessions"].sum().reset_index().sort_values("sessions",ascending=False).head(14)
            fig_c = px.bar(cities, x="sessions", y="city", orientation="h",
                           color="sessions", color_continuous_scale=[[0,"#f0fdf4"],[1,GREEN]])
            fig_c.update_layout(height=360, yaxis={"categoryorder":"total ascending"}, **PLOTLY)
            st.plotly_chart(fig_c, use_container_width=True)


# ==============================================================================
# LANDING PAGES
# ==============================================================================
elif page == "lp":
    st.markdown(
        '<div class="page-header">'
        '<div class="page-title">Landing Pages</div>'
        '<div class="page-sub">Pages AI tools are sending visitors to</div>'
        '</div>', unsafe_allow_html=True
    )
    if df.empty:
        st.info("No traffic data.")
        st.stop()

    pages_data = (df.groupby("landing_page")
                    .agg(sessions=("sessions","sum"), conversions=("conversions","sum"),
                         engaged=("engaged_sessions","sum"))
                    .reset_index().sort_values("sessions",ascending=False).head(30))
    pages_data["conv_rate"]    = (pages_data["conversions"]/pages_data["sessions"]*100).round(1)
    pages_data["engaged_rate"] = (pages_data["engaged"]/pages_data["sessions"]*100).round(1)

    with st.container(border=True):
        fig_p = px.bar(
            pages_data.head(15), x="sessions", y="landing_page", orientation="h",
            color="engaged_rate",
            color_continuous_scale=[[0,BLUE_PALE],[0.5,BLUE],[1,GREEN]],
            title="Top Landing Pages  (colored by engagement rate)",
            labels={"landing_page":"","sessions":"Sessions","engaged_rate":"Engaged %"}
        )
        fig_p.update_layout(height=480, yaxis={"categoryorder":"total ascending"}, **PLOTLY)
        st.plotly_chart(fig_p, use_container_width=True)

    with st.container(border=True):
        card_title('All Pages')
        st.dataframe(
            pages_data.rename(columns={
                "landing_page":"Page","sessions":"Sessions",
                "conversions":"Conversions","conv_rate":"Conv %",
                "engaged":"Engaged","engaged_rate":"Engaged %"
            }),
            hide_index=True, use_container_width=True
        )


# ==============================================================================
# QUERY MANAGER
# ==============================================================================
elif page == "queries":
    st.markdown(
        '<div class="page-header">'
        '<div class="page-title">Query Manager</div>'
        '<div class="page-sub">Add custom queries to the daily probe run</div>'
        '</div>', unsafe_allow_html=True
    )

    # ── Add new query ─────────────────────────────────────────────────────────
    with st.container(border=True):
        card_title('Add Custom Query')
        with st.form("add_query_form", clear_on_submit=True):
            new_q = st.text_input(
                "Query text",
                placeholder='e.g. "best beach wedding venues in North Carolina"',
                help="Enter the exact question you want AI tools to be probed with."
            )
            new_cat = st.selectbox(
                "Category",
                ["local", "regional", "national"],
                index=2,
                help="local = drive-market queries  ·  regional = NC/state-level  ·  national = East Coast / US-wide"
            )
            submitted = st.form_submit_button("➕ Add Query", use_container_width=True)
            if submitted:
                q = new_q.strip()
                if not q:
                    st.warning("Please enter a query.")
                else:
                    try:
                        _cq_write(
                            f"INSERT INTO custom_queries (query, category, active, created_at) VALUES ({PH},{PH},1,{PH})",
                            (q, new_cat, datetime.utcnow().isoformat())
                        )
                        st.success(f"✅ Added: *{q}*  ·  category: **{new_cat}** — will run on next probe.")
                    except Exception as _ins_e:
                        if "unique" in str(_ins_e).lower() or "duplicate" in str(_ins_e).lower():
                            st.warning("That query already exists.")
                        else:
                            st.error(f"Error saving query: {_ins_e}")

    # ── Custom queries table ──────────────────────────────────────────────────
    cq_df = load_custom_queries_df()
    with st.container(border=True):
        card_title('Your Custom Queries')
        CAT_COLORS = {"local": "#0576a6", "regional": "#2e7d32", "national": "#7b1fa2"}

        if cq_df.empty:
            st.info("No custom queries yet — add one above and it will be included in every future probe run.")
        else:
            for _, row in cq_df.iterrows():
                col_q, col_cat, col_tog, col_del = st.columns([6, 1.2, 1, 0.8])
                status_icon = "🟢" if row["active"] else "⚪"
                col_q.markdown(f"{status_icon} {row['query']}")
                cat_color = CAT_COLORS.get(row["category"], MUTED)
                col_cat.markdown(
                    f'<span style="background:{cat_color}18;color:{cat_color};padding:2px 8px;'
                    f'border-radius:10px;font-size:0.78rem;font-weight:600;">{row["category"]}</span>',
                    unsafe_allow_html=True
                )
                tog_label = "Pause" if row["active"] else "Resume"
                if col_tog.button(tog_label, key=f"tog_{row['id']}"):
                    _cq_write(
                        f"UPDATE custom_queries SET active = {PH} WHERE id = {PH}",
                        (0 if row["active"] else 1, int(row["id"]))
                    )
                    st.rerun()
                if col_del.button("🗑", key=f"del_{row['id']}", help="Delete permanently"):
                    _cq_write(f"DELETE FROM custom_queries WHERE id = {PH}", (int(row["id"]),))
                    st.rerun()


    # ── Built-in queries reference ────────────────────────────────────────────
    with st.expander(f"📋 Built-in queries ({len(ACTIVE_QUERIES)} total — read-only)", expanded=False):
        for q in ACTIVE_QUERIES:
            cat = QUERY_CATEGORIES.get(q, "national")
            color = CAT_COLORS.get(cat, MUTED)
            st.markdown(
                f'<span style="background:{color}18;color:{color};padding:1px 7px;border-radius:8px;'
                f'font-size:0.75rem;font-weight:600;margin-right:6px;">{cat}</span>{q}',
                unsafe_allow_html=True
            )



# ==============================================================================
# ABOUT
# ==============================================================================
elif page == "about":
    st.markdown(
        '<div class="page-header">'
        '<div class="page-title">About destn.ai</div>'
        '<div class="page-sub">What this dashboard measures, how it works, and how the results are kept fair</div>'
        '</div>', unsafe_allow_html=True
    )

    with st.container(border=True):
        card_title("What it does")
        st.markdown(
            "destn.ai shows how visible Wilmington and Beaches is inside AI assistants such as "
            "ChatGPT and Perplexity. It answers two questions:\n\n"
            "- **Do AI assistants recommend us?** Every weekday, the tool asks AI assistants "
            f"{len(ACTIVE_QUERIES) or 120} travel questions and records whether our destinations are mentioned, which "
            "competitors are mentioned, and which websites the AI cites.\n"
            "- **Do AI assistants send us visitors?** Google Analytics 4 data shows how many people "
            "arrive on wilmingtonandbeaches.com from an AI tool, which pages they land on, where they "
            "are from, and whether they engage and convert."
        )

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            card_title("How it helps")
            st.markdown(
                "- **Track AI visibility over time** the way you track search rankings.\n"
                "- **Benchmark against competitors** like Myrtle Beach, the Outer Banks and 30A.\n"
                "- **Find content gaps.** The Gap Analysis lists questions where AI leaves us out, "
                "with specific content to create for each.\n"
                "- **Find PR and partnership targets.** See which websites AI tools trust and cite "
                "when they recommend our destinations.\n"
                "- **Measure results.** See whether AI-referred visitors engage and convert, and "
                "which pages AI is sending them to."
            )
    with c2:
        with st.container(border=True):
            card_title("How the AI monitoring works")
            st.markdown(
                "- **Schedule:** runs automatically every weekday morning, plus on demand with "
                "*Run Probe Now*.\n"
                "- **Questions:** 60 everyday discovery questions plus 60 seasonal and event "
                "questions, split evenly across drive markets (Charlotte, Raleigh and others), "
                "North Carolina and national East Coast travelers. Staff can add their own on the "
                "Queries tab.\n"
                "- **AI tools:** Perplexity and ChatGPT, both with live web search turned on, the "
                "way travelers use them.\n"
                "- **What is recorded:** the full answer, whether we're mentioned, competitor "
                "mentions, cited websites and the date."
            )

    with st.container(border=True):
        card_title("How to use it")
        st.markdown(
            "Start with the question you need answered, then go to the tab listed. Set the "
            "**Date range** (top right) to 30 days for a monthly check, or 60 to 90 days to see "
            "real trends."
        )
        u1, u2 = st.columns(2)
        with u1:
            st.markdown(
                "**1. Are we gaining or losing ground in AI?**  \n"
                "*Overview tab.* Look at the AI Mention Rate Trend and AI Traffic Share Trend over "
                "60 to 90 days. Judge the direction of the line, not single days; a move of a few "
                "points over a month is more meaningful than a one-day spike.\n\n"
                "**2. Which travel questions leave us out?**  \n"
                "*AI Citations tab.* Pick Local Drive, Regional NC or National, then set the status "
                "filter to *Gaps only*. Drive-market gaps are usually the easiest wins.\n\n"
                "**3. What content should we create?**  \n"
                "*AI Citations tab, Gap Analysis.* Click a gap to get a recommended page and action "
                "items. Hand the top two or three to the content team each month.\n\n"
                "**4. Who is AI recommending instead of us?**  \n"
                "*AI Citations tab.* Check Competitor Mention Rate, then click a gap question to read "
                "the full AI answer: which destinations it names and how it describes them."
            )
        with u2:
            st.markdown(
                "**5. Which websites shape what AI says?**  \n"
                "*AI Citations tab, Top Websites.* These are the sites AI cites when it recommends "
                "us. Treat them as PR, listing and partnership targets, and keep our information "
                "on them accurate.\n\n"
                "**6. Is AI traffic worth the effort?**  \n"
                "*Traffic Trends tab.* The Source Performance Table compares engagement and "
                "conversion rates by AI tool. Then use *Landing Pages* to see which pages AI sends "
                "people to, and make sure those pages are current and have a clear next step.\n\n"
                "**7. Did our new content work?**  \n"
                "*Queries tab.* When you publish a page aimed at a gap, add a matching question if "
                "one isn't already tracked. Check its cited rate on AI Citations after 2 to 4 weeks; "
                "AI tools take time to find new content.\n\n"
                "**8. What do we report to leadership?**  \n"
                "Quote rates over a period, not single days: AI mention rate, questions cited out of "
                "the total, AI sessions, engaged rate and conversions. Pair each with the date range "
                "and the limits listed at the bottom of this page."
            )
        st.markdown(
            "**A simple monthly routine (about 20 minutes):** "
            "check the Overview trends → review new gaps on AI Citations → pick content to create "
            "→ note new websites in Top Websites → check AI landing pages → record the headline "
            "numbers for your report."
        )

    with st.container(border=True):
        card_title("How the results are kept fair")
        st.markdown(
            "- **Neutral questions.** No question names Wilmington or our beaches, so a mention "
            "means the AI chose to recommend us on its own.\n"
            "- **Fresh, anonymous sessions.** Every question is sent through the AI companies' "
            "developer APIs as a brand-new conversation. There is no account history, memory or "
            "personalization, and asking the same question every day does not train the AI or "
            "change its future answers. Staff members' own ChatGPT or Google use has no effect.\n"
            "- **Not asked from Wilmington.** The questions run from a cloud server, not from our "
            "office or network, and no location is supplied to the AI, so answers are not tailored "
            "to someone searching from Wilmington.\n"
            "- **Repeated, not one-off.** The same questions are asked every weekday to more than "
            "one AI tool. The dashboard reports rates across hundreds of answers, which smooths out "
            "day-to-day randomness instead of relying on a single response.\n"
            "- **Strict matching.** A mention only counts when a destination name appears as whole "
            "words, so \"North Carolina beaches\" does not count as Carolina Beach and "
            "\"destination\" does not count as Destin."
        )

    c3, c4 = st.columns(2)
    with c3:
        with st.container(border=True):
            card_title("About AI errors (hallucinations)")
            st.markdown(
                "AI assistants sometimes state things that are wrong, such as an incorrect drive "
                "time or an attraction that has closed. The tool does not filter or correct these, "
                "because those answers are exactly what travelers see. Its job is to measure "
                "accurately what AI says about us.\n\n"
                "Every answer is saved in full. On the AI Citations tab, click any question to read "
                "the complete response and its sources and check how we are described."
            )
    with c4:
        with st.container(border=True):
            card_title("Limits to keep in mind")
            st.markdown(
                "- **Answers vary.** AI responses change from day to day, so read trends, not single days.\n"
                "- **No traveler location is simulated.** Someone actually searching from Charlotte "
                "may see a somewhat different answer.\n"
                "- **Perplexity answers are capped at about 350 words**, so a very long list could be "
                "cut off before it reaches us.\n"
                "- **A mention is not a ranking.** It means we appeared somewhere in the answer.\n"
                "- **AI traffic is undercounted.** GA4 only credits AI when the AI tool passes along "
                "its web address; many AI app visits show up as direct traffic.\n"
                "- **Tone scores are approximate.** They come from a simple word-based method.\n"
                "- **Matching changed on Oct 15, 2026.** Earlier results used looser matching that "
                "overcounted some mentions."
            )
