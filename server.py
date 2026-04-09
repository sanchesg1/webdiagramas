#!/usr/bin/env python3
"""
Creador de Diagramas · Server

pip install flask --break-system-packages
python3 server.py
"""

import os, hashlib, json, time
from datetime import datetime, timezone, timedelta
from functools import wraps
from flask import Flask, request, jsonify, send_from_directory, redirect, session, abort

TZ_AR = timezone(timedelta(hours=-3))
def now_ar():
    return datetime.now(TZ_AR).strftime('%Y-%m-%d %H:%M')

# RADIUS
try:
    from pyrad.client import Client
    from pyrad.dictionary import Dictionary
    import pyrad.packet
    PYRAD_OK = True
except ImportError:
    PYRAD_OK = False

def radius_auth(username, password):
    """Intenta autenticar contra RADIUS. Retorna True/False."""
    if not RADIUS_ENABLED or not PYRAD_OK:
        return False
    try:
        dictpath = os.path.join(os.path.dirname(__file__), 'radius-dictionary')
        srv = Client(server=RADIUS_HOST, secret=RADIUS_SECRET.encode(),
                     authport=RADIUS_AUTH_PORT, dict=Dictionary(dictpath))
        srv.timeout = 5
        req = srv.CreateAuthPacket(code=pyrad.packet.AccessRequest, User_Name=username)
        req['User-Password'] = req.PwCrypt(password)
        reply = srv.SendPacket(req)
        return reply.code == pyrad.packet.AccessAccept
    except Exception as e:
        print(f'  RADIUS error: {e}')
        return False

# Cargar .env si existe
if os.path.exists('.env'):
    with open('.env') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip())

# ==================== CONFIGURACIÓN ====================
HOST = '0.0.0.0'
PORT = int(os.environ.get('PORT', 8080))
SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-key-cambiar-en-produccion')
DATA_DIR = os.environ.get('DATA_DIR', '.')
DB_FILE = os.path.join(DATA_DIR, 'users.json')
NODOS_DIR = os.path.join(DATA_DIR, 'nodos')
PENDING_DIR = os.path.join(DATA_DIR, 'pendientes')
NOTIF_FILE = os.path.join(DATA_DIR, 'notifications.json')
DEFAULT_ADMIN = os.environ.get('ADMIN_USER', 'admin')
DEFAULT_PASS = os.environ.get('ADMIN_PASS', 'admin1234')
# RADIUS
RADIUS_HOST = os.environ.get('RADIUS_HOST', '192.168.100.230')
RADIUS_SECRET = os.environ.get('RADIUS_SECRET', 'RPK3-B523K')
RADIUS_AUTH_PORT = int(os.environ.get('RADIUS_AUTH_PORT', 1812))
RADIUS_ENABLED = os.environ.get('RADIUS_ENABLED', 'true').lower() == 'true'
# RADIUS
RADIUS_HOST = os.environ.get('RADIUS_HOST', '192.168.100.230')
RADIUS_SECRET = os.environ.get('RADIUS_SECRET', 'RPK3-B523K')
RADIUS_AUTH_PORT = int(os.environ.get('RADIUS_AUTH_PORT', 1812))
RADIUS_ENABLED = os.environ.get('RADIUS_ENABLED', 'true').lower() == 'true'
# RADIUS (dejar RADIUS_HOST vacío para desactivar)
RADIUS_HOST = os.environ.get('RADIUS_HOST', '')
RADIUS_PORT = int(os.environ.get('RADIUS_PORT', 1812))
RADIUS_SECRET = os.environ.get('RADIUS_SECRET', '')
RADIUS_TIMEOUT = int(os.environ.get('RADIUS_TIMEOUT', 5))
RADIUS_DEFAULT_ROLE = os.environ.get('RADIUS_DEFAULT_ROLE', 'viewer')
# =========================================================

app = Flask(__name__, static_folder=None)
app.secret_key = SECRET_KEY
app.config['PERMANENT_SESSION_LIFETIME'] = 86400 * 7
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_HTTPONLY'] = True

# ==================== USUARIOS ====================
def load_users():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_users(users):
    with open(DB_FILE, 'w') as f:
        json.dump(users, f, indent=2)

def hash_pass(password):
    return hashlib.sha256(password.encode()).hexdigest()

# Notifications
def load_notifs():
    if os.path.exists(NOTIF_FILE):
        with open(NOTIF_FILE, 'r') as f:
            return json.load(f)
    return []

def save_notifs(notifs):
    with open(NOTIF_FILE, 'w') as f:
        json.dump(notifs, f, indent=2)

def add_notif(to_user, msg, details=None):
    notifs = load_notifs()
    notifs.append({
        'to': to_user,
        'msg': msg,
        'details': details or {},
        'timestamp': now_ar(),
        'read': False,
        'id': int(time.time() * 1000)
    })
    save_notifs(notifs)

def radius_auth(username, password):
    """Authenticate against RADIUS. Returns True/False."""
    if not RADIUS_ENABLED:
        return False
    try:
        from pyrad.client import Client
        from pyrad.dictionary import Dictionary
        from pyrad import packet
        import socket

        # pyrad needs a dictionary file, create minimal one in memory
        import tempfile
        dict_content = """
ATTRIBUTE\tUser-Name\t1\tstring
ATTRIBUTE\tUser-Password\t2\tstring
ATTRIBUTE\tNAS-IP-Address\t4\tipaddr
ATTRIBUTE\tNAS-Identifier\t32\tstring
"""
        dict_file = tempfile.NamedTemporaryFile(mode='w', suffix='.dict', delete=False)
        dict_file.write(dict_content)
        dict_file.close()

        srv = Client(server=RADIUS_HOST, secret=RADIUS_SECRET.encode(),
                     authport=RADIUS_AUTH_PORT,
                     dict=Dictionary(dict_file.name))
        srv.timeout = 5

        req = srv.CreateAuthPacket(code=packet.AccessRequest, User_Name=username)
        req["User-Password"] = req.PwCrypt(password)
        req["NAS-Identifier"] = "webdiagramas"

        reply = srv.SendPacket(req)
        os.unlink(dict_file.name)

        return reply.code == packet.AccessAccept
    except Exception as e:
        print(f'  RADIUS error: {e}')
        return False

def init_db():
    if not os.path.exists(DB_FILE):
        users = {
            DEFAULT_ADMIN: {
                'password': hash_pass(DEFAULT_PASS),
                'role': 'admin',
                'created': now_ar()
            }
        }
        save_users(users)
        print(f'  Usuario creado: {DEFAULT_ADMIN} / {DEFAULT_PASS}')

# ==================== AUTH ====================
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user' not in session:
            if request.path.startswith('/api/'):
                return jsonify({'error': 'No autenticado'}), 401
            return redirect('/login')
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user' not in session:
            return jsonify({'error': 'No autenticado'}), 401
        users = load_users()
        user = users.get(session['user'], {})
        if user.get('role') != 'admin':
            return jsonify({'error': 'No autorizado'}), 403
        return f(*args, **kwargs)
    return decorated

# ==================== LOGIN ====================
def radius_auth(username, password):
    """Intenta autenticar contra RADIUS. Retorna True/False."""
    if not RADIUS_HOST or not RADIUS_SECRET:
        return False
    try:
        from pyrad.client import Client
        from pyrad.dictionary import Dictionary
        from pyrad import packet
        import io

        # Diccionario RADIUS minimo en memoria
        dict_str = """\
ATTRIBUTE\tUser-Name\t1\tstring
ATTRIBUTE\tUser-Password\t2\tstring
ATTRIBUTE\tNAS-Identifier\t32\tstring
"""
        d = Dictionary(io.StringIO(dict_str))
        client = Client(server=RADIUS_HOST, authport=RADIUS_PORT,
                       secret=RADIUS_SECRET.encode(), dict=d)
        client.timeout = RADIUS_TIMEOUT

        req = client.CreateAuthPacket(code=packet.AccessRequest, User_Name=username)
        req["User-Password"] = req.PwCrypt(password)
        req["NAS-Identifier"] = "webdiagramas"

        reply = client.SendPacket(req)
        return reply.code == packet.AccessAccept
    except Exception as e:
        print(f'  RADIUS error: {e}')
        return False

@app.route('/login')
def login_page():
    if 'user' in session:
        return redirect('/')
    return send_from_directory('.', 'login.html')

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json(silent=True) or {}
    user = data.get('user', '').strip()
    password = data.get('pass', '')
    if not user or not password:
        return jsonify({'ok': False, 'error': 'Usuario y contraseña requeridos'}), 401

    users = load_users()
    u = users.get(user)
    if not u:
        return jsonify({'ok': False, 'error': 'Usuario no encontrado'}), 401

    authenticated = False

    # 1. Intentar RADIUS (si esta habilitado)
    if RADIUS_ENABLED and radius_auth(user, password):
        authenticated = True

    # 2. Si RADIUS fallo o esta deshabilitado, intentar password local
    if not authenticated and u.get('password') and u['password'] == hash_pass(password):
        authenticated = True

    if not authenticated:
        return jsonify({'ok': False, 'error': 'Contraseña incorrecta'}), 401

    session.permanent = True
    session['user'] = user
    session['role'] = u.get('role', 'viewer')
    # Track last login
    u['last_login'] = now_ar()
    save_users(users)
    # Mark online
    update_heartbeat(user)
    return jsonify({'ok': True, 'user': user, 'role': u.get('role', 'viewer')})

@app.route('/api/logout', methods=['POST'])
def api_logout():
    if 'user' in session:
        remove_heartbeat(session['user'])
    session.clear()
    return jsonify({'ok': True})

@app.route('/api/me')
@login_required
def api_me():
    users = load_users()
    u = users.get(session['user'], {})
    update_heartbeat(session['user'])
    return jsonify({'user': session['user'], 'role': u.get('role', 'viewer')})

@app.route('/api/heartbeat', methods=['POST'])
@login_required
def api_heartbeat():
    update_heartbeat(session['user'])
    return jsonify({'ok': True})

# ==================== GESTIÓN DE USUARIOS ====================
SESSIONS_FILE = os.path.join(DATA_DIR, 'sessions.json')

def load_sessions():
    if os.path.exists(SESSIONS_FILE):
        try:
            with open(SESSIONS_FILE, 'r') as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_sessions(sessions):
    with open(SESSIONS_FILE, 'w') as f:
        json.dump(sessions, f)

def update_heartbeat(username):
    sessions = load_sessions()
    sessions[username] = time.time()
    save_sessions(sessions)

def remove_heartbeat(username):
    sessions = load_sessions()
    sessions.pop(username, None)
    save_sessions(sessions)

@app.route('/api/users', methods=['GET'])
@admin_required
def api_users_list():
    users = load_users()
    sessions = load_sessions()
    now = time.time()
    result = []
    for n, d in users.items():
        last_seen = sessions.get(n, 0)
        online = (now - last_seen) < 90  # online si heartbeat < 90s
        result.append({
            'user': n,
            'role': d.get('role', 'viewer'),
            'created': d.get('created', ''),
            'last_login': d.get('last_login', ''),
            'online': online
        })
    return jsonify(result)

@app.route('/api/users', methods=['POST'])
@admin_required
def api_users_create():
    data = request.get_json(silent=True) or {}
    user = data.get('user', '').strip().lower()
    password = data.get('pass', '')
    role = data.get('role', 'viewer')
    if not user:
        return jsonify({'ok': False, 'error': 'Usuario requerido'}), 400
    if password and len(password) < 4:
        return jsonify({'ok': False, 'error': 'Contraseña minimo 4 caracteres'}), 400
    if not password and not RADIUS_ENABLED:
        return jsonify({'ok': False, 'error': 'Contraseña requerida (RADIUS no habilitado)'}), 400
    if role not in ('admin', 'editor', 'viewer'):
        role = 'viewer'
    users = load_users()
    if user in users:
        return jsonify({'ok': False, 'error': 'El usuario ya existe'}), 409
    users[user] = {'password': hash_pass(password) if password else '', 'role': role, 'created': now_ar()}
    save_users(users)
    return jsonify({'ok': True})

@app.route('/api/users/<username>', methods=['DELETE'])
@admin_required
def api_users_delete(username):
    if username == session['user']:
        return jsonify({'ok': False, 'error': 'No podés eliminarte a vos mismo'}), 400
    users = load_users()
    if username not in users:
        return jsonify({'ok': False, 'error': 'Usuario no encontrado'}), 404
    del users[username]
    save_users(users)
    return jsonify({'ok': True})

@app.route('/api/users/<username>/password', methods=['PUT'])
@admin_required
def api_users_password(username):
    data = request.get_json(silent=True) or {}
    password = data.get('pass', '')
    if len(password) < 4:
        return jsonify({'ok': False, 'error': 'Contraseña mínimo 4 caracteres'}), 400
    users = load_users()
    if username not in users:
        return jsonify({'ok': False, 'error': 'Usuario no encontrado'}), 404
    users[username]['password'] = hash_pass(password)
    save_users(users)
    return jsonify({'ok': True})

@app.route('/api/users/<username>/role', methods=['PUT'])
@admin_required
def api_users_role(username):
    data = request.get_json(silent=True) or {}
    role = data.get('role', '')
    if role not in ('admin', 'editor', 'viewer'):
        return jsonify({'ok': False, 'error': 'Rol invalido'}), 400
    users = load_users()
    if username not in users:
        return jsonify({'ok': False, 'error': 'Usuario no encontrado'}), 404
    users[username]['role'] = role
    save_users(users)
    return jsonify({'ok': True})

# ==================== PÁGINAS PROTEGIDAS ====================

@app.route('/')
@login_required
def serve_index():
    return send_from_directory('.', 'index.html')

@app.route('/admin.html')
@login_required
def serve_admin():
    users = load_users()
    u = users.get(session['user'], {})
    if u.get('role') not in ('admin', 'editor'):
        return redirect('/')
    return send_from_directory('.', 'admin.html')

@app.route('/viewer.html')
@login_required
def serve_viewer():
    return send_from_directory('.', 'viewer.html')

@app.route('/nodos/<path:filename>')
@login_required
def serve_nodo(filename):
    return send_from_directory(NODOS_DIR, filename)

@app.route('/nodos/')
@login_required
def serve_nodos_dir():
    files = [f for f in os.listdir(NODOS_DIR) if f.endswith('.json')] if os.path.isdir(NODOS_DIR) else []
    links = ''.join(f'<a href="{f}">{f}</a><br>' for f in sorted(files))
    return f'<html><body>{links}</body></html>'

# ==================== HISTORIAL ====================
HISTORY_FILE = os.path.join(DATA_DIR, 'history.json')

def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, 'r') as f:
                return json.load(f)
        except:
            return []
    return []

def save_history(history):
    with open(HISTORY_FILE, 'w') as f:
        json.dump(history, f, indent=2)

def add_history(action, user, filename, details=None):
    history = load_history()
    history.append({
        'action': action,
        'user': user,
        'filename': filename,
        'details': details or '',
        'timestamp': now_ar()
    })
    # Mantener solo los ultimos 200 registros
    if len(history) > 200:
        history = history[-200:]
    save_history(history)

# ==================== GUARDAR DIAGRAMAS ====================
@app.route('/api/save', methods=['POST'])
@login_required
def api_save():
    """Admin guarda directo. Editor guarda como pendiente."""
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'ok': False, 'error': 'Sin datos'}), 400
    filename = data.get('filename', '').strip()
    diagram = data.get('diagram')
    if not filename or not diagram:
        return jsonify({'ok': False, 'error': 'Falta filename o diagram'}), 400
    if not filename.endswith('.json'):
        filename += '.json'

    users = load_users()
    role = users.get(session['user'], {}).get('role', 'viewer')

    if role == 'admin':
        with open(os.path.join(NODOS_DIR, filename), 'w') as f:
            json.dump(diagram, f, indent=2)
        nodo_name = diagram.get('meta', {}).get('nodo', filename)
        add_history('actualizado', session['user'], filename, f'Diagrama "{nodo_name}" actualizado directamente')
        return jsonify({'ok': True, 'status': 'saved', 'msg': 'Guardado en nodos/'})
    elif role == 'editor':
        os.makedirs(PENDING_DIR, exist_ok=True)
        pending_name = f"{int(time.time())}_{session['user']}_{filename}"
        pending_data = {
            'user': session['user'],
            'filename': filename,
            'timestamp': now_ar(),
            'diagram': diagram
        }
        with open(os.path.join(PENDING_DIR, pending_name), 'w') as f:
            json.dump(pending_data, f, indent=2)
        nodo_name = diagram.get('meta', {}).get('nodo', filename)
        add_history('pendiente', session['user'], filename, f'"{nodo_name}" enviado para aprobacion')
        return jsonify({'ok': True, 'status': 'pending', 'msg': 'Enviado para aprobación'})
    else:
        return jsonify({'ok': False, 'error': 'Sin permisos'}), 403

# ==================== ELIMINAR NODO ====================
@app.route('/api/delete-nodo', methods=['POST'])
@admin_required
def api_delete_nodo():
    data = request.get_json(silent=True) or {}
    filename = data.get('filename', '')
    if not filename:
        return jsonify({'ok': False, 'error': 'Falta filename'}), 400
    path = os.path.join(NODOS_DIR, filename)
    if not os.path.exists(path):
        return jsonify({'ok': False, 'error': 'No encontrado'}), 404
    nodo_name = filename
    try:
        with open(path) as f:
            d = json.load(f)
        nodo_name = d.get('meta', {}).get('nodo', filename)
    except:
        pass
    os.remove(path)
    add_history('eliminado', session['user'], filename, f'Diagrama "{nodo_name}" eliminado')
    return jsonify({'ok': True})

@app.route('/api/history', methods=['GET'])
@admin_required
def api_history():
    history = load_history()
    history.reverse()
    return jsonify(history[:100])

# ==================== PENDIENTES (solo admin) ====================
@app.route('/api/pending', methods=['GET'])
@admin_required
def api_pending_list():
    os.makedirs(PENDING_DIR, exist_ok=True)
    result = []
    for f in sorted(os.listdir(PENDING_DIR)):
        if not f.endswith('.json'):
            continue
        try:
            with open(os.path.join(PENDING_DIR, f)) as fh:
                data = json.load(fh)
            nodo_name = ''
            if data.get('diagram', {}).get('meta', {}).get('nodo'):
                nodo_name = data['diagram']['meta']['nodo']
            result.append({
                'id': f,
                'user': data.get('user', ''),
                'filename': data.get('filename', ''),
                'nodo': nodo_name,
                'timestamp': data.get('timestamp', ''),
                'devices': len(data.get('diagram', {}).get('devices', [])),
                'connections': len(data.get('diagram', {}).get('connections', []))
            })
        except Exception:
            pass
    return jsonify(result)

@app.route('/api/pending/<pid>/approve', methods=['POST'])
@admin_required
def api_pending_approve(pid):
    path = os.path.join(PENDING_DIR, pid)
    if not os.path.exists(path):
        return jsonify({'ok': False, 'error': 'No encontrado'}), 404
    with open(path) as f:
        data = json.load(f)
    filename = data.get('filename', 'diagrama.json')
    with open(os.path.join(NODOS_DIR, filename), 'w') as f:
        json.dump(data['diagram'], f, indent=2)
    nodo_name = data.get('diagram', {}).get('meta', {}).get('nodo', filename)
    add_notif(
        to_user=data.get('user', ''),
        msg=f'Tu diagrama "{nodo_name}" fue aprobado por {session["user"]}',
        details={'approved_by': session['user'], 'filename': filename, 'nodo': nodo_name}
    )
    os.remove(path)
    add_history('aprobado', session['user'], filename, f'Diagrama "{nodo_name}" de {data.get("user","")} aprobado')
    return jsonify({'ok': True, 'msg': f'{filename} aprobado y guardado'})

@app.route('/api/pending/<pid>/reject', methods=['POST'])
@admin_required
def api_pending_reject(pid):
    path = os.path.join(PENDING_DIR, pid)
    if not os.path.exists(path):
        return jsonify({'ok': False, 'error': 'No encontrado'}), 404
    data = request.get_json(silent=True) or {}
    reason = data.get('reason', '').strip()[:300]
    with open(path) as f:
        pending = json.load(f)
    nodo_name = pending.get('diagram', {}).get('meta', {}).get('nodo', pending.get('filename', ''))
    add_notif(
        to_user=pending.get('user', ''),
        msg=f'Tu diagrama "{nodo_name}" fue rechazado por {session["user"]}',
        details={'reason': reason, 'rejected_by': session['user'], 'filename': pending.get('filename', ''), 'nodo': nodo_name}
    )
    os.remove(path)
    add_history('rechazado', session['user'], pending.get('filename', ''), f'Diagrama "{nodo_name}" de {pending.get("user","")} rechazado. Motivo: {reason}')
    return jsonify({'ok': True, 'msg': 'Rechazado'})

@app.route('/api/pending/<pid>/preview', methods=['GET'])
@admin_required
def api_pending_preview(pid):
    path = os.path.join(PENDING_DIR, pid)
    if not os.path.exists(path):
        return jsonify({'error': 'No encontrado'}), 404
    with open(path) as f:
        data = json.load(f)
    return jsonify(data.get('diagram', {}))

@app.route('/api/pending/<pid>/diff', methods=['GET'])
@admin_required
def api_pending_diff(pid):
    """Compare pending diagram vs current published version."""
    path = os.path.join(PENDING_DIR, pid)
    if not os.path.exists(path):
        return jsonify({'error': 'No encontrado'}), 404
    with open(path) as f:
        pending = json.load(f)
    filename = pending.get('filename', '')
    new_diag = pending.get('diagram', {})
    current_path = os.path.join(NODOS_DIR, filename)
    if not os.path.exists(current_path):
        return jsonify({'is_new': True, 'new': new_diag, 'current': None, 'changes': {'summary': 'Diagrama nuevo (no existe versión anterior)'}})
    with open(current_path) as f:
        old_diag = json.load(f)
    # Build diff
    old_devs = {d['id']: d for d in old_diag.get('devices', [])}
    new_devs = {d['id']: d for d in new_diag.get('devices', [])}
    old_conns = {c['id']: c for c in old_diag.get('connections', [])}
    new_conns = {c['id']: c for c in new_diag.get('connections', [])}
    added_devs = [new_devs[i]['label'] for i in new_devs if i not in old_devs]
    removed_devs = [old_devs[i]['label'] for i in old_devs if i not in new_devs]
    modified_devs = []
    for i in new_devs:
        if i in old_devs:
            o, n = old_devs[i], new_devs[i]
            changes = []
            if o.get('label') != n.get('label'):
                changes.append(f'renombrado: {o["label"]} → {n["label"]}')
            if o.get('x') != n.get('x') or o.get('y') != n.get('y'):
                changes.append('movido')
            if o.get('portTypes') != n.get('portTypes'):
                changes.append('puertos cambiados')
            if o.get('urlBackup') != n.get('urlBackup'):
                changes.append('backup URL cambiado')
            if o.get('urlMonitoreo') != n.get('urlMonitoreo'):
                changes.append('monitoreo URL cambiado')
            if changes:
                modified_devs.append({'label': n['label'], 'changes': changes})
    added_conns = len([i for i in new_conns if i not in old_conns])
    removed_conns = len([i for i in old_conns if i not in new_conns])
    modified_conns = 0
    for i in new_conns:
        if i in old_conns:
            if new_conns[i].get('label') != old_conns[i].get('label') or new_conns[i].get('wireless') != old_conns[i].get('wireless'):
                modified_conns += 1
    meta_changes = []
    old_meta = old_diag.get('meta', {})
    new_meta = new_diag.get('meta', {})
    for k in ('nodo', 'editor', 'fecha', 'linkLabel', 'linkUrl'):
        if old_meta.get(k) != new_meta.get(k):
            meta_changes.append(f'{k}: "{old_meta.get(k, "")}" → "{new_meta.get(k, "")}"')
    return jsonify({
        'is_new': False,
        'changes': {
            'added_devices': added_devs,
            'removed_devices': removed_devs,
            'modified_devices': modified_devs,
            'added_connections': added_conns,
            'removed_connections': removed_conns,
            'modified_connections': modified_conns,
            'meta_changes': meta_changes,
            'total_changes': len(added_devs) + len(removed_devs) + len(modified_devs) + added_conns + removed_conns + modified_conns + len(meta_changes)
        }
    })

# ==================== NOTIFICACIONES ====================
@app.route('/api/notifications', methods=['GET'])
@login_required
def api_notif_list():
    notifs = load_notifs()
    mine = [n for n in notifs if n.get('to') == session['user']]
    mine.sort(key=lambda n: n.get('timestamp', ''), reverse=True)
    return jsonify(mine[:50])

@app.route('/api/notifications/read', methods=['POST'])
@login_required
def api_notif_read():
    notifs = load_notifs()
    for n in notifs:
        if n.get('to') == session['user']:
            n['read'] = True
    save_notifs(notifs)
    return jsonify({'ok': True})

@app.route('/api/notifications/count', methods=['GET'])
@login_required
def api_notif_count():
    notifs = load_notifs()
    count = sum(1 for n in notifs if n.get('to') == session['user'] and not n.get('read'))
    return jsonify({'count': count})

# ==================== ARCHIVOS ESTÁTICOS ====================
BLOCKED = {'server.py', 'users.json', 'notifications.json', 'sessions.json', 'history.json', '.gitignore', 'login.html', '.env'}

@app.route('/<path:filename>')
def serve_static(filename):
    if filename in BLOCKED or filename.startswith('.') or filename.startswith('pendientes'):
        abort(404)
    if filename.endswith('.html'):
        if 'user' not in session:
            return redirect('/login')
        return send_from_directory('.', filename)
    if os.path.isfile(filename):
        return send_from_directory('.', filename)
    abort(404)


if __name__ == '__main__':
    os.makedirs(NODOS_DIR, exist_ok=True)
    os.makedirs(PENDING_DIR, exist_ok=True)
    init_db()
    print(f'\n  Creador de Diagramas · Server')
    print(f'  http://{HOST}:{PORT}')
    print(f'  Usuarios: {DB_FILE}')
    if RADIUS_HOST:
        print(f'  RADIUS: {RADIUS_HOST}:{RADIUS_PORT} (rol default: {RADIUS_DEFAULT_ROLE})')
    else:
        print(f'  RADIUS: desactivado (solo auth local)')
    print()
    app.run(host=HOST, port=PORT, debug=False, threaded=True)