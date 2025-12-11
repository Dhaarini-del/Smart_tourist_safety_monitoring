from flask import Flask, render_template, request, redirect, url_for, session, jsonify, g, abort, flash
import sqlite3
import hashlib
import time
import math
from functools import wraps
from datetime import datetime
import requests
import os
import random 
import logging

# --- Logging Configuration ---
logging.basicConfig(level=logging.DEBUG)
# --- END Logging Configuration ---

DB = 'tourist_safety.db'
# WARNING: In a production app, the secret key and API key must be secured.
SECRET_KEY = os.environ.get('FLASK_SECRET_KEY') or 'replace-with-your-secret-key'
GOOGLE_API_KEY = 'AIzaSyCQvvckqJeKleFTgX6bkozItYfgoh5sVmQ' # User provided key

app = Flask(__name__)
app.secret_key = SECRET_KEY

# Cache busting for static files
@app.context_processor
def override_url_for():
    return dict(url_for=dated_url_for)

def dated_url_for(endpoint, **values):
    if endpoint == 'static':
        filename = values.get('filename', None)
        if filename:
            file_path = os.path.join(app.root_path, endpoint, filename)
            try:
                values['q'] = int(os.stat(file_path).st_mtime)
            except OSError:
                pass
    return url_for(endpoint, **values)

# ---------------- Template Filters ----------------
@app.template_filter('datetimeformat')
def datetimeformat(value):
    # Handles both Unix timestamp (int) and Python datetime objects
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    try:
        return datetime.fromtimestamp(int(value)).strftime('%Y-%m-%d %H:%M:%S')
    except:
        return 'N/A'

@app.template_filter('dateonlyformat')
def dateonlyformat(value):
    # Handles both YYYY-MM-DD string and Python date/datetime object
    if isinstance(value, datetime):
        return value.strftime('%B %d, %Y')
    try:
        # Assumes value is a string 'YYYY-MM-DD'
        return datetime.strptime(str(value), '%Y-%m-%d').strftime('%B %d, %Y')
    except:
        return 'N/A'

@app.template_filter('truncate')
def truncate_filter(s, length=255, killwords=False, end='...'):
    """Truncates a string to a specified length."""
    if len(s) <= length:
        return s
    
    if killwords:
        return s[:length] + end
    
    # Try to find a space before the cut-off
    space = s.rfind(' ', 0, length)
    if space == -1:
        return s[:length] + end
    
    return s[:space] + end

# ---------------- Database Helpers ----------------
def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DB)
        # Use sqlite3.Row for access by name (e.g., row['name']), we convert to dict later for JSON safety
        db.row_factory = sqlite3.Row 
    return db

def query_db(query, args=(), one=False, commit=False):
    cur = get_db().execute(query, args)
    if commit:
        get_db().commit()
        cur.close()
        return None
    
    rv_rows = cur.fetchall()
    cur.close()

    # FIX for TypeError: Convert Row objects to standard dicts globally
    rv_dicts = [dict(row) for row in rv_rows]
    
    return (rv_dicts[0] if rv_dicts else None) if one else rv_dicts

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

# ---------------- Initialization ----------------
def init_db():
    with app.app_context():
        db = get_db()
        db.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, email TEXT UNIQUE,
            password_hash TEXT,
            digital_id TEXT,
            role TEXT DEFAULT 'tourist'
        );''')
        db.execute('''CREATE TABLE IF NOT EXISTS geofences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            center_lat REAL,
            center_lng REAL,
            radius_meters REAL
        );''')
        db.execute('''CREATE TABLE IF NOT EXISTS incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            lat REAL,
            lng REAL,
            text TEXT,
            severity TEXT,
            timestamp INTEGER,
            prev_hash TEXT,
            prev_hash_id INTEGER, 
            curr_hash TEXT,
            sos INTEGER DEFAULT 0,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );''')
        db.execute('''CREATE TABLE IF NOT EXISTS visits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            lat REAL,
            lng REAL,
            visit_date TEXT, -- YYYY-MM-DD format
            approved INTEGER DEFAULT 0,
            safety_status TEXT DEFAULT 'unknown', -- safe/unsafe/unknown/pending
            timestamp INTEGER
        );''')
        db.execute('''CREATE TABLE IF NOT EXISTS admin_news (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            content TEXT,
            timestamp INTEGER
        );''')
        # Seed admin user if not exists
        if not query_db('SELECT id FROM users WHERE role="admin"', one=True):
            print("Seeding Admin User...")
            admin_name = 'Admin User'
            admin_email = 'admin@safety.com'
            admin_pass_hash = sha256_hex('adminpass')
            admin_digital_id = sha256_hex(f"{admin_name}|{admin_email}|{int(time.time())}")
            db.execute('INSERT INTO users (name, email, password_hash, digital_id, role) VALUES (?,?,?,?,?)',
                       (admin_name, admin_email, admin_pass_hash, admin_digital_id, 'admin'))

        # Seed geofence if none
        row = db.execute('SELECT COUNT(*) as c FROM geofences').fetchone()
        if row['c'] == 0:
            db.execute('INSERT INTO geofences (name, center_lat, center_lng, radius_meters) VALUES (?,?,?,?)',
                       ('Main Tourist Zone (Bengaluru)', 12.9716, 77.5946, 1500))
        db.commit()

# ---------------- Utilities ----------------
def sha256_hex(s): return hashlib.sha256(s.encode()).hexdigest()

def get_last_hash_data():
    row = query_db('SELECT id, curr_hash FROM incidents ORDER BY id DESC LIMIT 1', one=True)
    return (row['id'], row['curr_hash']) if row else (0, '0' * 64)

def haversine(lat1, lon1, lat2, lon2):
    R = 6371000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dl / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

SEVERITY_KEYWORDS = {
    'high': ['attack', 'robbery', 'assault', 'gun', 'stabbing', 'kidnap', 'rape', 'molest', 'explosion'],
    'medium': ['injured', 'fall', 'hospital', 'hurt', 'faint', 'lost', 'medical', 'accident', 'fire', 'theft'],
    'low': ['help', 'info', 'query', 'direction', 'confused', 'late', 'misplaced', 'argument']
}

def classify_severity(text):
    txt = text.lower()
    score = {'high': 0, 'medium': 0, 'low': 0}
    for k in SEVERITY_KEYWORDS['high']: score['high'] += 2 if k in txt else 0
    for k in SEVERITY_KEYWORDS['medium']: score['medium'] += 1 if k in txt else 0
    for k in SEVERITY_KEYWORDS['low']: score['low'] += 1 if k in txt else 0
    best = max(score, key=lambda x: score[x])
    return best if score[best] > 0 else 'low'

# --- Decorators ---
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please log in to access this page.", 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def roles_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'role' not in session or session['role'] not in roles:
                flash("Access denied. You do not have the required permissions.", 'error')
                if 'user_id' in session:
                    return redirect(url_for('index'))
                return redirect(url_for('login'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# --- Notification Placeholders (omitted for brevity) ---
def notify_admin_sos(user_id, lat, lng, text):
    user = query_db('SELECT name, email FROM users WHERE id=?', (user_id,), one=True)
    user_info = f"{user['name']} ({user['email']})" if user else f"User ID {user_id}"
    logging.critical(f"!!! CRITICAL SOS ALERT !!!")
    logging.critical(f"User: {user_info}")

def send_news_to_tourists(news_title, news_content):
    logging.info(f"Sending news '{news_title}' to all tourist portals.")

# ---------------- Routes ----------------
@app.route('/')
def index():
    if 'user_id' in session:
        if session.get('role') == 'admin':
            return redirect(url_for('dashboard'))
        else:
            return redirect(url_for('map_tourist'))
    return render_template('index.html') 

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name','').strip()
        email = request.form.get('email','').strip().lower()
        password = request.form.get('password','')
        if not name or not email or not password:
            flash("Fill all fields", 'error')
            return render_template('register.html')
        password_hash = sha256_hex(password)
        digital_id = sha256_hex(f"{name}|{email}|{int(time.time())}|{random.randint(0, 100000)}")
        role = 'tourist' 
        try:
            query_db('INSERT INTO users (name,email,password_hash,digital_id,role) VALUES (?,?,?,?,?)',
                     (name,email,password_hash,digital_id,role), commit=True)
            flash("Registration successful! Please log in.", 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash("User with this email already exists.", 'error')
            return render_template('register.html')
    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        password = request.form.get('password','')
        row = query_db('SELECT * FROM users WHERE email=?',(email,),one=True)
        if row and row['password_hash'] == sha256_hex(password):
            session['user_id'] = row['id']
            session['user_name'] = row['name']
            session['digital_id'] = row['digital_id']
            session['role'] = row['role']
            flash(f"Welcome back, {row['name']}!", 'success')
            if row['role'] == 'admin':
                return redirect(url_for('dashboard'))
            else:
                return redirect(url_for('map_tourist'))
        flash("Invalid credentials", 'error')
        return render_template('login.html')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.", 'success')
    return redirect(url_for('index'))

# ---------------- Admin views ----------------
@app.route('/dashboard')
@login_required
@roles_required('admin')
def dashboard():
    geofences = query_db('SELECT * FROM geofences')
    incidents = query_db('''
        SELECT 
            i.id, i.lat, i.lng, i.text, i.severity, i.timestamp, i.sos, 
            u.name as user_name, u.email as user_email 
        FROM incidents i 
        LEFT JOIN users u ON i.user_id=u.id 
        ORDER BY i.timestamp DESC LIMIT 20
    ''')
    visits_pending = query_db('SELECT v.*, u.name as user_name FROM visits v JOIN users u ON v.user_id=u.id WHERE v.approved = 0 ORDER BY v.timestamp DESC')
    visits_approved = query_db('SELECT v.*, u.name as user_name FROM visits v JOIN users u ON v.user_id=u.id WHERE v.approved = 1 ORDER BY v.timestamp DESC LIMIT 10')
    news = query_db('SELECT * FROM admin_news ORDER BY timestamp DESC LIMIT 5')
    return render_template('dashboard.html', google_api_key=GOOGLE_API_KEY, geofences=geofences, incidents=incidents, visits_pending=visits_pending, visits_approved=visits_approved, news=news)

@app.route('/approve_visit/<int:visit_id>', methods=['POST'])
@login_required
@roles_required('admin')
def approve_visit(visit_id):
    approved = request.form.get('approved')
    safety_status = request.form.get('safety_status', 'unknown')
    if approved not in ['0','1'] or safety_status not in ['safe', 'unsafe', 'unknown', 'pending']:
        flash("Invalid approval or status value.", 'error')
        return redirect(url_for('dashboard'))
        
    query_db('UPDATE visits SET approved=?, safety_status=? WHERE id=?', 
             (int(approved), safety_status, visit_id), commit=True)
    flash(f"Visit ID {visit_id} status updated to Approved={approved} and Status='{safety_status}'.", 'success')
    return redirect(url_for('dashboard'))

@app.route('/post_news', methods=['POST'])
@login_required
@roles_required('admin')
def post_news():
    title = request.form.get('title', '').strip()
    content = request.form.get('content', '').strip()
    if not title or not content:
        flash("Title and content are required for news.", 'error')
        return redirect(url_for('dashboard'))
    ts = int(time.time())
    query_db('INSERT INTO admin_news (title, content, timestamp) VALUES (?,?,?)',
             (title, content, ts), commit=True)
    send_news_to_tourists(title, content)
    flash("News posted successfully.", 'success')
    
    # --- FIX for werkzeug.routing.exceptions.BuildError ---
    # Redirecting to a POST-only route causes a BuildError or a MethodNotAllowed error.
    # The user should be redirected back to the dashboard.
    return redirect(url_for('dashboard'))
    # --- END FIX ---


@app.route('/get_tourists_locations')
@login_required
@roles_required('admin')
def get_tourists_locations():
    latest_incidents = query_db('''
        SELECT 
            i.lat, i.lng, i.sos, u.name
        FROM 
            incidents i
        JOIN 
            users u ON u.id = i.user_id
        WHERE 
            i.id IN (
                SELECT MAX(id) 
                FROM incidents 
                GROUP BY user_id
            ) AND u.role = 'tourist'
    ''')
    
    data = [{
        'name': r['name'], 
        'lat': r['lat'], 
        'lng': r['lng'], 
        'is_sos': r['sos'] == 1
    } for r in latest_incidents]
    
    return jsonify(data)

# ---------------- Tourist views and other routes (omitted for brevity) ----------------
# ... (map_tourist, submit_visit, send_sos, report_incident are unchanged) ...

@app.route('/map_tourist')
@login_required
@roles_required('tourist')
def map_tourist():
    user_id = session['user_id']
    approved_visits = query_db('SELECT * FROM visits WHERE user_id = ? AND approved=1 ORDER BY visit_date ASC', (user_id,))
    news = query_db('SELECT * FROM admin_news ORDER BY timestamp DESC LIMIT 5')
    
    risk_score = 0
    recent_visits = query_db('SELECT lat, lng FROM visits WHERE user_id = ? AND approved=1 ORDER BY timestamp DESC LIMIT 1', (user_id,), one=True)
    if recent_visits:
        recent_incidents = query_db("SELECT lat, lng FROM incidents WHERE severity='high' AND timestamp > ?", (int(time.time()) - 604800,)) 
        for inc in recent_incidents:
            if haversine(recent_visits['lat'], recent_visits['lng'], inc['lat'], inc['lng']) < 1000:
                risk_score += 1
    
    return render_template('map_tourist.html', google_api_key=GOOGLE_API_KEY, visits=approved_visits, news=news, risk_score=risk_score)


@app.route('/submit_visit', methods=['POST'])
@login_required
@roles_required('tourist')
def submit_visit():
    if request.method == 'POST':
        lat = request.form.get('lat')
        lng = request.form.get('lng')
        visit_date_str = request.form.get('visit_date')
        user_id = session.get('user_id')

        if not lat or not lng or not visit_date_str or not user_id:
            flash('Error: Location coordinates or date missing. Ensure you use "Find Location" first.', 'error')
            logging.error(f"MISSING DATA: lat={lat}, lng={lng}, date={visit_date_str}, user={user_id}")
            return redirect(url_for('map_tourist'))

        try:
            lat_float = float(lat)
            lng_float = float(lng)
            datetime.strptime(visit_date_str, '%Y-%m-%d')
            visit_date = visit_date_str 
            ts = int(time.time())
        except ValueError:
            flash('Error: Invalid format for coordinates or date.', 'error')
            return redirect(url_for('map_tourist'))

        query_db(
            'INSERT INTO visits (user_id, lat, lng, visit_date, approved, safety_status, timestamp) VALUES (?,?,?,?,?,?,?)',
            (user_id, lat_float, lng_float, visit_date, 0, 'pending', ts),
            commit=True
        )

        flash('Your visit has been successfully submitted for safety review! The Admin will review it shortly.', 'success')
        return redirect(url_for('map_tourist'))
    return redirect(url_for('map_tourist'))


@app.route('/send_sos', methods=['POST'])
@login_required
@roles_required('tourist')
def send_sos():
    data = request.get_json()
    try:
        lat = float(data.get('lat'))
        lng = float(data.get('lng'))
        text = data.get('text', 'CRITICAL SOS ALERT - Need immediate assistance.')
    except:
        return jsonify({'status':'error', 'message': 'Invalid location data'}), 400

    severity = 'high'
    ts = int(time.time())
    prev_hash_id, prev_hash = get_last_hash_data()
    
    canon = f"{session['user_id']}|{lat}|{lng}|{text}|{severity}|{ts}|{prev_hash}"
    curr_hash = sha256_hex(canon)
    
    query_db('INSERT INTO incidents (user_id, lat, lng, text, severity, timestamp, prev_hash, prev_hash_id, curr_hash, sos) VALUES (?,?,?,?,?,?,?,?,?,?)',
             (session['user_id'], lat, lng, text, severity, ts, prev_hash, prev_hash_id, curr_hash, 1), commit=True)
    
    notify_admin_sos(session['user_id'], lat, lng, text)
    
    nearby = []
    try:
        types = ['hospital', 'police', 'fire_station']
        for t in types:
            r = requests.get(f"https://maps.googleapis.com/maps/api/place/nearbysearch/json?location={lat},{lng}&radius=2000&type={t}&key={GOOGLE_API_KEY}")
            res = r.json()
            if res.get('status') == 'OK' and 'results' in res:
                for place in res['results'][:3]:
                    nearby.append({'name': place.get('name', 'Unknown'), 'type': t.replace('_station', '').title(), 'lat': place['geometry']['location']['lat'], 'lng': place['geometry']['location']['lng']})
            if res.get('status') != 'OK' and 'error_message' in res:
                logging.error(f"Places API Error ({t}): {res['error_message']}")

    except requests.exceptions.RequestException as e:
        logging.error(f"Google Places API Network Error: {e}") 
        
    return jsonify({'status':'ok','nearby':nearby})


@app.route('/report_incident', methods=['GET', 'POST'])
@login_required
def report_incident():
    if request.method == 'POST':
        try:
            lat = float(request.form.get('lat'))
            lng = float(request.form.get('lng'))
            text = request.form.get('text', '').strip()
            
            if not text:
                flash("Please enter incident description.", 'error')
                return render_template('incident_report.html', google_api_key=GOOGLE_API_KEY)
            
            severity = classify_severity(text)
            ts = int(time.time())
            prev_hash_id, prev_hash = get_last_hash_data()
            
            canon = f"{session['user_id']}|{lat}|{lng}|{text}|{severity}|{ts}|{prev_hash}"
            curr_hash = sha256_hex(canon)
            
            query_db('INSERT INTO incidents (user_id, lat, lng, text, severity, timestamp, prev_hash, prev_hash_id, curr_hash) VALUES (?,?,?,?,?,?,?,?,?)',
                     (session['user_id'], lat, lng, text, severity, ts, prev_hash, prev_hash_id, curr_hash), commit=True)
            
            flash("Incident reported successfully. Thank you for making our city safer.", 'success')
            return redirect(url_for('map_tourist'))
            
        except Exception as e:
            logging.error(f"Incident report submission failed: {e}")
            flash(f"Invalid input or server error: {str(e)}", 'error')
            return render_template('incident_report.html', google_api_key=GOOGLE_API_KEY)
    
    return render_template('incident_report.html', google_api_key=GOOGLE_API_KEY)


if __name__ == '__main__':
    init_db()
    print("Admin Email: admin@safety.com | Password: adminpass")
    app.run(debug=True, host='0.0.0.0', port=5000)