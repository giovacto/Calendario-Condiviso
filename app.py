from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'una_chiave_segreta_molto_difficile' 
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///calendar.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# --- MODELLO UTENTE ---
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    has_calendar = db.Column(db.Boolean, default=False)
    is_public = db.Column(db.Boolean, default=False)
    can_view_others = db.Column(db.Boolean, default=False)
    can_write_others = db.Column(db.Boolean, default=False)
    master_edit = db.Column(db.Boolean, default=False)

# --- MODELLO APPUNTAMENTI (Questo mancava!) ---
class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    start = db.Column(db.DateTime, nullable=False)
    end = db.Column(db.DateTime, nullable=False)
    all_day = db.Column(db.Boolean, default=False) # <--- AGGIUNTO
    calendar_owner_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    creator_id = db.Column(db.Integer, db.ForeignKey('user.id'))

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- ROTTE DI AUTENTICAZIONE ---

@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and user.password == password:
            login_user(user)
            return redirect(url_for('admin_panel')) if user.is_admin else redirect(url_for('dashboard'))
        flash('Dati non validi, riprova.')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# --- ROTTE ADMIN ---

@app.route('/admin')
@login_required
def admin_panel():
    if not current_user.is_admin:
        return redirect(url_for('dashboard'))
    users = User.query.all()
    return render_template('admin_panel.html', users=users)

@app.route('/create_user', methods=['POST'])
@login_required
def create_user():
    new_user = User(
        username=request.form.get('username'), 
        password=request.form.get('password'),
        has_calendar='has_calendar' in request.form,
        is_public='is_public' in request.form,
        can_view_others='can_view_others' in request.form,
        can_write_others='can_write_others' in request.form,
        master_edit='master_edit' in request.form
    )
    db.session.add(new_user)
    db.session.commit()
    return redirect(url_for('admin_panel'))

@app.route('/delete_user/<int:id>')
@login_required
def delete_user(id):
    user = User.query.get_or_404(id)
    db.session.delete(user)
    db.session.commit()
    return redirect(url_for('admin_panel'))

# --- ROTTE CALENDARIO ---

@app.route('/dashboard')
@login_required
def dashboard():
    # Prendi l'id dell'utente selezionato (se presente)
    selected_user_id = request.args.get('user_id', type=int)
    
    # Se non c'è, mostriamo i calendari pubblici agli altri (escluso noi stessi)
    public_users = User.query.filter(User.is_public == True, User.id != current_user.id).all()
    
    return render_template('dashboard.html', public_users=public_users)

@app.route('/add_event', methods=['POST'])
@login_required
def add_event():
    data = request.get_json()
    
    # 1. Identifichiamo il proprietario del calendario (default: l'utente loggato)
    owner_id = data.get('calendar_owner_id')
    if not owner_id:
        owner_id = current_user.id
    else:
        owner_id = int(owner_id) # Assicuriamoci che sia un intero

    # 2. Controllo Permessi: posso scrivere sul calendario di questo owner_id?
    if owner_id != current_user.id:
        if not current_user.can_write_others and not current_user.master_edit:
            return jsonify({"status": "error", "message": "Non hai i permessi per aggiungere eventi qui"}), 403

    # 3. Recupero dati temporali e flag 'tutto il giorno'
    all_day = data.get('all_day', False)
    try:
        start_dt = datetime.fromisoformat(data['start'])
        # Se non c'è una fine definita, usiamo l'inizio
        end_dt = datetime.fromisoformat(data['end']) if data.get('end') else start_dt
    except ValueError:
        return jsonify({"status": "error", "message": "Formato data non valido"}), 400

    # 4. Validazione logica: la fine non può essere prima dell'inizio (se non è tutto il giorno)
    if not all_day and end_dt <= start_dt:
        return jsonify({
            "status": "error", 
            "message": "L'orario di fine deve essere successivo a quello di inizio!"
        }), 400

    # 5. Creazione evento
    new_event = Event(
        title=data['title'],
        start=start_dt,
        end=end_dt,
        all_day=all_day,
        calendar_owner_id=owner_id,
        creator_id=current_user.id # Sappiamo sempre chi ha premuto il tasto "Salva"
    )
    
    db.session.add(new_event)
    db.session.commit()
    return jsonify({"status": "success"})

@app.route('/delete_event/<int:event_id>', methods=['POST'])
@login_required
def delete_event(event_id):
    event = Event.query.get_or_404(event_id)
    # Controllo sicurezza: solo il proprietario o chi ha il master_edit può cancellare
    if event.calendar_owner_id == current_user.id or current_user.master_edit:
        db.session.delete(event)
        db.session.commit()
        return jsonify({"status": "success"})
    return jsonify({"status": "error", "message": "Non autorizzato"}), 403

@app.route('/get_events')
@login_required
def get_events():
    target_user_id = request.args.get('user_id', current_user.id, type=int)
    
    if target_user_id != current_user.id and not current_user.can_view_others:
        return jsonify({"events": []}), 403

    events = Event.query.filter_by(calendar_owner_id=target_user_id).all()
    results = []
    for e in events:
        # Recuperiamo il nome del creatore
        creator = User.query.get(e.creator_id)
        creator_name = creator.username if creator else "Sconosciuto"
        
        results.append({
            "id": e.id,
            "title": e.title,
            "start": e.start.isoformat(),
            "end": e.end.isoformat(),
            "allDay": e.all_day,
            # Aggiungiamo un campo personalizzato 'description' per il popup
            "extendedProps": {
                "created_by": creator_name
            }
        })
    return jsonify({"events": results})

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)