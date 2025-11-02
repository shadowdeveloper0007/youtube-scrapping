from flask import Flask, render_template, jsonify, request
import os, json, sqlite3, datetime
from scout import search_yt
# Defaults (moved from removed config.py). These are used when DB settings are not set.
OUTPUT_DIR = './downloaded'
DEFAULT_MAX_VIDEOS = 20
DEFAULT_MIN_VIEW_COUNT = 10000
DEFAULT_WATERMARK_KEYWORDS = []
import yt_dlp
import typing

# DB and settings files placed next to the app (outside the downloaded/ folder)
DB_PATH = os.path.join(os.path.dirname(__file__), 'data.db')
SETTINGS_PATH = os.path.join(os.path.dirname(__file__), 'settings.json')

def _get_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = _get_db()
    cur = conn.cursor()
    cur.execute('''
    CREATE TABLE IF NOT EXISTS candidates (
        id TEXT PRIMARY KEY,
        url TEXT,
        title TEXT,
        view_count INTEGER,
        description TEXT,
        tags TEXT,
        publish_date TEXT,
        duration INTEGER,
        updated_at TEXT
    )
    ''')
    cur.execute('''
    CREATE TABLE IF NOT EXISTS history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT NOT NULL,
        created_at TEXT
    )
    ''')
    cur.execute('''
    CREATE TABLE IF NOT EXISTS settings (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        max_videos INTEGER,
        min_view_count INTEGER,
        watermark_keywords TEXT
    )
    ''')
    conn.commit()
    # ensure duration column exists (for upgrades)
    cur.execute("PRAGMA table_info(candidates)")
    cols = [r[1] for r in cur.fetchall()]
    if 'duration' not in cols:
        cur.execute('ALTER TABLE candidates ADD COLUMN duration INTEGER')
    conn.commit()
    conn.close()


def load_settings() -> dict:
    # load settings from DB (no query setting here)
    conn = _get_db()
    cur = conn.cursor()
    cur.execute('SELECT max_videos,min_view_count,watermark_keywords FROM settings WHERE id=1')
    row = cur.fetchone()
    cfg = {'max_videos': DEFAULT_MAX_VIDEOS, 'min_view_count': None, 'watermark_keywords': []}
    if row:
        cfg['max_videos'] = row['max_videos'] if row['max_videos'] is not None else DEFAULT_MAX_VIDEOS
        cfg['min_view_count'] = row['min_view_count']
        try:
            cfg['watermark_keywords'] = json.loads(row['watermark_keywords']) if row['watermark_keywords'] else []
        except Exception:
            cfg['watermark_keywords'] = row['watermark_keywords'] or []
    conn.close()
    return cfg


def save_settings(obj: dict):
    # persist settings to DB (single row id=1)
    conn = _get_db()
    cur = conn.cursor()
    # prepare values
    max_videos = int(obj.get('max_videos')) if obj.get('max_videos') is not None else None
    min_view_count = int(obj.get('min_view_count')) if obj.get('min_view_count') is not None else None
    wm = obj.get('watermark_keywords')
    if isinstance(wm, list):
        wm_val = json.dumps(wm)
    else:
        wm_val = json.dumps([s.strip() for s in str(wm).split(',') if s.strip()]) if wm else json.dumps([])
    cur.execute('INSERT OR REPLACE INTO settings (id,max_videos,min_view_count,watermark_keywords) VALUES (1,?,?,?)', (max_videos, min_view_count, wm_val))
    conn.commit(); conn.close()

def migrate_json_to_db():
    path = os.path.join(os.path.dirname(__file__), OUTPUT_DIR, 'candidates.json')
    if not os.path.exists(path):
        return
    try:
        with open(path, 'r', encoding='utf8') as f:
            data = json.load(f)
    except Exception:
        return
    conn = _get_db()
    cur = conn.cursor()
    for c in data:
        vid = c.get('url', '').split('v=')[-1]
        cur.execute('INSERT OR REPLACE INTO candidates (id,url,title,view_count,description,updated_at) VALUES (?,?,?,?,?,?)',
                    (vid, c.get('url'), c.get('title'), c.get('view_count') or 0, c.get('description',''), datetime.datetime.now(datetime.timezone.utc).isoformat()))
    conn.commit()
    conn.close()

app = Flask(__name__, static_folder="static", template_folder="templates")

# initialize DB and migrate existing json candidates (if any)
init_db()
migrate_json_to_db()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/candidates', methods=['GET'])
def candidates():
    conn = _get_db()
    cur = conn.cursor()
    cur.execute('SELECT id,url,title,view_count,description,tags,publish_date,duration FROM candidates ORDER BY view_count DESC')
    rows = cur.fetchall()
    conn.close()
    data = []
    for r in rows:
        data.append({
            'url': r['url'],
            'title': r['title'],
            'view_count': r['view_count'] or 0,
            'description': r['description'] or '',
            'tags': json.loads(r['tags']) if r['tags'] else [] ,
            'publish_date': r['publish_date'] or '',
            'duration': r['duration'] or 0
        })
    return jsonify(data)

@app.route('/api/search', methods=['POST'])
def api_search():
    body = request.get_json(force=True)
    query = body.get('query', '').strip()
    if not query:
        return jsonify({'error': 'empty query'}), 400
    try:
        # load saved settings and allow per-request overrides
        settings = load_settings()
        max_videos = int(body.get('max_videos') or settings.get('max_videos') or DEFAULT_MAX_VIDEOS)
        min_view_count = int(body.get('min_view_count') or settings.get('min_view_count') or 0)
        watermark_keywords = body.get('watermark_keywords') or settings.get('watermark_keywords') or []

        results = search_yt(query, max_res=max_videos)
        # post-filter results according to min_view_count and watermark keywords
        if min_view_count:
            results = [r for r in results if (r.get('view_count') or 0) >= min_view_count]
        if watermark_keywords:
            # normalize keywords list
            if isinstance(watermark_keywords, str):
                # comma separated
                watermark_keywords = [k.strip() for k in watermark_keywords.split(',') if k.strip()]
            import re
            try:
                pattern = re.compile('|'.join([re.escape(w) for w in watermark_keywords]), flags=re.I)
                def clean_entry(e):
                    txt = f"{e.get('title','')} {e.get('description','') or ''}"
                    return not pattern.search(txt)
                results = [r for r in results if clean_entry(r)]
            except Exception:
                pass
        # save history
        conn = _get_db()
        cur = conn.cursor()
        cur.execute('INSERT INTO history (query, created_at) VALUES (?,?)', (query, datetime.datetime.now(datetime.timezone.utc).isoformat()))
        # upsert candidates
        for it in results:
            vid = it.get('url','').split('v=')[-1]
            tags = json.dumps(it.get('tags') or [])
            cur.execute('INSERT OR REPLACE INTO candidates (id,url,title,view_count,description,tags,publish_date,updated_at) VALUES (?,?,?,?,?,?,?,?)',
                        (vid, it.get('url'), it.get('title'), it.get('view_count') or 0, it.get('description',''), tags, it.get('publish_date',''), datetime.datetime.now(datetime.timezone.utc).isoformat()))
        conn.commit()
        conn.close()
        return jsonify(results)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


def _find_candidate_by_id(video_id: str):
    conn = _get_db()
    cur = conn.cursor()
    # try direct id match
    cur.execute('SELECT id,url,title,view_count,description,tags,publish_date,duration FROM candidates WHERE id=?', (video_id,))
    row = cur.fetchone()
    if row:
        conn.close()
        return {
            'url': row['url'], 'title': row['title'], 'view_count': row['view_count'], 'description': row['description'], 'tags': json.loads(row['tags']) if row['tags'] else [], 'publish_date': row['publish_date']
        }
    # fallback: search by url contains id
    cur.execute('SELECT id,url,title,view_count,description,tags,publish_date,duration FROM candidates')
    for r in cur.fetchall():
        if video_id in (r['url'] or ''):
            conn.close()
            return {'url': r['url'], 'title': r['title'], 'view_count': r['view_count'], 'description': r['description'], 'tags': json.loads(r['tags']) if r['tags'] else [], 'publish_date': r['publish_date'], 'duration': r['duration']}
    conn.close()
    return None


@app.route('/api/video/<video_id>', methods=['GET'])
def api_video(video_id):
    """Return metadata for a video id. If not present in candidates.json, attempt to fetch via yt_dlp."""
    # first try local candidates
    found = _find_candidate_by_id(video_id)
    if found:
        # if duration missing, try to enrich from yt_dlp and update DB
        if not found.get('duration'):
            try:
                with yt_dlp.YoutubeDL({'quiet': True}) as ydl:
                    info = ydl.extract_info(f'https://www.youtube.com/watch?v={video_id}', download=False)
                dur = info.get('duration')
                tags = info.get('tags') or []
                publish = info.get('upload_date') or ''
                conn = _get_db()
                cur = conn.cursor()
                cur.execute('UPDATE candidates SET duration=?, tags=?, publish_date=?, updated_at=? WHERE id=?', (dur, json.dumps(tags), publish, datetime.datetime.now(datetime.timezone.utc).isoformat(), video_id))
                conn.commit(); conn.close()
                found['duration'] = dur
                found['tags'] = tags
                found['publish_date'] = publish
            except Exception:
                pass
        return jsonify(found)

    # fallback: try yt_dlp extraction (no download)
    try:
        with yt_dlp.YoutubeDL({'quiet': True}) as ydl:
            info = ydl.extract_info(f'https://www.youtube.com/watch?v={video_id}', download=False)
        res = {
            'url': f'https://www.youtube.com/watch?v={video_id}',
            'title': info.get('title'),
            'view_count': info.get('view_count') or 0,
            'description': info.get('description') or '',
            'tags': info.get('tags') or [],
            'publish_date': info.get('upload_date') or '',
        }
        return jsonify(res)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/video/<video_id>')
def video_page(video_id):
    return render_template('video.html', video_id=video_id)


@app.route('/api/history', methods=['GET'])
def api_history():
    conn = _get_db()
    cur = conn.cursor()
    cur.execute('SELECT id,query,created_at FROM history ORDER BY created_at DESC LIMIT 100')
    rows = cur.fetchall()
    conn.close()
    out = []
    for r in rows:
        out.append({'id': r['id'], 'query': r['query'], 'created_at': r['created_at']})
    return jsonify(out)


@app.route('/api/history/clear', methods=['POST'])
def api_history_clear():
    conn = _get_db()
    cur = conn.cursor()
    cur.execute('DELETE FROM history')
    conn.commit()
    conn.close()
    return jsonify({'ok': True})


@app.route('/api/config', methods=['GET'])
def api_get_config():
    cfg = load_settings()
    # merge with config.py defaults for missing fields (but do NOT include a 'query')
    if not cfg.get('max_videos'):
        cfg['max_videos'] = DEFAULT_MAX_VIDEOS
    if not cfg.get('min_view_count'):
        cfg['min_view_count'] = DEFAULT_MIN_VIEW_COUNT
    if not cfg.get('watermark_keywords'):
        cfg['watermark_keywords'] = DEFAULT_WATERMARK_KEYWORDS
    return jsonify(cfg)


@app.route('/api/config', methods=['POST'])
def api_save_config():
    body = request.get_json(force=True)
    # accept only known keys
    allowed = {'max_videos', 'min_view_count', 'watermark_keywords'}
    out = {}
    for k in allowed:
        if k in body:
            out[k] = body[k]
    save_settings(out)
    return jsonify({'ok': True, 'config': out})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8000, debug=True)
