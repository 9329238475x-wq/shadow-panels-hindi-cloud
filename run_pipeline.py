import os, re, json, shutil, socket, subprocess, sys, time
try:
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# --- CELL 2 ---
# ⚙️ Step 2: Configuration & Isolated Workspace Setup
import shutil
import os, sys, json, re, time, shutil, subprocess, requests, smtplib
import concurrent.futures
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.mime.text import MIMEText
from pathlib import Path

WORK_DIR = Path('/kaggle/working/output') if (os.name != 'nt' and Path('/kaggle/working').exists()) else (Path(__file__).resolve().parent / 'output' if '__file__' in globals() else Path('output').resolve())
WORK_DIR.mkdir(exist_ok=True, parents=True)

# Load local config.py if running inside repo; otherwise use embedded Kaggle defaults
_CFG_DIR = Path.cwd()
if (_CFG_DIR / 'Anime_Explain' / 'config.py').exists():
    sys.path.insert(0, str(_CFG_DIR / 'Anime_Explain'))
elif (_CFG_DIR / 'config.py').exists():
    sys.path.insert(0, str(_CFG_DIR))

try:
    import config as _cfg
    FB_PAGE_ID = _cfg.FB_PAGE_ID
    FB_PAGE_ACCESS_TOKEN = _cfg.FB_PAGE_ACCESS_TOKEN
    GITHUB_OWNER = _cfg.GITHUB_OWNER
    GITHUB_REPO = _cfg.GITHUB_REPO
    GITHUB_BRANCH = _cfg.GITHUB_BRANCH
    GITHUB_HISTORY_PATH = _cfg.GITHUB_HISTORY_PATH
    GITHUB_TOKEN = _cfg.GITHUB_TOKEN
    ALERT_GMAIL = _cfg.ALERT_GMAIL
    ALERT_GMAIL_PASS = _cfg.ALERT_GMAIL_PASS
    FRESH_HOURS_WINDOW = _cfg.FRESH_HOURS_WINDOW
    MIN_RAW_DURATION_S = _cfg.MIN_RAW_DURATION_S
    MAX_CLIP_DURATION_S = _cfg.MAX_CLIP_DURATION_S
    CHANNEL_FEED_IDS = _cfg.CHANNEL_FEED_IDS
    TARGET_CHANNELS = _cfg.TARGET_CHANNELS
    HINDI_TARGET_PUBLISH_UTC = _cfg.HINDI_TARGET_PUBLISH_UTC
except Exception:
    FB_PAGE_ID = os.environ.get('ANIME_FB_PAGE_ID', '1489664880907295')
    FB_PAGE_ACCESS_TOKEN = os.environ.get('ANIME_FB_PAGE_ACCESS_TOKEN', os.environ.get("FB_PAGE_ACCESS_TOKEN", ""))
    GITHUB_OWNER = '9329238475x-wq'
    GITHUB_REPO = 'The-Underworld-Tapes-Automation'
    GITHUB_BRANCH = 'main'
    GITHUB_HISTORY_PATH = 'Anime_Explain/anime_explain_posted_history.json'
    GITHUB_TOKEN = os.environ.get('GITHUB_TOKEN', os.environ.get('GH_PAT', ''))
    ALERT_GMAIL = os.environ.get('ALERT_GMAIL', '')
    ALERT_GMAIL_PASS = os.environ.get('ALERT_GMAIL_PASS', '')
    FRESH_HOURS_WINDOW = 72.0
    MIN_RAW_DURATION_S = 600.0
    MAX_CLIP_DURATION_S = 0  # Full video start-to-end (no 40m cut)
    CHANNEL_FEED_IDS = {
    "https://www.youtube.com/@yuvaexplainop": "UC3E1Of0wmOBRjhWMyRmrNKQ",
    "https://www.youtube.com/@ManhwaSenpai99": "UC4Y3bDik7aOb8iNcxffOdfg",
    "https://www.youtube.com/@ManhwaKiDuniya0": "UC5G73cde_v5PkVHiN3oPbyg",
    "https://www.youtube.com/@StoryLoverManhwa": "UCm910DUvvQF4iwrnbhl_7sw",
    "https://www.youtube.com/@ManhwaKnight-p58": "UCm1o5E5ixQ6LTJv7Qk5RzBA",
    "https://www.youtube.com/@SacSiManhwa": "UC56XzcHEWmmJ2VRh4PUUkKQ",
    "https://www.youtube.com/@SoloXplainer": "UCZj1dbq3LpZccB9dfh3SH3g",
    "https://www.youtube.com/@Senpaianiket": "UCOIK1D1FYWQbgkmJd7QwSPA",
    "https://www.youtube.com/@ManhwaMintOfficial": "UCdTCpwUnWGmGU_GoOvHYW2Q",
    "https://www.youtube.com/@ManhwaExplainHindiX": "UCD2kxUD1qbhIBhW561kUTCA",
    "https://www.youtube.com/@M4ngaStory": "UCAASI5bn2ujnhrOPVhdL8pw",
    "https://www.youtube.com/@Manhwatoo": "UC3xV_64hzfEXj7hIz59ioBg",
    "https://www.youtube.com/@M4ngaBlaze": "UCD-I4RtO34lttls_axnogMg",
    }
    TARGET_CHANNELS = [f'{u}/videos' for u in CHANNEL_FEED_IDS]
    HINDI_TARGET_PUBLISH_UTC = (14, 0)   # 07:30 PM IST

LOCAL_HISTORY_FILE = WORK_DIR / 'anime_explain_posted_history.json'

# Optional Cookies Setup (Secret YT_COOKIES_TXT -> staged __YT_COOKIES_B64__)
COOKIE_PATH = WORK_DIR / 'cookies.txt'
YT_COOKIES_B64 = '__YT_COOKIES_B64__'
_env_cookies = os.environ.get('YT_COOKIES_TXT', '').strip()
if _env_cookies:
    COOKIE_PATH.write_text(_env_cookies + '\n', encoding='utf-8')
    print(f'🔒 Loaded env YouTube cookies at: {COOKIE_PATH}')
elif YT_COOKIES_B64 and not YT_COOKIES_B64.startswith('__'):
    import base64 as _b64
    COOKIE_PATH.write_text(_b64.b64decode(YT_COOKIES_B64).decode('utf-8').strip() + '\n', encoding='utf-8')
    print(f'🔒 Loaded injected YT_COOKIES_TXT secret at: {COOKIE_PATH}')
else:
    COOKIE_PATH = None

print(f'✅ Ready: {len(TARGET_CHANNELS)} Manhwa/Anime channels loaded | Mirror=False | Zoom=20% | Captions=None')

BATCH_VIDEO_COUNT = int(os.environ.get('BATCH_VIDEO_COUNT', '2'))
TARGET_UTC_SLOTS = [(8, 30), (14, 0)]  # 02:00 PM IST (08:30 UTC) & 07:30 PM IST (14:00 UTC)

# --- CELL 3 ---

_WARP_ROTATE_COUNT = 0
def rotate_warp_proxy(max_rotations=4):
    """Regenerates a fresh Cloudflare WARP WireProxy tunnel to escape YouTube bot-guard IP blocks."""
    global _WARP_ROTATE_COUNT
    if _WARP_ROTATE_COUNT >= max_rotations:
        return os.environ.get('WARP_SOCKS_PROXY', '').strip()
    _WARP_ROTATE_COUNT += 1
    try:
        import socket, tarfile, urllib.request
        _wd = Path('/tmp/warp_bin')
        _wd.mkdir(parents=True, exist_ok=True)
        _wg, _wp = _wd / 'wgcf', _wd / 'wireproxy'
        if not (_wg.exists() and _wp.exists()):
            return os.environ.get('WARP_SOCKS_PROXY', '').strip()
        old_ip = os.environ.get('WARP_LAST_IP', '')
        subprocess.run(['pkill', '-f', 'wireproxy'], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)
        for fn in ('wgcf-account.toml', 'wgcf-profile.conf', 'wp.conf'):
            try: (_wd / fn).unlink(missing_ok=True)
            except Exception: pass
        subprocess.run([str(_wg), 'register', '--accept-tos'], cwd=str(_wd), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        subprocess.run([str(_wg), 'generate'], cwd=str(_wd), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        _wc = _wd / 'wp.conf'
        _wc.write_text((_wd / 'wgcf-profile.conf').read_text(encoding='utf-8') + '\n[Socks5]\nBindAddress = 127.0.0.1:1080\n', encoding='utf-8')
        subprocess.Popen([str(_wp), '-c', str(_wc)], cwd=str(_wd), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(15):
            try:
                with socket.create_connection(('127.0.0.1', 1080), timeout=1):
                    break
            except OSError:
                time.sleep(0.5)
        r_ip = requests.get('https://api.ipify.org', proxies={'http': 'socks5h://127.0.0.1:1080', 'https': 'socks5h://127.0.0.1:1080'}, timeout=8)
        if r_ip.status_code == 200 and r_ip.text.strip():
            new_ip = r_ip.text.strip()
            os.environ['WARP_SOCKS_PROXY'] = 'socks5://127.0.0.1:1080'
            os.environ['WARP_LAST_IP'] = new_ip
            print(f'🔄 Rotated Cloudflare WARP IP (#{_WARP_ROTATE_COUNT}): {old_ip or "?"} -> {new_ip}')
            return os.environ['WARP_SOCKS_PROXY']
    except Exception as e:
        print(f'⚠️ WARP rotate note: {str(e)[:120]}')
    return os.environ.get('WARP_SOCKS_PROXY', '').strip()


def _safe_fb_json_post(url, data=None, files=None, timeout=60, retries=5, label='FB API'):
    """Retry-safe Facebook Graph API POST that never crashes on empty/502 HTML responses."""
    last_err = ''
    for attempt in range(retries):
        try:
            r = requests.post(url, data=data, files=files, timeout=timeout)
            txt = (r.text or '').strip()
            if txt.startswith('{'):
                obj = r.json()
                if r.status_code < 500:
                    return r.status_code, obj
                last_err = f'HTTP {r.status_code}: {txt[:160]}'
            else:
                last_err = f'HTTP {r.status_code} non-JSON: {txt[:120] or "<empty>"}'
        except Exception as e:
            last_err = str(e)[:160]
        wait_s = min(30, 3 * (2 ** attempt))
        print(f'⚠️ [{label}] retry {attempt+1}/{retries} in {wait_s}s ({last_err})')
        time.sleep(wait_s)
    return 0, {'error': {'message': last_err or 'Exhausted retries'}}

# 🧠 Step 3: Non-Daily Discovery, Download Cascade, Lightweight 9:16 Full-Thumb Renderer, Chunked FB Upload

def norm_title_key(title):
    return re.sub(r'[\W_]+', '', (title or '').lower(), flags=re.UNICODE)


def load_master_posted_history(page_id, page_token, history_path=None, local_file=None, label='Shadow Panels Hindi'):
    """Combines GitHub master JSON ledger + local JSON + live Facebook Graph API video records."""
    history_path = history_path or GITHUB_HISTORY_PATH
    local_file = Path(local_file) if local_file else LOCAL_HISTORY_FILE
    print(f'🔍 Loading [{label}] Zero-Repeat History (GitHub + Local + Facebook Graph API)...')
    posted_keys = set()
    records = []

    try:
        import base64 as _b64_h
        gh_loaded = False
        if GITHUB_TOKEN:
            api_url = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/{history_path}?ref={GITHUB_BRANCH}"
            hdrs = {'Authorization': f'Bearer {GITHUB_TOKEN}', 'Accept': 'application/vnd.github+json'}
            r = requests.get(api_url, headers=hdrs, timeout=15)
            if r.status_code == 200:
                meta_j = r.json()
                raw_txt = _b64_h.b64decode(meta_j.get('content', '')).decode('utf-8')
                gh_data = json.loads(raw_txt)
                if isinstance(gh_data, list):
                    records = gh_data
                    gh_loaded = True
                    print(f'✓ Synced {len(records)} entries from PRIVATE GitHub API ledger.')
        if not gh_loaded:
            raw_url = f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/{GITHUB_BRANCH}/{history_path}"
            hdrs_r = {'Authorization': f'token {GITHUB_TOKEN}'} if GITHUB_TOKEN else {}
            r = requests.get(raw_url, headers=hdrs_r, timeout=12)
            if r.status_code == 200 and r.text.strip():
                gh_data = r.json()
                if isinstance(gh_data, list):
                    records = gh_data
                    print(f'✓ Synced {len(records)} entries from GitHub raw ledger.')
    except Exception as e:
        print(f'⚠️ GitHub history fetch note: {e}')

    if local_file.exists():
        try:
            loc_data = json.loads(local_file.read_text(encoding='utf-8'))
            known_ids = {x.get('youtube_id') for x in records if isinstance(x, dict)}
            for item in loc_data:
                if isinstance(item, dict) and item.get('youtube_id') not in known_ids:
                    records.append(item)
        except Exception:
            pass

    def _add_title_variants(raw_t):
        for cut in (None, 255, 100, 80):
            sub = (raw_t or '')[:cut] if cut else (raw_t or '')
            tk = norm_title_key(sub)
            if tk and len(tk) >= 8:
                posted_keys.add(tk)

    for item in records:
        if isinstance(item, dict):
            yid = (item.get('youtube_id') or '').strip().lower()
            if yid: posted_keys.add(yid)
            _add_title_variants(item.get('title', ''))

    if page_id and page_token and not str(page_id).startswith('YOUR_'):
        try:
            fb_data = []
            next_url = f"https://graph.facebook.com/v20.0/{page_id}/videos?fields=id,title,description,created_time&limit=100&access_token={page_token}"
            for _ in range(10):
                if not next_url:
                    break
                r_fb = requests.get(next_url, timeout=15)
                if r_fb.status_code != 200:
                    break
                payload = r_fb.json()
                batch = payload.get('data', [])
                if not batch:
                    break
                fb_data.extend(batch)
                next_url = (payload.get('paging') or {}).get('next')
            for v in fb_data:
                _add_title_variants(v.get('title', ''))
                desc = v.get('description', '') or ''
                for ytid in re.findall(r'(?:youtube\.com/watch\?v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})', desc):
                    posted_keys.add(ytid.lower())
            # Also scan ALL scheduled posts via pagination so queued future uploads NEVER repeat
            sch_data = []
            sch_next = f"https://graph.facebook.com/v20.0/{page_id}/scheduled_posts?fields=id,message,scheduled_publish_time,attachments{{title}}&limit=100&access_token={page_token}"
            for _ in range(5):
                if not sch_next:
                    break
                sch_resp = requests.get(sch_next, timeout=15)
                if sch_resp.status_code != 200 or not (sch_resp.text or '').strip().startswith('{'):
                    break
                sch_payload = sch_resp.json()
                sch_batch = sch_payload.get('data', [])
                if not sch_batch:
                    break
                sch_data.extend(sch_batch)
                sch_next = (sch_payload.get('paging') or {}).get('next')
            for sv in sch_data:
                full_msg = sv.get('message') or ''
                msg = full_msg.splitlines()[0] if full_msg else ''
                _add_title_variants(msg)
                for ytid in re.findall(r'(?:youtube\.com/watch\?v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})', full_msg):
                    posted_keys.add(ytid.lower())
                for att in (sv.get('attachments', {}) or {}).get('data', []) or []:
                    _add_title_variants(att.get('title', ''))
            print(f'✓ Synced {len(fb_data)} live + {len(sch_data)} scheduled Facebook Page posts (full pagination).')
        except Exception as e:
            print(f'⚠️ Facebook Graph API note: {e}')

    print(f'🛡️ Anti-Duplicate Lock active: {len(posted_keys)} blocked signatures.')
    return posted_keys, records


def is_video_already_posted(video_url, title, posted_keys):
    m = re.search(r'(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})', video_url or '')
    if m and m.group(1).lower() in posted_keys:
        return True
    for cut in (None, 255, 100, 80):
        sub = (title or '')[:cut] if cut else (title or '')
        tk = norm_title_key(sub)
        if tk and len(tk) >= 8 and tk in posted_keys:
            return True
    return False


def push_history_to_github(records, history_path=None, commit_prefix='anime-explain'):
    if not GITHUB_TOKEN:
        return
    history_path = history_path or GITHUB_HISTORY_PATH
    try:
        import base64
        api_url = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/{history_path}"
        headers = {'Authorization': f'token {GITHUB_TOKEN}', 'Accept': 'application/vnd.github.v3+json'}
        r_get = requests.get(f"{api_url}?ref={GITHUB_BRANCH}", headers=headers, timeout=15)
        sha = None
        merged = list(records)
        if r_get.status_code == 200 and (r_get.text or '').strip().startswith('{'):
            meta_j = r_get.json()
            sha = meta_j.get('sha')
            try:
                remote_list = json.loads(base64.b64decode(meta_j.get('content', '')).decode('utf-8'))
                if isinstance(remote_list, list):
                    seen_ids = {x.get('youtube_id') for x in merged if isinstance(x, dict) and x.get('youtube_id')}
                    for r_item in remote_list:
                        if isinstance(r_item, dict):
                            rid = r_item.get('youtube_id')
                            if rid and rid not in seen_ids:
                                merged.insert(0, r_item)
                                seen_ids.add(rid)
            except Exception:
                pass
        elif r_get.status_code != 404:
            print(f'⚠️ GitHub history GET returned {r_get.status_code}; skipping overwrite to protect ledger.')
            return
        content_b64 = base64.b64encode(json.dumps(merged, indent=2, ensure_ascii=False).encode('utf-8')).decode('utf-8')
        payload = {'message': f'chore({commit_prefix}): record uploaded video to history', 'content': content_b64, 'branch': GITHUB_BRANCH}
        if sha: payload['sha'] = sha
        r_put = requests.put(api_url, headers=headers, json=payload, timeout=20)
        if r_put.status_code in (200, 201):
            print('✓ Pushed updated posted history to GitHub ledger.')
    except Exception as e:
        print(f'⚠️ GitHub history push note: {e}')


def save_posted_record(records, video_obj, fb_vid, history_path=None, local_file=None, commit_prefix='anime-explain'):
    local_file = Path(local_file) if local_file else LOCAL_HISTORY_FILE
    rec = {
        'youtube_id': video_obj.get('video_id', ''),
        'youtube_url': video_obj.get('url', ''),
        'title': video_obj.get('title', ''),
        'channel': video_obj.get('channel', ''),
        'duration_s': int(video_obj.get('duration', 0)),
        'fb_video_id': str(fb_vid or ''),
        'posted_at_utc': datetime.now(timezone.utc).isoformat()
    }
    records.append(rec)
    local_file.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding='utf-8')
    push_history_to_github(records, history_path=history_path, commit_prefix=commit_prefix)


def _yt_js_args():
    import shutil
    if shutil.which('deno'): return ['--js-runtimes', 'deno']
    if shutil.which('node'): return ['--js-runtimes', 'node']
    if shutil.which('nodejs'): return ['--js-runtimes', 'nodejs']
    return []

def probe_youtube_meta(video_url, cookie_path=None):
    """Multi-backend probe returning {'duration': float, 'availability': str, 'is_live': bool} or None."""
    fresh_ci = bool(os.environ.get('YT_COOKIES_TXT', '').strip()) and os.environ.get('LOCAL_PC_MODE') != '1'
    js_args = _yt_js_args()
    cookie_cmd = ['yt-dlp', '--no-playlist', '--dump-json', '--no-download', '--no-warnings', '--ignore-no-formats-error', *js_args, '--remote-components', 'ejs:github', '--cookies', str(cookie_path), video_url] if (cookie_path and Path(cookie_path).exists()) else None
    clean_cmd = ['yt-dlp', '--no-playlist', '--dump-json', '--no-download', '--no-warnings', '--ignore-no-formats-error', *js_args, video_url]
    tsuite_cmd = ['yt-dlp', '--no-playlist', '--dump-json', '--no-download', '--no-warnings', '--ignore-no-formats-error', *js_args, '--extractor-args', 'youtube:player_client=android_testsuite,ios,android', video_url]

    def _run_yt_probe(cmd, timeout_s=18):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
            if p.returncode == 0 and p.stdout.strip():
                meta = json.loads(p.stdout.strip().splitlines()[-1])
                dur = float(meta.get('duration') or 0.0)
                if dur > 0:
                    return {
                        'duration': dur,
                        'title': str(meta.get('title') or '').strip(),
                        'description': str(meta.get('description') or '').strip(),
                        'availability': meta.get('availability', 'public'),
                        'is_live': bool(meta.get('is_live') or meta.get('live_status') in ('is_live', 'is_upcoming'))
                    }
        except Exception:
            pass
        return None

    def _run_pytubefix_probe():
        try:
            from pytubefix import YouTube
            for cl in ('ANDROID_VR', 'IOS'):
                try:
                    yt = YouTube(video_url, client=cl, use_po_token=(cl in ('WEB', 'MWEB')))
                    vd = (yt.vid_info or {}).get('videoDetails', {})
                    ps = (yt.vid_info or {}).get('playabilityStatus', {})
                    if ps.get('status') in ('LOGIN_REQUIRED', 'UNPLAYABLE', 'ERROR'):
                        continue
                    dur = float(yt.length or 0.0)
                    if dur > 0:
                        return {'duration': dur, 'title': str(yt.title or '').strip(), 'description': str(getattr(yt, 'description', '') or '').strip(), 'availability': 'public', 'is_live': bool(vd.get('isLive'))}
                except Exception:
                    continue
        except Exception:
            pass
        return None

    if fresh_ci and cookie_cmd:
        res = _run_yt_probe(cookie_cmd, 20)
        if res: return res
    res = _run_yt_probe(clean_cmd, 15)
    if res: return res
    res = _run_pytubefix_probe()
    if res: return res
    _warp_px = os.environ.get('WARP_SOCKS_PROXY', '').strip()
    if _warp_px:  # warp_probe_added
        res = _run_yt_probe(['yt-dlp', *_yt_js_args(), '--proxy', _warp_px, '--no-playlist', '--dump-json', '--no-download', '--no-warnings', '--ignore-no-formats-error', video_url], 20)
        if res: return res
    res = _run_yt_probe(tsuite_cmd, 18)
    if res: return res
    if not fresh_ci and cookie_cmd:
        res = _run_yt_probe(cookie_cmd, 18)
        if res: return res
    return None


def get_candidate_videos(target_channels, posted_keys, fresh_hours=72.0, min_raw_dur=600.0, max_raw_dur=14100.0, probe_ytdlp=True, feed_ids_map=None, label='Manhwa'):
    """Scans channel RSS feeds; handles non-daily upload schedules by falling back across full feeds."""
    feed_ids_map = feed_ids_map if feed_ids_map is not None else CHANNEL_FEED_IDS
    print(f'📡 Scanning {len(target_channels)} {label} RSS feeds (Priority window: <={fresh_hours}h, fallback: all unposted)...')
    now_utc = datetime.now(timezone.utc)

    def fetch_channel_feed(ch_url):
        clean = ch_url.replace('/videos', '')
        cid = feed_ids_map.get(clean)
        if not cid:
            return []
        feed_url = f'https://www.youtube.com/feeds/videos.xml?channel_id={cid}'
        videos = []
        rss_ok = False
        for attempt in range(3):
            try:
                rf = requests.get(feed_url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=12)
                if rf.status_code == 200 and rf.content.strip().startswith(b'<'):
                    root = ET.fromstring(rf.content)
                    ns = {'atom': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015', 'media': 'http://search.yahoo.com/mrss/'}
                    for e in root.findall('atom:entry', ns)[:15]:
                        t_el = e.find('atom:title', ns)
                        v_el = e.find('yt:videoId', ns)
                        p_el = e.find('atom:published', ns)
                        if t_el is None or v_el is None or p_el is None:
                            continue
                        t = (t_el.text or '').strip()
                        vid = (v_el.text or '').strip()
                        pub = (p_el.text or '').strip()
                        if '#short' in t.lower():
                            continue
                        dt = datetime.fromisoformat(pub)
                        diff_h = (now_utc - dt).total_seconds() / 3600.0
                        views = 0
                        stat = e.find('.//media:statistics', ns)
                        if stat is not None:
                            try: views = int(stat.attrib.get('views', 0))
                            except Exception: pass
                        v_url = f'https://www.youtube.com/watch?v={vid}'
                        if is_video_already_posted(v_url, t, posted_keys):
                            continue
                        videos.append({'url': v_url, 'video_id': vid, 'title': t, 'description': '', 'duration': 0.0, 'published': pub, 'hours_ago': diff_h, 'views': views, 'channel': clean})
                    rss_ok = True
                    break
            except Exception:
                pass
            time.sleep(0.9 * (attempt + 1))
        if not rss_ok:
            try:
                p = subprocess.run(['yt-dlp', '--flat-playlist', '--playlist-items', '1-10', '--dump-json', '--no-warnings', f'{clean}/videos'], capture_output=True, text=True, timeout=25)
                for line in p.stdout.splitlines():
                    try:
                        d = json.loads(line)
                        vid = (d.get('id') or '').strip()
                        t = (d.get('title') or '').strip()
                        if not vid or not t or '#short' in t.lower():
                            continue
                        v_url = f'https://www.youtube.com/watch?v={vid}'
                        if is_video_already_posted(v_url, t, posted_keys):
                            continue
                        dur_flat = float(d.get('duration') or 0.0)
                        desc_flat = str(d.get('description') or '').strip()
                        views = int(d.get('view_count') or 0)
                        videos.append({'url': v_url, 'video_id': vid, 'title': t, 'description': desc_flat, 'duration': dur_flat, 'published': '', 'hours_ago': 48.0, 'views': views, 'channel': clean})
                    except Exception:
                        pass
            except Exception:
                pass
        return videos

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(fetch_channel_feed, target_channels))

    all_unposted = [v for sub in results for v in sub]
    fresh_pool = sorted([v for v in all_unposted if v['hours_ago'] <= fresh_hours], key=lambda x: x['views'], reverse=True)
    older_pool = sorted([v for v in all_unposted if v['hours_ago'] > fresh_hours], key=lambda x: x['views'], reverse=True)
    ordered_pool = fresh_pool + older_pool
    print(f'📊 Unposted pool: {len(fresh_pool)} within {fresh_hours}h + {len(older_pool)} older RSS entries.')

    # Filter obvious duration mismatches from flat-playlist without hammering YouTube watch pages!
    filtered_pool = []
    for cand in ordered_pool:
        dur_f = float(cand.get('duration') or 0.0)
        if dur_f > 0 and (dur_f < min_raw_dur or (max_raw_dur > 0 and dur_f > max_raw_dur)):
            continue
        filtered_pool.append(cand)
    print(f'⚡ Zero-spam candidate pool ready: {len(filtered_pool)} videos (probing deferred to download shot so cookies/IP stay unflagged!).')
    return filtered_pool[:15]


def download_youtube_thumbnail(video_id, save_path):
    for res_name in ['maxresdefault.jpg', 'sddefault.jpg', 'hqdefault.jpg']:
        url = f'https://i.ytimg.com/vi/{video_id}/{res_name}'
        try:
            r = requests.get(url, timeout=10)
            if r.status_code == 200 and len(r.content) > 5000:
                with open(save_path, 'wb') as f:
                    f.write(r.content)
                print(f'✓ Downloaded HD YouTube thumbnail ({res_name}, {len(r.content)/1024:.0f} KB)')
                return str(save_path)
        except Exception:
            pass
    return None


def download_hd_via_cascade(video_url, out_full_path, cookie_path=None, min_bytes=500000, max_section_s=None):
    """Downloads <=1080p MP4 (first 40m section via yt-dlp when source >40m, full when <=40m)."""
    out_p = Path(out_full_path)
    fresh_ci = bool(os.environ.get('YT_COOKIES_TXT', '').strip()) and os.environ.get('LOCAL_PC_MODE') != '1'
    has_cookie = bool(cookie_path and Path(cookie_path).exists())
    sec_args = ['--download-sections', f'*00:00:00-00:{int(max_section_s)//60:02d}:{int(max_section_s)%60:02d}'] if max_section_s else []

    def _valid(p=out_p):
        return p.exists() and p.stat().st_size >= min_bytes

    def _run_yt_dl(label, extra_args, timeout_s=3600):
        try:
            cmd = [
                'yt-dlp', '--no-playlist', '--no-warnings', '--newline', '--progress',
                '--continue', '--part', '--retries', '20', '--fragment-retries', '20',
                '--concurrent-fragments', '2', '--http-chunk-size', '10M', '--socket-timeout', '30',
                *_yt_js_args(), *extra_args,
                '-f', 'bv*[vcodec^=avc1][height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b/best',
                '--write-info-json', '--no-clean-info-json',
                '--merge-output-format', 'mp4', '-o', str(out_p), video_url
            ]
            p = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding='utf-8', errors='replace', bufsize=1
            )
            last_p_t = 0.0
            last_line = ''
            t_start = time.time()
            assert p.stdout is not None
            for raw_ln in p.stdout:
                ln = raw_ln.strip()
                if not ln:
                    continue
                if ln.startswith('[download]') and '%' in ln:
                    now_t = time.time()
                    if '100%' in ln or (now_t - last_p_t) >= 1.5:
                        last_p_t = now_t
                        print(ln, flush=True)
                elif 'ERROR:' in ln or 'Got error:' in ln or 'Merging formats' in ln or 'Destination:' in ln:
                    last_line = ln
                    if 'Merging formats' in ln or 'ERROR:' in ln:
                        print(f'ℹ️ yt-dlp[{label}] {ln[:160]}', flush=True)
                if (time.time() - last_p_t) > 240 and last_p_t > 0:
                    p.kill()
                    raise subprocess.TimeoutExpired(cmd, 240)
                if (time.time() - t_start) > timeout_s:
                    p.kill()
                    raise subprocess.TimeoutExpired(cmd, timeout_s)
            p.wait(timeout=30)
            if _valid():
                print(f'✓ Downloaded full video via yt-dlp[{label}] ({out_p.stat().st_size/(1024*1024):.1f} MB)', flush=True)
                return str(out_p)
            if last_line:
                print(f'⚠️ yt-dlp[{label}] note: {last_line[:140]}', flush=True)
        except Exception as e:
            print(f'⚠️ yt-dlp[{label}] exc: {str(e)[:120]}', flush=True)
        return None

    def _run_pytubefix_dl():
        try:
            from pytubefix import YouTube
            v_tmp = out_p.parent / f'_ptv_{int(time.time())}.mp4'
            a_tmp = out_p.parent / f'_pta_{int(time.time())}.m4a'
            for cl in ('ANDROID_VR', 'IOS', 'MWEB', 'WEB', 'ANDROID_CREATOR', 'ANDROID'):
                try:
                    for p in (v_tmp, a_tmp, out_p):
                        if p.exists(): p.unlink()
                    yt = YouTube(video_url, client=cl, use_po_token=(cl in ('WEB', 'MWEB')))
                    v_stream = (
                        yt.streams.filter(adaptive=True, file_extension='mp4', res='1080p').first()
                        or yt.streams.filter(adaptive=True, file_extension='mp4', res='720p').first()
                        or yt.streams.filter(adaptive=True, file_extension='mp4', res='480p').first()
                        or yt.streams.filter(progressive=True, file_extension='mp4').order_by('resolution').desc().first()
                    )
                    if not v_stream: continue
                    if v_stream.is_progressive:
                        v_stream.download(output_path=str(out_p.parent), filename=out_p.name)
                    else:
                        a_stream = (
                            yt.streams.filter(only_audio=True, mime_type='audio/mp4').order_by('abr').desc().first()
                            or yt.streams.filter(only_audio=True).order_by('abr').desc().first()
                        )
                        if not a_stream: continue
                        v_stream.download(output_path=str(out_p.parent), filename=v_tmp.name)
                        a_stream.download(output_path=str(out_p.parent), filename=a_tmp.name)
                        subprocess.run(['ffmpeg', '-y', '-i', str(v_tmp), '-i', str(a_tmp), '-c:v', 'copy', '-c:a', 'aac', str(out_p)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if _valid():
                        print(f'✓ Downloaded full video via pytubefix[{cl}] ({out_p.stat().st_size/(1024*1024):.1f} MB)')
                        return str(out_p)
                except Exception as e:
                    print(f'⚠️ pytubefix[{cl}] note: {str(e)[:120]}')
                finally:
                    for p in (v_tmp, a_tmp):
                        if p.exists():
                            try: p.unlink()
                            except Exception: pass
        except Exception as e:
            print(f'⚠️ pytubefix init note: {e}')
        return None

    if has_cookie:
        if sec_args:
            res = _run_yt_dl('cookies+40m', [*sec_args, '--cookies', str(cookie_path), '--remote-components', 'ejs:github'])
            if res: return res
        res = _run_yt_dl('cookies+ejs', ['--cookies', str(cookie_path), '--remote-components', 'ejs:github'])
        if res: return res
        if sec_args:
            res = _run_yt_dl('cookies+safari+40m', [*sec_args, '--cookies', str(cookie_path), '--remote-components', 'ejs:github', '--extractor-args', 'youtube:player_client=web_safari,web'])
            if res: return res
        res = _run_yt_dl('cookies+safari', ['--cookies', str(cookie_path), '--remote-components', 'ejs:github', '--extractor-args', 'youtube:player_client=web_safari,web'])
        if res: return res
    if sec_args:
        res = _run_yt_dl('clean+40m', [*sec_args])
        if res: return res
    res = _run_yt_dl('clean', [])
    if res: return res
    _warp_px = os.environ.get('WARP_SOCKS_PROXY', '').strip()
    if _warp_px:
        if has_cookie:
            res = _run_yt_dl('warp+cookies', ['--proxy', _warp_px, '--cookies', str(cookie_path), '--remote-components', 'ejs:github'])
            if res: return res
        res = _run_yt_dl('warp+clean', ['--proxy', _warp_px])
        if res: return res
    # 2026 Hard Anti-Bot Strategy: BotGuard PO-Token + modern fallback clients
    res = _run_yt_dl('pot+mweb_tv_embed', [
        '--extractor-args', 'youtubepot-bgutilhttp:base_url=http://127.0.0.1:4416',
        '--extractor-args', 'youtube:player_client=mweb,tv_downgraded,web_embedded',
    ])
    if res: return res
    if _warp_px:
        res = _run_yt_dl('warp+pot+mweb_tv', [
            '--proxy', _warp_px,
            '--extractor-args', 'youtubepot-bgutilhttp:base_url=http://127.0.0.1:4416',
            '--extractor-args', 'youtube:player_client=mweb,tv_downgraded,web_embedded',
        ])
        if res: return res
    res = _run_pytubefix_dl()
    if res: return res
    if sec_args:
        res = _run_yt_dl('android_testsuite+40m', [*sec_args, '--extractor-args', 'youtube:player_client=android_testsuite'])
        if res: return res
    res = _run_yt_dl('android_testsuite', ['--extractor-args', 'youtube:player_client=android_testsuite'])
    if res: return res
    _new_px = rotate_warp_proxy()
    if _new_px:
        res = _run_yt_dl('warp_rotated+clean', ['--proxy', _new_px])
        if res: return res
        if has_cookie:
            res = _run_yt_dl('warp_rotated+cookies', ['--proxy', _new_px, '--cookies', str(cookie_path), '--remote-components', 'ejs:github'])
            if res: return res
    return None


def get_video_fps(video_path):
    try:
        out = subprocess.check_output(
            ['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=r_frame_rate', '-of', 'default=noprint_wrappers=1:nokey=1', str(video_path)],
            text=True, timeout=15
        ).strip()
        if '/' in out:
            num, den = out.split('/', 1)
            fps = float(num) / max(1.0, float(den))
            if 10.0 <= fps <= 120.0:
                return f'{fps:.3f}'
    except Exception:
        pass
    return '30'


def render_anime_9x16_full_thumb(raw_vid, out_final, thumb_img_path=None, max_dur_s=None):
    """
    Crisp 1080x1920 Full HD 9:16 single-pass render (Full Video, No Cut):
    - FULL start-to-end length (never truncated)
    - NO mirror (NO hflip)
    - 20% zoom centered (720x404 at y=438)
    - ZERO captions / ZERO text / ZERO heavy filters
    - Top (1080x656) & Bottom (1080x656) completely filled with full edge-to-edge thumbnail
    """
    print('🎨 Rendering Full HD 1080x1920 9:16 Full Video (No Cut, 20% Zoom, No Mirror, Zero Captions)...')
    t0 = time.time()
    src_fps = get_video_fps(raw_vid)
    cap_args = ['-t', str(int(max_dur_s))] if max_dur_s else []

    if thumb_img_path and os.path.exists(thumb_img_path) and os.path.getsize(thumb_img_path) > 5000:
        bg_png = str(WORK_DIR / '_canvas_bg.png')
        bg_flt = (
            '[0:v]scale=1080:656:force_original_aspect_ratio=increase:flags=bicubic,'
            'crop=1080:656,setsar=1,split=2[top][bot];'
            'color=c=black:s=1080x608[mid];'
            '[top][mid][bot]vstack=inputs=3,format=yuv420p'
        )
        subprocess.run(['ffmpeg', '-y', '-i', thumb_img_path, '-filter_complex', bg_flt, '-frames:v', '1', bg_png], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        flt = (
            '[0:v]scale=1296:730:force_original_aspect_ratio=increase:flags=bicubic,crop=1080:608,setsar=1[vid];'
            '[1:v][vid]overlay=0:656:repeatlast=1,format=yuv420p[vout]'
        )
        cmd = [
            'ffmpeg', '-y', '-i', raw_vid, '-i', bg_png,
            *cap_args,
            '-filter_complex', flt, '-map', '[vout]', '-map', '0:a?',
            '-c:v', 'libx264', '-preset', 'superfast', '-crf', '19', '-maxrate', '4500k', '-bufsize', '9000k', '-threads', '0',
            '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', '-shortest', out_final
        ]
    else:
        vf = 'scale=1296:730:force_original_aspect_ratio=increase:flags=bicubic,crop=1080:608,setsar=1,pad=1080:1920:0:656:color=black,format=yuv420p'
        cmd = [
            'ffmpeg', '-y', '-i', raw_vid, *cap_args, '-vf', vf,
            '-c:v', 'libx264', '-preset', 'superfast', '-crf', '19', '-maxrate', '4500k', '-bufsize', '9000k', '-threads', '0',
            '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', out_final
        ]

    _run_ffmpeg_live(cmd, src_hint=raw_vid)
    elapsed = time.time() - t0
    print(f'🎉 Final 9:16 Video Ready in {elapsed:.1f}s: {out_final} ({os.path.getsize(out_final)/(1024*1024):.1f} MB)')
    return out_final


def render_cshow_9x16_zoom15(raw_vid, out_final, max_dur_s=None):
    """
    Exact user rule for C-Show (English Manhwa/Anime Recap):
      - Aspect ratio: 1080x1920 (9:16 Full HD)
      - NO top/bottom thumbnail, NO captions/text, NO mirror
      - 15% Zoom (1242x700 -> 1080x608) centered on pure black 1080x1920 frame (y=656)
      - Full start-to-end video length
    """
    print('🎬 Rendering C-Show English Full HD 1080x1920 9:16 (No Thumbnails, 15% Zoom Centered, Full Length)...')
    t0 = time.time()
    cap_args = ['-t', str(int(max_dur_s))] if max_dur_s else []
    vf = (
        'scale=1242:700:force_original_aspect_ratio=increase:flags=bicubic,'
        'crop=1080:608,setsar=1,pad=1080:1920:0:656:color=black,format=yuv420p'
    )
    cmd = [
        'ffmpeg', '-y', '-i', raw_vid, *cap_args, '-vf', vf,
        '-c:v', 'libx264', '-preset', 'superfast', '-crf', '19',
        '-maxrate', '4500k', '-bufsize', '9000k', '-threads', '0',
        '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', out_final
    ]
    subprocess.run(cmd, check=True)
    elapsed = time.time() - t0
    print(f'🎉 C-Show 9:16 Video Ready in {elapsed:.1f}s: {out_final} ({os.path.getsize(out_final)/(1024*1024):.1f} MB)')
    return out_final


def compute_next_schedule_ts(target_utc_hm, min_lead_min=15, live_grace_hours=0.0):
    """
    Computes the target Unix timestamp for Meta's scheduled_publish_time.
    - Checks today's UTC slot: if now is still >= min_lead_min BEFORE today's slot -> schedules for today's slot.
    - If today's slot passed within `live_grace_hours` -> returns None (publish live right away).
    - Otherwise schedules for next day's target UTC slot (guaranteeing Meta's [10m, 6mo] window).
    """
    th, tm = target_utc_hm
    now_utc = datetime.now(timezone.utc)
    candidate = now_utc.replace(hour=th, minute=tm, second=0, microsecond=0)
    diff_s = (candidate - now_utc).total_seconds()
    if diff_s >= min_lead_min * 60:
        return int(candidate.timestamp())
    if live_grace_hours > 0 and (-live_grace_hours * 3600) <= diff_s < min_lead_min * 60:
        return None
    while (candidate - now_utc).total_seconds() < min_lead_min * 60:
        candidate += timedelta(days=1)
    return int(candidate.timestamp())


def upload_to_facebook_chunked(video_path, page_id, page_token, title, description, scheduled_ts=None):
    if not page_id or not page_token or str(page_id).startswith('YOUR_'):
        print('ℹ️ Facebook Page credentials are still placeholders. Rendered video is clean and ready once Page ID & Token are added.')
        return None
    fb_url = f'https://graph.facebook.com/v20.0/{page_id}/videos'
    file_size = os.path.getsize(video_path)
    print(f'🚀 Uploading {file_size/(1024*1024):.1f} MB full video via 15 MB Resumable Chunked Protocol...')
    sc_start, res_start = _safe_fb_json_post(fb_url, data={'upload_phase': 'start', 'file_size': file_size, 'access_token': page_token}, timeout=45, retries=5, label='FB Start')
    if sc_start != 200 or 'upload_session_id' not in res_start:
        print(f'⚠️ Facebook start error: {res_start}')
        return None

    session_id = res_start['upload_session_id']
    video_id = res_start['video_id']
    start_offset = int(res_start.get('start_offset', 0))
    chunk_size = 15 * 1024 * 1024

    with open(video_path, 'rb') as f:
        while start_offset < file_size:
            f.seek(start_offset)
            chunk = f.read(chunk_size)
            sc_t, res_t = _safe_fb_json_post(
                fb_url,
                data={'upload_phase': 'transfer', 'upload_session_id': session_id, 'start_offset': start_offset, 'access_token': page_token},
                files={'video_file_chunk': ('chunk.mp4', chunk, 'application/octet-stream')},
                timeout=240,
                retries=5,
                label=f'FB Chunk @{start_offset}',
            )
            if sc_t != 200 or 'error' in res_t:
                print(f'❌ Transfer error at {start_offset}: {res_t}')
                return None
            start_offset = int(res_t.get('start_offset', start_offset + len(chunk)))
            print(f'  • Upload progress: {min(100.0, start_offset / file_size * 100.0):.1f}%')

    fin_payload = {
        'upload_phase': 'finish',
        'upload_session_id': session_id,
        'title': title,
        'description': description,
        'access_token': page_token,
    }
    now_ts = int(time.time())
    if scheduled_ts and int(scheduled_ts) >= now_ts + 660:
        fin_payload['published'] = 'false'
        fin_payload['scheduled_publish_time'] = str(int(scheduled_ts))
        sched_str = datetime.fromtimestamp(int(scheduled_ts), tz=timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
        print(f'⏰ Scheduling video on Facebook for: {sched_str}')
        _, r_fin = _safe_fb_json_post(fb_url, data=fin_payload, timeout=90, retries=5, label='FB Finish Sched')
        if not r_fin.get('success'):
            print(f'⚠️ Scheduled publish warning ({r_fin}); falling back to immediate publish...')
            fin_payload.pop('published', None)
            fin_payload.pop('scheduled_publish_time', None)
            _, r_fin = _safe_fb_json_post(fb_url, data=fin_payload, timeout=90, retries=5, label='FB Finish Live')
    else:
        _, r_fin = _safe_fb_json_post(fb_url, data=fin_payload, timeout=90, retries=5, label='FB Finish Live')

    if r_fin.get('success'):
        print(f'🎉 Published/Scheduled on Facebook: https://www.facebook.com/{video_id}')
        return video_id
    print(f'⚠️ Facebook finish warning: {r_fin}')
    return None


def send_email_alert(subject, body):
    try:
        msg = MIMEText(body)
        msg['Subject'] = subject
        msg['From'] = ALERT_GMAIL
        msg['To'] = ALERT_GMAIL
        with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=20) as srv:
            srv.login(ALERT_GMAIL, ALERT_GMAIL_PASS)
            srv.sendmail(ALERT_GMAIL, [ALERT_GMAIL], msg.as_string())
        print(f'📧 Sent Gmail notification to {ALERT_GMAIL}: {subject}')
    except Exception as e:
        print(f'⚠️ Gmail alert note: {e}')


def send_failure_alert(subject, body):
    send_email_alert(subject, body)


def get_existing_fb_scheduled_ts(page_id, page_token):
    taken = []
    if not page_id or not page_token or str(page_id).startswith('YOUR_'):
        return taken
    try:
        url = f'https://graph.facebook.com/v20.0/{page_id}/scheduled_posts?fields=scheduled_publish_time&limit=100&access_token={page_token}'
        r = requests.get(url, timeout=15)
        if (r.text or '').strip().startswith('{'):
            for item in r.json().get('data', []):
                ts = item.get('scheduled_publish_time')
                if ts:
                    taken.append(int(ts))
    except Exception as e:
        print(f'⚠️ Existing scheduled_posts check note: {e}')
    return taken


def pick_next_publish_slot(slots_utc, slot_idx, reserved_ts, existing_sched_ts=None, min_lead_min=15, min_gap_hours=4.0, now_utc=None):
    """
    Picks a distinct future Unix timestamp across daily UTC slots so 2 videos from the SAME run
    are NEVER published together (always >= min_gap_hours apart and >= min_lead_min from now).
    """
    now_dt = now_utc or datetime.now(timezone.utc)
    taken = [int(t) for t in (reserved_ts or [])] + [int(t) for t in (existing_sched_ts or [])]
    min_gap_s = int(min_gap_hours * 3600)
    candidates = []
    for day_off in range(7):
        base = (now_dt + timedelta(days=day_off)).replace(second=0, microsecond=0)
        for idx_s, (hh, mm) in enumerate(slots_utc):
            cand_dt = base.replace(hour=int(hh), minute=int(mm))
            cand_ts = int(cand_dt.timestamp())
            if (cand_ts - int(now_dt.timestamp())) < min_lead_min * 60:
                continue
            candidates.append((day_off, idx_s, cand_ts))
    candidates.sort(key=lambda x: x[2])
    # First prefer matching slot_idx on earliest day with no collision
    for _, idx_s, cand_ts in candidates:
        if idx_s != (slot_idx % len(slots_utc)):
            continue
        if all(abs(cand_ts - t) >= min_gap_s for t in taken):
            return cand_ts
    # Fallback to earliest non-colliding slot across all slots
    for _, _, cand_ts in candidates:
        if all(abs(cand_ts - t) >= min_gap_s for t in taken):
            return cand_ts
    return candidates[0][2] if candidates else int(now_dt.timestamp()) + 3600



def _run_ffmpeg_live(cmd, src_hint=None, total_dur_s=0.0):
    """Runs ffmpeg with -progress pipe:1 and prints live [render] % every 2s."""
    dur = float(total_dur_s or 0.0)
    if dur <= 0 and src_hint and os.path.exists(src_hint):
        try:
            _out = subprocess.check_output(
                ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', str(src_hint)],
                text=True, timeout=15
            ).strip()
            dur = float(_out)
        except Exception:
            dur = 0.0
    # Inject -progress pipe:1 -nostats -loglevel error right before output file
    prog_cmd = list(cmd[:-1]) + ['-progress', 'pipe:1', '-nostats', '-loglevel', 'error', cmd[-1]]
    p = subprocess.Popen(
        prog_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding='utf-8',
        errors='replace',
        bufsize=1,
    )
    last_t = 0.0
    out_ms = 0
    spd = ''
    def _fmt(sec):
        sec = max(0, int(sec))
        m, s = divmod(sec, 60)
        h, m = divmod(m, 60)
        return f'{h}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'
    assert p.stdout is not None
    for ln in p.stdout:
        ln = ln.strip()
        if ln.startswith('out_time_us='):
            try: out_ms = int(ln.split('=', 1)[1]) // 1000
            except Exception: pass
        elif ln.startswith('out_time_ms='):
            try: out_ms = int(ln.split('=', 1)[1]) // 1000
            except Exception: pass
        elif ln.startswith('speed='):
            spd = ln.split('=', 1)[1].strip()
        elif ln.startswith('progress='):
            now_t = time.time()
            cur_s = out_ms / 1000.0
            done_flag = ln.endswith('end')
            if done_flag or (now_t - last_t) >= 2.0:
                last_t = now_t
                if dur > 0:
                    pct = 100.0 if done_flag else min(99.9, (cur_s / dur) * 100.0)
                    print(f'[render] {pct:.1f}% ({_fmt(cur_s)} / {_fmt(dur)}) speed={spd or "..."}', flush=True)
                else:
                    print(f'[render] {_fmt(cur_s)} speed={spd or "..."}', flush=True)
    stderr_txt = p.stderr.read() if p.stderr else ''
    rc = p.wait()
    if rc != 0:
        raise subprocess.CalledProcessError(rc, cmd, stderr=stderr_txt)

# --- CELL 4 ---
# 🚀 Step 4: Dedicated Daily Batch — Shadow Panels Hindi (2 Distinct Videos/Run -> 2:00 PM IST & 7:30 PM IST)
for _old in WORK_DIR.glob('*'):
    if _old.is_file() and _old.suffix in ('.mp4', '.part', '.jpg', '.png', '.m4a', '.json'):
        if _old.name != LOCAL_HISTORY_FILE.name:
            try: _old.unlink()
            except Exception: pass

def _safe_rm(p):
    try:
        if p and os.path.exists(p):
            os.remove(p)
    except Exception:
        pass

def _log_disk(tag):
    try:
        _du = shutil.disk_usage(WORK_DIR)
        print(f'💾 Disk [{tag}]: {_du.free / (1024**3):.2f} GB free / {_du.total / (1024**3):.2f} GB total')
    except Exception:
        pass

print(f'⚔️ STARTING DAILY BATCH ({BATCH_VIDEO_COUNT}x): Shadow Panels Hindi (Full Video + Thumbnails -> 2:00 PM & 7:30 PM IST)')
_log_disk('Start')

uploaded_count = 0
reserved_ts = []
existing_sched_ts = get_existing_fb_scheduled_ts(FB_PAGE_ID, FB_PAGE_ACCESS_TOKEN)
used_ids = set()

try:
    posted_keys, history_records = load_master_posted_history(
        FB_PAGE_ID, FB_PAGE_ACCESS_TOKEN,
        history_path=GITHUB_HISTORY_PATH, local_file=LOCAL_HISTORY_FILE, label='Shadow Panels Hindi'
    )
    candidates = get_candidate_videos(
        TARGET_CHANNELS, posted_keys,
        fresh_hours=FRESH_HOURS_WINDOW,
        min_raw_dur=MIN_RAW_DURATION_S,
        probe_ytdlp=True,
        feed_ids_map=CHANNEL_FEED_IDS,
        label='Shadow Panels Hindi'
    )

    for batch_idx in range(BATCH_VIDEO_COUNT):
        raw_source = str(WORK_DIR / f'manhwa_raw_{batch_idx+1}.mp4')
        thumb_source = str(WORK_DIR / f'manhwa_thumb_{batch_idx+1}.jpg')
        bg_source = str(WORK_DIR / '_canvas_bg.png')
        final_video = str(WORK_DIR / f'manhwa_final_{batch_idx+1}.mp4')
        print(f'\n' + '=' * 70)
        print(f'⚔️ SHADOW PANELS BATCH VIDEO #{batch_idx+1}/{BATCH_VIDEO_COUNT}')
        print('=' * 70)
        _log_disk(f'Before #{batch_idx+1}')

        try:
            avail = [c for c in candidates if c.get('video_id') not in used_ids and not is_video_already_posted(c.get('url'), c.get('title'), posted_keys)]
            selected = None
            for cand in avail[:6]:
                print(f'\n🎯 Trying Hindi #{batch_idx+1}: {cand["title"]} (Full source {(cand.get("duration") or 0)/60:.1f}m, {cand["views"]:,} views)')
                if download_hd_via_cascade(cand['url'], raw_source, cookie_path=COOKIE_PATH, max_section_s=None):
                    _ij = Path(raw_source + '.info.json')
                    if not _ij.exists():
                        _ij = Path(raw_source).with_suffix('.info.json')
                    if _ij.exists():
                        try:
                            _im = json.loads(_ij.read_text(encoding='utf-8'))
                            if _im.get('title'): cand['title'] = str(_im['title']).strip()
                            if _im.get('description'): cand['description'] = str(_im['description']).strip()
                            if _im.get('duration'): cand['duration'] = float(_im['duration'])
                        except Exception: pass
                        _safe_rm(str(_ij))
                    if not cand.get('duration'):
                        try:
                            _d = subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1', raw_source], text=True, timeout=15).strip()
                            cand['duration'] = float(_d)
                        except Exception: cand['duration'] = 0.0
                    if cand['duration'] and cand['duration'] < MIN_RAW_DURATION_S:
                        print(f'⚠️ Too short ({cand["duration"]/60:.1f}m < {MIN_RAW_DURATION_S/60:.0f}m); skipping...')
                        used_ids.add(cand['video_id'])
                        _safe_rm(raw_source); continue
                    selected = cand
                    used_ids.add(cand['video_id'])
                    break
                used_ids.add(cand['video_id'])
                print('⚠️ Failed to download Hindi candidate; trying next...'); time.sleep(4)

            if not selected:
                print(f'⚠️ No valid downloadable candidate left for Hindi video #{batch_idx+1}.')
                break

            dl_thumb = download_youtube_thumbnail(selected['video_id'], thumb_source)
            render_anime_9x16_full_thumb(raw_source, final_video, thumb_img_path=dl_thumb, max_dur_s=None)
            for tmp_p in (raw_source, thumb_source, bg_source):
                _safe_rm(tmp_p)

            fb_title = selected['title'][:100]
            fb_desc = f"{selected['title']}\n\n#Manhwa #ManhwaRecap #ShadowPanelsHindi #HindiStory #AnimeExplain"
            hindi_sched_ts = pick_next_publish_slot(
                TARGET_UTC_SLOTS, batch_idx, reserved_ts,
                existing_sched_ts=existing_sched_ts, min_lead_min=15, min_gap_hours=4.0
            )
            fb_vid = upload_to_facebook_chunked(final_video, FB_PAGE_ID, FB_PAGE_ACCESS_TOKEN, fb_title, fb_desc, scheduled_ts=hindi_sched_ts)

            if fb_vid:
                uploaded_count += 1
                reserved_ts.append(int(hindi_sched_ts))
                existing_sched_ts.append(int(hindi_sched_ts))
                posted_keys.add(selected['video_id'].lower())
                posted_keys.add(norm_title_key(fb_title))
                save_posted_record(
                    history_records, selected, fb_vid,
                    history_path=GITHUB_HISTORY_PATH, local_file=LOCAL_HISTORY_FILE, commit_prefix='anime-explain'
                )
                out_len_label = f"{selected['duration']/60:.1f}m (Full Video, No Cut)"
                now_ist = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime('%d %B %Y, %I:%M %p IST')
                sched_ist = datetime.fromtimestamp(hindi_sched_ts, tz=timezone(timedelta(hours=5, minutes=30))).strftime('%d %b %Y, %I:%M %p IST')
                sched_note = f'Scheduled -> {sched_ist}'
                send_email_alert(
                    f"✅ [Shadow Panels Hindi #{batch_idx+1}/{BATCH_VIDEO_COUNT}] {sched_note}",
                    f"Page: Shadow Panels Hindi ({FB_PAGE_ID})\n"
                    f"Time: {now_ist}\n"
                    f"Title: {selected['title']}\n"
                    f"Length: {out_len_label}\n"
                    f"Facebook Video: https://www.facebook.com/{fb_vid}\n"
                )
            elif FB_PAGE_ID and not str(FB_PAGE_ID).startswith('YOUR_'):
                send_failure_alert(f'🚨 [Shadow Panels Hindi #{batch_idx+1}] Facebook Upload Failed!', f"Video rendered cleanly but FB upload failed for {selected['title']}")
        except Exception as b_exc:
            print(f'❌ Shadow Panels Hindi #{batch_idx+1} Error (isolated): {b_exc}')
            send_failure_alert(f'🚨 [Shadow Panels Hindi #{batch_idx+1}] Exception!', str(b_exc))
        finally:
            for tmp_p in (raw_source, thumb_source, bg_source, final_video):
                _safe_rm(tmp_p)
            _log_disk(f'After #{batch_idx+1}')

    print(f'\n✅ [Shadow Panels Hindi Daily Batch Complete] Uploaded/Scheduled {uploaded_count}/{BATCH_VIDEO_COUNT} videos!')
    try:
        Path('job_result.json').write_text(json.dumps({'page': 'Shadow Panels Hindi', 'uploaded': uploaded_count, 'target': BATCH_VIDEO_COUNT}), encoding='utf-8')
    except Exception:
        pass
    if uploaded_count == 0:
        send_failure_alert('🚨 [Shadow Panels Hindi] Pipeline Failed!', 'No valid downloadable Manhwa candidate completed!')
        sys.exit(2)
    elif uploaded_count < BATCH_VIDEO_COUNT:
        send_email_alert(f'⚠️ [Shadow Panels Hindi] Partial Batch ({uploaded_count}/{BATCH_VIDEO_COUNT})', f'Scheduled {uploaded_count}/{BATCH_VIDEO_COUNT} videos. Check Kaggle log.')
except Exception as exc:
    print(f'❌ Shadow Panels Hindi Fatal Error: {exc}')
    send_failure_alert('🚨 [Shadow Panels Hindi] Exception!', str(exc))
finally:
    _log_disk('Done')
