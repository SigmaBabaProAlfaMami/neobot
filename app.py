from flask import Flask, render_template, request, jsonify
import requests
import statistics
import re
import os

app = Flask(__name__)

# ================= AYARLAR =================
TBA_API_KEY = "ZJH2sz1JOYUMkFZYPckFyvc29hH5RIBOf62Jvqct1cZ9rMlYk7qi8eaJHmpwev1r"
APIFREE_KEY = "apf_oyv2revjet9mswi308aj0916"
API_URL = "https://apifreellm.com/api/v1/chat"
DATA_YEAR = 2025

# ================= YARDIMCILAR =================
def safe_round(val, digits=1):
    try: return round(float(val), digits)
    except: return 0

def clean_markdown(text):
    if not text: return ""
    text = text.replace("**", "").replace("__", "").replace("### ", "").replace("## ", "").replace("# ", "")
    # I'm LLaMA temizliği
    if "I'm LLaMA" in text or "large language model" in text:
        return "⚠️ Yapay Zeka kendini tanıttı, lütfen tekrar dene."
    return text

def get_tba(endpoint):
    try:
        r = requests.get(f"https://www.thebluealliance.com/api/v3/{endpoint}", headers={"X-TBA-Auth-Key": TBA_API_KEY}, timeout=10)
        return r.json() if r.status_code == 200 else None
    except: return None

def get_statbotics_data(team, year):
    try:
        r = requests.get("https://api.statbotics.io/v3/team_events", params={"team": team, "year": year}, timeout=10)
        return r.json() if r.status_code == 200 else []
    except: return []

def get_statbotics_event_avg(event_key):
    try:
        r = requests.get(f"https://api.statbotics.io/v3/team_events", params={"event": event_key}, timeout=10)
        data = r.json() if r.status_code == 200 else []
        if not data: return 0,0,0,0
        
        extract = lambda k: [d['epa']['breakdown'][k] for d in data if d.get('epa') and d['epa'].get('breakdown')]
        return (
            safe_round(statistics.mean(extract('total_points') or [0])),
            safe_round(statistics.mean(extract('auto_points') or [0])),
            safe_round(statistics.mean(extract('teleop_points') or [0])),
            safe_round(statistics.mean(extract('endgame_points') or [0]))
        )
    except: return 0,0,0,0

# ================= AI MOTORU =================
def ask_ai(prompt, system_role="FRC Analisti"):
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {APIFREE_KEY}"}
    
    # LLaMA'yı susturan sert prompt
    full_prompt = f"""
    [INSTRUCTION]
    You are an expert FRC Data Analyst.
    DO NOT introduce yourself. DO NOT say "I am LLaMA". DO NOT say "Here is the report".
    Start directly with the analysis. Use emojis.
    
    [ROLE] {system_role}
    
    [TASK]
    {prompt}
    """
    
    payload = {"message": full_prompt}
    try:
        r = requests.post(API_URL, headers=headers, json=payload, timeout=90)
        if r.status_code == 200:
            raw = r.json().get('response') or r.json().get('reply') or str(r.json())
            return clean_markdown(raw)
    except: return "AI Bağlantı Hatası"
    return "Hata"

# ================= WEB ROTALARI =================
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/analyze', methods=['POST'])
def analyze():
    data = request.json
    team = data.get('team')
    if not team: return jsonify({"error": "Takım no yok"}), 400

    team_key = f"frc{team}"
    profile = get_tba(f"team/{team_key}")
    if not profile: return jsonify({"error": "Takım bulunamadı"}), 404

    events = get_tba(f"team/{team_key}/events/{DATA_YEAR}") or []
    events.sort(key=lambda x: x.get('start_date', '2099'))
    
    sb_raw = get_statbotics_data(team, DATA_YEAR)
    awards = get_tba(f"team/{team_key}/awards/{DATA_YEAR}") or []
    
    table_data = []
    ai_context = []

    for event in events:
        key = event['key']
        name = event['name'][:20]
        
        # Statbotics
        sb_item = next((x for x in sb_raw if x['event'] == key), None)
        epa = sb_item['epa']['breakdown'] if sb_item and sb_item.get('epa') and sb_item['epa'].get('breakdown') else {'total_points':0}
        
        # Avg
        avg_tot, _, _, _ = get_statbotics_event_avg(key)
        
        # TBA Status
        status = get_tba(f"team/{team_key}/event/{key}/status")
        rank = status['qual']['ranking']['rank'] if status and status.get('qual') else "-"
        
        table_data.append({
            "event": name,
            "rank": rank,
            "epa": f"{safe_round(epa.get('total_points',0))} ({avg_tot})"
        })
        ai_context.append(f"Event: {name}, Rank: {rank}, EPA: {safe_round(epa.get('total_points',0))}")

    # AI Analiz
    award_names = [a['name'] for a in awards]
    prompt = f"TAKIM: {profile['nickname']} #{team}\nVERİLER: {', '.join(ai_context)}\nÖDÜLLER: {', '.join(award_names)}\nDetaylı analiz et: 1. Performans, 2. Gelecek, 3. Öneriler."
    ai_res = ask_ai(prompt)

    return jsonify({
        "nickname": profile['nickname'],
        "table": table_data,
        "awards": award_names,
        "ai_analysis": ai_res
    })

if __name__ == '__main__':
    app.run(debug=True)