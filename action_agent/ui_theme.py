"""CitySignal visual identity for the approval interface: navy, yellow, charcoal.

Light and dark token sets share the same identity. Risk colours (red, amber,
green) are reserved for risk and outcome states; reviewer colours are pastel
identity colours and are never used for risk or status.
"""
from __future__ import annotations

LIGHT = {
    'bg': '#F3F5F9', 'surface': '#FFFFFF', 'surface2': '#EEF1F6', 'border': '#D8DEE8', 'text': '#1B1F27',
    'heading': '#0F2342', 'muted': '#525D6F', 'topbar': '#0F2342', 'accent': '#F2B705', 'link': '#1D4E9E',
    'sidebar': '#FFFFFF', 'navyBtn': '#13294B', 'navyBtnHover': '#0B1B33', 'inputBg': '#FFFFFF',
    'hBg': '#FBE4E4', 'hTx': '#A51C1C', 'mBg': '#FFF1CC', 'mTx': '#7A5000', 'lBg': '#E1F2E5', 'lTx': '#1D6430',
    'nBg': '#E3E9F4', 'nTx': '#13294B', 'dBg': '#ECEAF3', 'dTx': '#4A4560', 'hlBg': '#FFF8E1',
    'summaryBg': '#F7F9FD', 'summaryBorder': '#C9D4E8', 'navyBar': '#13294B', 'expBar': '#B9C4D8',
    'hSoft': '#FDF3F3', 'hBorder': '#F0C4C4',
}
DARK = {
    'bg': '#0B111C', 'surface': '#121A28', 'surface2': '#1A2436', 'border': '#2A3650', 'text': '#E6EAF2',
    'heading': '#F4F6FA', 'muted': '#A1ACBE', 'topbar': '#08132A', 'accent': '#F5C518', 'link': '#8DB0F0',
    'sidebar': '#0F1724', 'navyBtn': '#2E5AA8', 'navyBtnHover': '#3A69BC', 'inputBg': '#0F1724',
    'hBg': '#3B1619', 'hTx': '#FF9C9C', 'mBg': '#3A2D0B', 'mTx': '#F7C75A', 'lBg': '#0F2F1B', 'lTx': '#82D89D',
    'nBg': '#1D2C4B', 'nTx': '#B5CAF2', 'dBg': '#272436', 'dTx': '#C9C2E2', 'hlBg': '#2A2410',
    'summaryBg': '#141E31', 'summaryBorder': '#2E4166', 'navyBar': '#7FA3E6', 'expBar': '#3B4A66',
    'hSoft': '#241316', 'hBorder': '#5A2A2E',
}
THEMES = {'light': LIGHT, 'dark': DARK}
TEXT_SIZES = {'standard': 15, 'large': 16.5}


def tokens(theme):
    return THEMES.get(theme, LIGHT)


def css(theme='light', text_size='standard'):
    """Global stylesheet for the Streamlit app. Designed for 100% browser zoom. The application always uses the
    standard text size; `text_size` is kept for compatibility."""
    t = tokens(theme)
    base = TEXT_SIZES.get(text_size, 15)
    variables = '; '.join(f'--{k}: {v}' for k, v in t.items())
    return f"""<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap');
:root, .stApp {{ {variables}; }}
.stApp {{ background: var(--bg); color: var(--text); font-family: 'IBM Plex Sans', system-ui, sans-serif; font-size: {base}px; }}
.stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button {{ font-family: 'IBM Plex Sans', system-ui, sans-serif; }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stMainBlockContainer"], .block-container {{ max-width: 1440px; padding-top: 1.2rem; padding-bottom: 4rem; }}
[data-testid="stSidebar"] {{ background: var(--sidebar); border-right: 1px solid var(--border); }}
[data-testid="stSidebar"] * {{ color: var(--text); }}
.stApp h1, .stApp h2, .stApp h3, .stApp h4 {{ color: var(--heading); font-family: 'IBM Plex Sans', system-ui, sans-serif; letter-spacing: -0.01em; }}
.stApp h1 {{ font-size: 28px; }} .stApp h2 {{ font-size: 21px; }} .stApp h3 {{ font-size: 18px; }}
.stApp a {{ color: var(--link); }}
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {{ font-size: {base}px; line-height: 1.55; color: var(--text); }}
[data-testid="stWidgetLabel"] p, [data-testid="stWidgetLabel"] label {{ font-size: 14px; font-weight: 600; color: var(--heading); }}
[data-testid="stCaptionContainer"], .stCaption {{ color: var(--muted) !important; font-size: 13px; }}
.stTextInput input, .stTextArea textarea, .stDateInput input, .stNumberInput input {{ background: var(--inputBg); color: var(--text); border-color: var(--border); font-size: {base}px; }}
[data-baseweb="select"] > div, [data-baseweb="input"] {{ background: var(--inputBg); color: var(--text); border-color: var(--border); }}
[data-baseweb="select"] span, [data-baseweb="select"] div {{ color: var(--text); }}
[data-baseweb="popover"] ul, [data-baseweb="menu"] {{ background: var(--surface); }}
[data-baseweb="popover"] li {{ color: var(--text); }}
[data-baseweb="tag"] {{ background: var(--nBg) !important; color: var(--nTx) !important; }}
.stButton button, .stDownloadButton button, .stFormSubmitButton button {{ min-height: 44px; border-radius: 9px; font-weight: 600; font-size: 15px; border: 1px solid var(--border); background: var(--surface); color: var(--text); }}
.stButton button:hover, .stDownloadButton button:hover {{ border-color: var(--navyBtn); color: var(--heading); }}
.st-key-sign_out button, .st-key-sign_out button:hover {{ background: #173C77; border-color: #173C77; color: #FFFFFF; }}
.stButton button[kind="primary"], .stFormSubmitButton button[kind="primary"] {{ background: var(--navyBtn); border-color: var(--navyBtn); color: #FFFFFF; }}
.stButton button[kind="primary"]:hover {{ background: var(--navyBtnHover); color: #FFFFFF; }}
[data-testid="stExpander"] details {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; }}
[data-testid="stExpander"] summary p {{ font-weight: 600; color: var(--heading); }}
[data-testid="stAlert"] {{ border-radius: 10px; }}
.stRadio [role="radiogroup"] label, .stCheckbox label {{ color: var(--text); }}
/* navigation: compact sidebar sections */
.st-key-section [role="radiogroup"] {{ gap: 4px; }}
.st-key-section [role="radiogroup"] > label {{ margin: 0; padding: 10px 12px; border-radius: 10px; width: 100%; border: 1px solid transparent; }}
.st-key-section [role="radiogroup"] > label > div:first-child {{ display: none; }}
.st-key-section [role="radiogroup"] > label p {{ font-size: 15px; font-weight: 600; color: var(--text); }}
.st-key-section [role="radiogroup"] > label:hover {{ background: var(--surface2); }}
.st-key-section [role="radiogroup"] > label:has(input:checked) {{ background: var(--nBg); border-color: var(--border); box-shadow: inset 3px 0 0 var(--accent); }}
.st-key-section [role="radiogroup"] > label:has(input:checked) p {{ color: var(--nTx); }}
/* navigation: horizontal tabs inside Intelligence and Operations */
.st-key-intel_tab, .st-key-ops_tab {{ border-bottom: 2px solid var(--border); margin: 4px 0 18px; }}
.st-key-intel_tab [role="radiogroup"], .st-key-ops_tab [role="radiogroup"] {{ gap: 2px; flex-wrap: wrap; }}
.st-key-intel_tab [role="radiogroup"] > label, .st-key-ops_tab [role="radiogroup"] > label {{ margin: 0 0 -2px 0; padding: 11px 18px; border-bottom: 3px solid transparent; border-radius: 8px 8px 0 0; }}
.st-key-intel_tab [role="radiogroup"] > label > div:first-child, .st-key-ops_tab [role="radiogroup"] > label > div:first-child {{ display: none; }}
.st-key-intel_tab [role="radiogroup"] > label p, .st-key-ops_tab [role="radiogroup"] > label p {{ font-size: 15px; font-weight: 600; color: var(--muted); }}
.st-key-intel_tab [role="radiogroup"] > label:hover, .st-key-ops_tab [role="radiogroup"] > label:hover {{ background: var(--surface2); }}
.st-key-intel_tab [role="radiogroup"] > label:has(input:checked), .st-key-ops_tab [role="radiogroup"] > label:has(input:checked) {{ border-bottom-color: var(--accent); background: var(--surface); }}
.st-key-intel_tab [role="radiogroup"] > label:has(input:checked) p, .st-key-ops_tab [role="radiogroup"] > label:has(input:checked) p {{ color: var(--heading); }}
/* icon-only theme toggle */
.st-key-theme_light button, .st-key-theme_dark button {{ min-height: 40px; width: 40px; padding: 0; border-radius: 999px; font-size: 19px; line-height: 1; }}
.st-key-theme_light button[kind="secondary"], .st-key-theme_dark button[kind="secondary"] {{ background: var(--surface); color: var(--heading); border: 1px solid var(--border); }}
.st-key-theme_light button[kind="primary"], .st-key-theme_dark button[kind="primary"] {{ background: var(--accent); border-color: var(--accent); color: #13294B; }}
.st-key-theme_light button p, .st-key-theme_dark button p {{ font-size: 19px; }}
/* components */
.cs-topbar {{ background: var(--topbar); color: #FFFFFF; border-radius: 14px; padding: 14px 20px; display: flex; flex-wrap: wrap; align-items: center; gap: 14px; }}
.cs-mark {{ width: 40px; height: 40px; border-radius: 10px; background: var(--accent); color: #13294B; display: flex; align-items: center; justify-content: center; font-weight: 700; flex: none; }}
.cs-brand {{ font-weight: 700; font-size: 19px; line-height: 1.2; color: #FFFFFF; }}
.cs-brandsub {{ font-size: 13px; color: #C7D3EA; }}
.cs-sub {{ color: var(--muted); font-size: 14px; }}
.cs-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 20px 22px; margin-bottom: 14px; }}
.cs-summary {{ background: var(--summaryBg); border-color: var(--summaryBorder); }}
.cs-eyebrow {{ font-size: 13px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); margin-bottom: 6px; }}
.cs-kpis {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 14px; margin: 6px 0 18px; }}
.cs-kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px; display: flex; flex-direction: column; gap: 6px; min-height: 128px; box-sizing: border-box; }}
.cs-kpitop {{ display: flex; align-items: center; gap: 10px; }}
.cs-kicon {{ width: 36px; height: 36px; border-radius: 10px; display: flex; align-items: center; justify-content: center; flex: none; }}
.cs-klabel {{ font-size: 14px; font-weight: 600; color: var(--muted); line-height: 1.3; }}
.cs-kvalue {{ font-size: 34px; font-weight: 700; line-height: 1.1; color: var(--heading); }}
.cs-kctx {{ font-size: 13px; color: var(--muted); }}
.t-navy {{ background: var(--nBg); color: var(--nTx); }} .t-amber {{ background: var(--mBg); color: var(--mTx); }}
.t-red {{ background: var(--hBg); color: var(--hTx); }} .t-green {{ background: var(--lBg); color: var(--lTx); }}
.t-grey {{ background: var(--surface2); color: var(--muted); }}
.cs-badge {{ display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; font-size: 13px; font-weight: 600; white-space: nowrap; line-height: 1.5; }}
.cs-dot {{ width: 8px; height: 8px; border-radius: 999px; background: currentColor; flex: none; }}
.r-HIGH {{ background: var(--hBg); color: var(--hTx); }} .r-MEDIUM {{ background: var(--mBg); color: var(--mTx); }}
.r-LOW {{ background: var(--lBg); color: var(--lTx); }} .r-UNASSESSED {{ background: var(--surface2); color: var(--muted); }}
.s-wait {{ background: var(--surface2); color: var(--text); border: 1px solid var(--border); }}
.s-ok {{ background: var(--lBg); color: var(--lTx); }} .s-mod {{ background: var(--lBg); color: var(--lTx); border: 1px dashed var(--lTx); }}
.s-rej {{ background: transparent; color: var(--text); border: 1px solid var(--muted); }} .s-def {{ background: var(--dBg); color: var(--dTx); }}
.s-prog {{ background: var(--nBg); color: var(--nTx); }} .s-block {{ background: var(--hBg); color: var(--hTx); }}
.s-can {{ background: var(--surface2); color: var(--muted); text-decoration: line-through; }}
.s-neutral {{ background: var(--nBg); color: var(--nTx); }}
.cs-pri {{ font-family: 'IBM Plex Mono', ui-monospace, monospace; font-weight: 600; font-size: 13px; padding: 2px 8px; border-radius: 6px; border: 1px solid var(--border); color: var(--heading); white-space: nowrap; }}
.cs-mono {{ font-family: 'IBM Plex Mono', ui-monospace, monospace; font-size: 13px; color: var(--muted); }}
.cs-row {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
.cs-tablebox {{ overflow-x: auto; margin: 6px 0; }}
.cs-scroll {{ max-height: 560px; overflow-y: auto; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); padding: 0 8px; }}
.cs-scroll thead th {{ position: sticky; top: 0; background: var(--surface); z-index: 1; }}
table.cs-t {{ width: 100%; border-collapse: collapse; font-size: {base}px; }}
table.cs-t th {{ text-align: left; font-size: 13px; font-weight: 600; color: var(--muted); padding: 9px 12px; border-bottom: 1px solid var(--border); white-space: nowrap; background: transparent; }}
table.cs-t td {{ padding: 12px; border-bottom: 1px solid var(--border); vertical-align: top; color: var(--text); background: transparent; }}
table.cs-t.num td:not(:first-child), table.cs-t.num th:not(:first-child) {{ text-align: right; font-variant-numeric: tabular-nums; }}
table.cs-t tr.hl td {{ background: var(--hlBg); font-weight: 600; }}
table.cs-t tfoot td {{ font-weight: 600; border-bottom: 0; }}
.cs-atitle {{ font-weight: 600; color: var(--heading); line-height: 1.35; }}
.cs-ascope {{ font-size: 13px; color: var(--muted); margin-top: 2px; }}
.cs-avatar {{ width: 30px; height: 30px; border-radius: 999px; color: #1D2230; font-weight: 700; font-size: 12px; display: inline-flex; align-items: center; justify-content: center; flex: none; }}
.cs-avatar.sm {{ width: 24px; height: 24px; font-size: 10px; }}
.cs-person {{ display: inline-flex; align-items: center; gap: 8px; font-weight: 600; color: var(--heading); white-space: nowrap; }}
.cs-facts {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 12px 24px; margin: 8px 0 0; }}
.cs-facts dt {{ font-size: 13px; font-weight: 600; color: var(--muted); }}
.cs-facts dd {{ margin: 2px 0 0; color: var(--text); }}
.cs-tag {{ display: inline-flex; align-items: center; font-size: 12px; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; padding: 2px 8px; border-radius: 6px; margin-bottom: 6px; }}
.cs-tag.ok {{ background: var(--lBg); color: var(--lTx); }} .cs-tag.ai {{ background: var(--dBg); color: var(--dTx); }}
.cs-tag.int {{ background: var(--nBg); color: var(--nTx); }} .cs-tag.miss {{ background: var(--mBg); color: var(--mTx); }}
.cs-grid2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(270px, 1fr)); gap: 12px; }}
.cs-box {{ border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; background: var(--surface); }}
.cs-box.ai {{ border-style: dashed; }}
.cs-box ul {{ margin: 4px 0 0; padding-left: 20px; }}
.cs-why {{ font-size: 14px; padding: 10px 12px; border-radius: 8px; background: var(--surface2); color: var(--text); margin-top: 8px; }}
.cs-note {{ font-size: 14px; color: var(--muted); margin: 6px 0 0; }}
.cs-evmeta {{ display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 13px; color: var(--muted); margin: 4px 0 8px; }}
.cs-evmeta b {{ color: var(--text); font-weight: 600; }}
.cs-chart {{ display: flex; gap: 26px; align-items: flex-end; height: 170px; padding: 6px 4px 0; border-bottom: 1px solid var(--border); margin: 6px 0 8px; }}
.cs-grp {{ display: flex; flex-direction: column; align-items: center; gap: 6px; font-size: 13px; color: var(--muted); }}
.cs-bars {{ display: flex; gap: 6px; align-items: flex-end; height: 140px; }}
.cs-b {{ width: 28px; border-radius: 5px 5px 0 0; }} .cs-bo {{ background: var(--navyBar); }} .cs-be {{ background: var(--expBar); }}
.cs-sq {{ display: inline-block; width: 12px; height: 12px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }}
.cs-riskbar {{ display: flex; height: 14px; border-radius: 999px; overflow: hidden; background: var(--surface2); margin: 8px 0; }}
.cs-locked {{ border: 1px solid var(--hBorder); background: var(--hSoft); border-radius: 12px; padding: 16px 18px; margin-bottom: 12px; }}
.cs-confirm {{ border: 2px solid var(--accent); border-radius: 12px; padding: 16px 18px; background: var(--surface); margin: 8px 0; }}
.cs-compare {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }}
.cs-ver {{ border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }}
.cs-ver.final {{ border-color: var(--lTx); }}
ol.cs-tl {{ list-style: none; margin: 0; padding: 0; }}
ol.cs-tl li {{ display: grid; grid-template-columns: minmax(150px, 210px) 30px 1fr; gap: 12px; padding: 12px 0; border-bottom: 1px solid var(--border); }}
ol.cs-tl li:last-child {{ border-bottom: 0; }}
.cs-time {{ font-size: 13px; color: var(--muted); line-height: 1.4; }}
.cs-evline {{ display: flex; flex-wrap: wrap; gap: 6px 8px; align-items: center; }}
.cs-sys {{ background: var(--surface2); color: var(--muted); border: 1px solid var(--border); }}
@media (max-width: 720px) {{ ol.cs-tl li {{ grid-template-columns: 1fr; }} .cs-kvalue {{ font-size: 28px; }} }}
</style>"""
