import os, time, secrets
from datetime import datetime
from functools import wraps
from flask import Flask, request, jsonify, render_template_string
import psycopg
from psycopg.rows import dict_row

app = Flask(__name__)

# ═══════════════════════════════════════════════
# ⚙️ КОНФИГУРАЦИЯ
# ═══════════════════════════════════════════════
API_SECRET = "ScaredOPTI_OOT_88SDF76" 
DATABASE_URL = os.getenv('DATABASE_URL')

rate_limit_store = {}
RATE_LIMIT = 30
RATE_WINDOW = 60

# ═══════════════════════════════════════════════
# 🔑 КЛЮЧИ (Очищены от лишних пробелов)
# ═══════════════════════════════════════════════
ALL_KEYS = [
    # BASIC (60 шт) - Примеры, добавь остальные по аналогии или используй скрипт генерации
    ("SCARED-BASIC-0GRF5A4M", "BASIC"), ("SCARED-BASIC-0MVAPYIX", "BASIC"),
    ("SCARED-BASIC-0P55CST0", "BASIC"), ("SCARED-BASIC-0UPJ6X4H", "BASIC"),
    # ... (Добавь сюда все 60 ключей БЕЗ пробелов внутри кавычек)
    
    # PREMIUM (60 шт)
    ("SCARED-PREM-01LEM9O1", "PREMIUM"), ("SCARED-PREM-0FBM2MPP", "PREMIUM"),
    ("SCARED-PREM-107RQOJ1", "PREMIUM"), ("SCARED-PREM-10LN3WBH", "PREMIUM"),
    # ... (Добавь остальные)
]

OWNER_KEYS = [
    "SCARED-OWNER-GODMODE",
    "SCARED-OWNER-ALPHA01",
    "SCARED-OWNER-BETA002",
    "SCARED-OWNER-DELTA03",
]

def get_db():
    if not DATABASE_URL:
        raise Exception("DATABASE_URL environment variable is not set!")
    return psycopg.connect(DATABASE_URL, autocommit=True)

def init_db():
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                # Создаем таблицы если их нет
                cur.execute('''CREATE TABLE IF NOT EXISTS licenses (
                    key TEXT PRIMARY KEY, tier TEXT NOT NULL, status TEXT DEFAULT 'unused',
                    hwid TEXT, activated_at TIMESTAMP, is_active BOOLEAN DEFAULT TRUE)''')
                
                cur.execute('''CREATE TABLE IF NOT EXISTS announcements (
                    id SERIAL PRIMARY KEY, title TEXT NOT NULL, content TEXT NOT NULL,
                    type TEXT DEFAULT 'update', created_at TIMESTAMP DEFAULT NOW(), is_active BOOLEAN DEFAULT TRUE)''')
                
                cur.execute('''CREATE TABLE IF NOT EXISTS usernames (
                    username TEXT PRIMARY KEY, hwid TEXT NOT NULL, tier TEXT NOT NULL,
                    display_name TEXT, color TEXT DEFAULT '#ffffff', glow INT DEFAULT 10,
                    created_at TIMESTAMP DEFAULT NOW())''')
                
                # Добавляем ключи (игнорируем дубликаты)
                for key, tier in ALL_KEYS:
                    cur.execute('''INSERT INTO licenses (key, tier, status) 
                                   VALUES (%s, %s, 'unused') ON CONFLICT (key) DO NOTHING''', (key.strip(), tier.strip()))
                
                for key in OWNER_KEYS:
                    cur.execute('''INSERT INTO licenses (key, tier, status, is_active) 
                                   VALUES (%s, 'OWNER', 'used', TRUE) ON CONFLICT (key) DO NOTHING''', (key.strip(),))
                    
        print(f"[OK] Database initialized with {len(ALL_KEYS)} keys + {len(OWNER_KEYS)} OWNER keys")
    except Exception as e:
        print(f"[ERROR] Database initialization failed: {e}")
        raise e

def check_rate_limit(ip):
    current_time = time.time()
    if ip not in rate_limit_store: rate_limit_store[ip] = []
    rate_limit_store[ip] = [t for t in rate_limit_store[ip] if current_time - t < RATE_WINDOW]
    if len(rate_limit_store[ip]) >= RATE_LIMIT: return False
    rate_limit_store[ip].append(current_time)
    return True

def require_api_secret(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        s = request.headers.get('X-API-Secret')
        if not s or not secrets.compare_digest(s, API_SECRET):
            return jsonify({'status': 'error', 'message': 'Invalid API secret'}), 401
        return f(*args, **kwargs)
    return decorated

# ═══════════════════════════════════════════════
# 🌐 МАРШРУТЫ (ИСПРАВЛЕНЫ)
# ═══════════════════════════════════════════════

@app.route('/')
@app.route('/admin')
def home():
    """Главная страница админки"""
    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head><title>ScaredOpti Admin</title></head>
    <body style="background:#0a0a0f;color:#fff;font-family:sans-serif;padding:40px;text-align:center;">
        <h1>🔒 SCAREDOPTI ADMIN PANEL</h1>
        <p>Server is running. Use /api/keys with X-API-Secret header.</p>
        <p>Status: <span style="color:#00d68f">ONLINE</span></p>
    </body>
    </html>
    """)

@app.route('/health')
def health():
    return jsonify({'status': 'ok'})

@app.route('/activate', methods=['POST'])
def activate():
    ip = request.remote_addr
    if not check_rate_limit(ip):
        return jsonify({'status': 'error', 'message': 'Rate limit exceeded'}), 429
    
    data = request.get_json(silent=True)
    if not data: return jsonify({'status': 'invalid', 'message': 'JSON required'}), 400
    
    key = str(data.get('key', '')).strip().upper()
    hwid = str(data.get('hwid', '')).strip()
    
    if not key: return jsonify({'status': 'invalid', 'message': 'Key required'}), 400
    
    parts = key.split('-')
    if len(parts) != 3 or parts[0] != 'SCARED' or parts[1] not in ['BASIC', 'PREMIUM', 'OWNER']:
        return jsonify({'status': 'invalid', 'message': 'Invalid format'}), 400
        
    if parts[1] == 'OWNER':
        if key not in OWNER_KEYS: return jsonify({'status': 'invalid', 'message': 'Invalid owner key'}), 400
        return jsonify({'status': 'ok', 'tier': 'OWNER'})
    
    with get_db() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('SELECT * FROM licenses WHERE key = %s', (key,))
            row = cur.fetchone()
            
            if not row: return jsonify({'status': 'invalid', 'message': 'Not found'}), 404
            if not row['is_active']: return jsonify({'status': 'blocked', 'message': 'Blocked'}), 403
            
            if row['status'] == 'unused':
                now = datetime.now()
                cur.execute("UPDATE licenses SET status = 'used', hwid = %s, activated_at = %s WHERE key = %s", 
                            (hwid, now, key))
                return jsonify({'status': 'activated', 'tier': row['tier'].strip()})
                
            if row['hwid'] and row['hwid'].strip() != hwid: 
                return jsonify({'status': 'blocked', 'message': 'HWID mismatch'})
                
            return jsonify({'status': 'ok', 'tier': row['tier'].strip()})

@app.route('/api/keys')
@require_api_secret
def get_keys():
    with get_db() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute('SELECT key, tier, status, hwid, activated_at, is_active FROM licenses ORDER BY tier, key')
            keys = cur.fetchall()
    return jsonify({'status': 'ok', 'keys': keys})

@app.route('/api/update', methods=['POST'])
@require_api_secret
def update():
    data = request.get_json(silent=True)
    if not data or 'key' not in data: return jsonify({'ok': False}), 400
    
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE licenses SET is_active = %s WHERE key = %s", 
                        (data.get('active', True), data['key']))
    return jsonify({'ok': True})

# Инициализация БД при старте
try:
    init_db()
except Exception as e:
    print(f"FATAL: Cannot connect to DB. Check DATABASE_URL env var.")
    exit(1)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
