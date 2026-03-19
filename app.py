"""
DataWarehouse Décisionnel — Backend Flask
SQLite3 + Authentification par token + Export PDF
"""
import sqlite3, json, os, hashlib, secrets, datetime, io
from functools import wraps
from flask import Flask, request, jsonify, send_file, g, make_response
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                 TableStyle, HRFlowable, PageBreak)
from reportlab.lib.enums import TA_CENTER, TA_LEFT

app = Flask(__name__)
app.config['SECRET_KEY'] = secrets.token_hex(32)
DB_PATH = os.path.join(os.path.dirname(__file__), 'dw.db')

# ════════════════════════════════════════
#  DATABASE
# ════════════════════════════════════════
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop('db', None)
    if db: db.close()

def init_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS dim_region (id INTEGER PRIMARY KEY, nom TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS dim_produit (id INTEGER PRIMARY KEY, nom TEXT NOT NULL, type_produit TEXT);
    CREATE TABLE IF NOT EXISTS dim_magasin (id INTEGER PRIMARY KEY, nom TEXT NOT NULL, region_id INTEGER);
    CREATE TABLE IF NOT EXISTS dim_commercial (id INTEGER PRIMARY KEY, nom TEXT NOT NULL, agence TEXT);
    CREATE TABLE IF NOT EXISTS dim_matiere (id INTEGER PRIMARY KEY, nom TEXT NOT NULL, type_matiere TEXT);
    CREATE TABLE IF NOT EXISTS dim_client (id INTEGER PRIMARY KEY, nom TEXT NOT NULL, sexe TEXT, niveau_etude TEXT);
    CREATE TABLE IF NOT EXISTS dim_temps (
        id INTEGER PRIMARY KEY, date_jour TEXT, mois TEXT,
        semaine INTEGER, jour_semaine TEXT, annee INTEGER
    );
    CREATE TABLE IF NOT EXISTS dim_usine (
        id INTEGER PRIMARY KEY, nom TEXT NOT NULL, region_id INTEGER
    );
    CREATE TABLE IF NOT EXISTS dim_lieu (
        id INTEGER PRIMARY KEY, departement TEXT NOT NULL, commune TEXT NOT NULL, region_id INTEGER
    );
    CREATE TABLE IF NOT EXISTS fait_principal (
        id INTEGER PRIMARY KEY,
        region_id INTEGER, produit_id INTEGER, magasin_id INTEGER,
        commercial_id INTEGER, matiere_id INTEGER, client_id INTEGER,
        temps_id INTEGER, usine_id INTEGER, lieu_id INTEGER,
        qte_matiere REAL DEFAULT 0, cout_matiere REAL DEFAULT 0,
        nb_ventes INTEGER DEFAULT 0, montant_ventes REAL DEFAULT 0,
        qte_livree REAL DEFAULT 0, population INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS utilisateurs (
        id INTEGER PRIMARY KEY,
        nom TEXT NOT NULL, prenom TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL, mot_de_passe TEXT NOT NULL,
        role TEXT DEFAULT 'decideur', actif INTEGER DEFAULT 1,
        cree_le TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL,
        token TEXT UNIQUE NOT NULL, expire_le TEXT NOT NULL,
        cree_le TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS historique_analyses (
        id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL,
        nom_analyse TEXT NOT NULL, faits_json TEXT, dims_json TEXT,
        filtres_json TEXT, nb_lignes INTEGER,
        cree_le TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)
    db.commit()
    _seed(db)
    db.close()

def _seed(db):
    if db.execute("SELECT COUNT(*) FROM fait_principal").fetchone()[0] > 0:
        return
    import random; random.seed(42)

    # dim_region
    regions = ['Dakar','Thiès','Kaolack','Saint-Louis','Ziguinchor','Louga']
    for r in regions:
        db.execute("INSERT INTO dim_region(nom) VALUES(?)", (r,))
    rids = [row[0] for row in db.execute("SELECT id FROM dim_region").fetchall()]

    # dim_produit
    produits = [('Mangue','Fruit'),('Banane','Fruit'),('Bissap','Fleur'),
                ('Ditax','Fruit'),('Bouye','Fruit'),('Gombo','Légume')]
    for p, t in produits:
        db.execute("INSERT INTO dim_produit(nom,type_produit) VALUES(?,?)", (p,t))
    pids = [row[0] for row in db.execute("SELECT id FROM dim_produit").fetchall()]

    # dim_magasin
    magasins = ['Point E','Colophane','Marché HLM','Grand Yoff','Sandaga','Liberté 6']
    for m in magasins:
        db.execute("INSERT INTO dim_magasin(nom,region_id) VALUES(?,?)", (m, random.choice(rids)))
    mids = [row[0] for row in db.execute("SELECT id FROM dim_magasin").fetchall()]

    # dim_commercial
    commerciaux = [('Abdoulaye','Plateau'),('Jules','Almadies'),('Fatou','Guédiawaye'),
                   ('Amadou','Thiès'),('Mariam','Kaolack')]
    for n, a in commerciaux:
        db.execute("INSERT INTO dim_commercial(nom,agence) VALUES(?,?)", (n,a))
    cids = [row[0] for row in db.execute("SELECT id FROM dim_commercial").fetchall()]

    # dim_matiere
    matieres = [('Coton','Fibre'),('Arachide','Oléagineux'),('Mil','Céréale'),
                ('Maïs','Céréale'),('Tomate','Légume')]
    for m, t in matieres:
        db.execute("INSERT INTO dim_matiere(nom,type_matiere) VALUES(?,?)", (m,t))
    matids = [row[0] for row in db.execute("SELECT id FROM dim_matiere").fetchall()]

    # dim_client
    clients = [('Sonacos','M','M2'),('SAR','F','L3'),('SUNEOR','M','L2'),
               ('SAED','F','M1'),('ASER','M','L1')]
    for n, s, nv in clients:
        db.execute("INSERT INTO dim_client(nom,sexe,niveau_etude) VALUES(?,?,?)", (n,s,nv))
    clids = [row[0] for row in db.execute("SELECT id FROM dim_client").fetchall()]

    # dim_temps — 2016 à 2026, tous les mois, tous les jours de la semaine
    jours = ['Lundi','Mardi','Mercredi','Jeudi','Vendredi','Samedi','Dimanche']
    noms_mois = ['Jan','Fév','Mar','Avr','Mai','Jun','Jul','Aoû','Sep','Oct','Nov','Déc']
    import calendar
    for annee in range(2016, 2027):
        for num_mois in range(1, 13):
            nom_mois = f"{noms_mois[num_mois-1]} {annee}"
            nb_jours = calendar.monthrange(annee, num_mois)[1]
            for jour in range(1, nb_jours + 1):
                import datetime
                d = datetime.date(annee, num_mois, jour)
                jour_sem = jours[d.weekday()]
                semaine  = d.isocalendar()[1]
                db.execute(
                    "INSERT INTO dim_temps(date_jour,mois,semaine,jour_semaine,annee) VALUES(?,?,?,?,?)",
                    (d.strftime('%Y-%m-%d'), nom_mois, semaine, jour_sem, annee))
    tids = [row[0] for row in db.execute("SELECT id FROM dim_temps").fetchall()]

    # dim_usine (NOUVELLE TABLE)
    usines = [('Usine Dakar',1),('Usine Thiès',2),('Usine Kaolack',3),
              ('Usine Saint-Louis',4),('Usine Ziguinchor',5)]
    for nom, rid in usines:
        db.execute("INSERT INTO dim_usine(nom,region_id) VALUES(?,?)", (nom,rid))
    uids = [row[0] for row in db.execute("SELECT id FROM dim_usine").fetchall()]

    # dim_lieu — département + commune (NOUVELLE TABLE)
    lieux = [
        ('Dakar','Plateau'), ('Dakar','Médina'), ('Dakar','Almadies'),
        ('Pikine','Pikine Nord'), ('Pikine','Pikine Sud'),
        ('Guédiawaye','Wakhinane'), ('Guédiawaye','Golf'),
        ('Rufisque','Rufisque Est'), ('Rufisque','Bambilor'),
        ('Thiès','Thiès Nord'), ('Thiès','Thiès Sud'),
        ('Kaolack','Kaolack Centre'), ('Kaolack','Ndoffane'),
        ('Saint-Louis','Saint-Louis'), ('Saint-Louis','Dagana'),
        ('Ziguinchor','Ziguinchor'), ('Ziguinchor','Oussouye'),
    ]
    for dept, commune in lieux:
        rid = rids[0] if dept == 'Dakar' else random.choice(rids)
        db.execute("INSERT INTO dim_lieu(departement,commune,region_id) VALUES(?,?,?)", (dept,commune,rid))
    lids = [row[0] for row in db.execute("SELECT id FROM dim_lieu").fetchall()]

    # fait_principal — 300 lignes avec toutes les clés étrangères
    for _ in range(300):
        db.execute(
            """INSERT INTO fait_principal
               (region_id,produit_id,magasin_id,commercial_id,matiere_id,
                client_id,temps_id,usine_id,lieu_id,
                qte_matiere,cout_matiere,nb_ventes,montant_ventes,qte_livree,population)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (random.choice(rids), random.choice(pids), random.choice(mids),
             random.choice(cids), random.choice(matids), random.choice(clids),
             random.choice(tids), random.choice(uids), random.choice(lids),
             round(random.uniform(200,8000),1),
             round(random.uniform(50000,3000000),0),
             random.randint(5,600),
             round(random.uniform(25000,8000000),0),
             round(random.uniform(10,1200),1),
             random.randint(2000,350000))
        )

    # Comptes utilisateurs
    for email, pw, nom, prenom, role in [
        ('admin@dw.sn','admin123','Admin','Système','admin'),
        ('moussa@dw.sn','decideur123','Diallo','Moussa','decideur'),
        ('fatou@dw.sn','decideur123','Sow','Fatou','decideur'),
    ]:
        h = hashlib.sha256(pw.encode()).hexdigest()
        db.execute(
            "INSERT OR IGNORE INTO utilisateurs(nom,prenom,email,mot_de_passe,role) VALUES(?,?,?,?,?)",
            (nom,prenom,email,h,role))
    db.commit()



# ════════════════════════════════════════
#  CORS
# ════════════════════════════════════════
@app.after_request
def cors(resp):
    resp.headers['Access-Control-Allow-Origin']  = '*'
    resp.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
    resp.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
    return resp

@app.before_request
def options():
    if request.method == 'OPTIONS':
        r = make_response('', 200)
        r.headers['Access-Control-Allow-Origin']  = '*'
        r.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
        r.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
        return r


# ════════════════════════════════════════
#  AUTH
# ════════════════════════════════════════
def require_auth(f):
    @wraps(f)
    def wrapped(*a, **kw):
        token = request.headers.get('Authorization','').replace('Bearer ','').strip()
        if not token: return jsonify({'error':'Token manquant'}), 401
        db  = get_db()
        now = datetime.datetime.utcnow().isoformat()
        sess = db.execute(
            "SELECT s.*, u.id uid, u.nom, u.prenom, u.email, u.role "
            "FROM sessions s JOIN utilisateurs u ON s.user_id=u.id "
            "WHERE s.token=? AND s.expire_le>? AND u.actif=1", (token, now)
        ).fetchone()
        if not sess: return jsonify({'error':'Session expirée ou invalide'}), 401
        g.user = dict(sess)
        return f(*a, **kw)
    return wrapped

def require_admin(f):
    @wraps(f)
    @require_auth
    def wrapped(*a, **kw):
        if g.user.get('role') != 'admin':
            return jsonify({'error':'Admin requis'}), 403
        return f(*a, **kw)
    return wrapped

@app.route('/api/auth/login', methods=['POST'])
def login():
    d = request.get_json() or {}
    email = d.get('email','').strip().lower()
    pw    = hashlib.sha256(d.get('password','').encode()).hexdigest()
    db    = get_db()
    user  = db.execute("SELECT * FROM utilisateurs WHERE email=? AND mot_de_passe=? AND actif=1",
                       (email, pw)).fetchone()
    if not user: return jsonify({'error':'Identifiants incorrects'}), 401
    token  = secrets.token_hex(32)
    expire = (datetime.datetime.utcnow() + datetime.timedelta(hours=8)).isoformat()
    db.execute("INSERT INTO sessions(user_id,token,expire_le) VALUES(?,?,?)",
               (user['id'], token, expire))
    db.commit()
    return jsonify({
        'token': token, 'expire_le': expire,
        'user': {'id':user['id'],'nom':user['nom'],'prenom':user['prenom'],
                 'email':user['email'],'role':user['role']}
    })

@app.route('/api/auth/logout', methods=['POST'])
@require_auth
def logout():
    token = request.headers.get('Authorization','').replace('Bearer ','').strip()
    get_db().execute("DELETE FROM sessions WHERE token=?", (token,))
    get_db().commit()
    return jsonify({'message':'Déconnecté'})

@app.route('/api/auth/me', methods=['GET'])
@require_auth
def me():
    return jsonify(g.user)

@app.route('/api/auth/register', methods=['POST'])
@require_admin
def register():
    d = request.get_json() or {}
    nom, prenom = d.get('nom','').strip(), d.get('prenom','').strip()
    email, pw   = d.get('email','').strip().lower(), d.get('password','')
    role        = d.get('role','decideur')
    if not all([nom,prenom,email,pw]):
        return jsonify({'error':'Tous les champs sont requis'}), 400
    h = hashlib.sha256(pw.encode()).hexdigest()
    try:
        get_db().execute("INSERT INTO utilisateurs(nom,prenom,email,mot_de_passe,role) VALUES(?,?,?,?,?)",
                         (nom,prenom,email,h,role))
        get_db().commit()
        return jsonify({'message':f'Utilisateur {prenom} {nom} créé'})
    except sqlite3.IntegrityError:
        return jsonify({'error':'Email déjà utilisé'}), 409

@app.route('/api/auth/users', methods=['GET'])
@require_admin
def list_users():
    rows = get_db().execute(
        "SELECT id,nom,prenom,email,role,actif,cree_le FROM utilisateurs ORDER BY cree_le DESC"
    ).fetchall()
    return jsonify([dict(r) for r in rows])

@app.route('/api/auth/users/<int:uid>', methods=['PUT'])
@require_admin
def update_user(uid):
    d = request.get_json() or {}
    db = get_db()
    if 'actif' in d: db.execute("UPDATE utilisateurs SET actif=? WHERE id=?", (d['actif'], uid))
    if 'role'  in d: db.execute("UPDATE utilisateurs SET role=? WHERE id=?",  (d['role'],  uid))
    db.commit()
    return jsonify({'message':'Mis à jour'})


# ════════════════════════════════════════
#  METADATA
# ════════════════════════════════════════
FACTS = {
    'qte_matiere':   ('Quantité matières premières','kg'),
    'cout_matiere':  ('Coût matières premières','FCFA'),
    'nb_ventes':     ('Nombre de ventes','ventes'),
    'montant_ventes':('Montant des ventes','FCFA'),
    'qte_livree':    ('Quantités livrées','unités'),
    'population':    ('Population','hab.'),
}

# ════════════════════════════════════════
# DIMS — matrice de compatibilité (lu cellule par cellule depuis le docx)
# X = compatible, p = à prévoir → les deux apparaissent dans compat[]
# vide = non applicable → exclu de compat[]
#
# Dimension          | qte_mat | cout_mat | nb_ventes | montant | qte_livr | pop
# Matières premières |    X    |    X     |           |         |    p     |
# Usine              |    X    |    X     |           |         |    p     |
# Région             |    X    |    X     |     X     |    X    |    X     |  X
# Produits           |    p    |    p     |     X     |    X    |    p     |
# Type de produit    |    X    |    X     |     p     |    p    |    p     |
# Mois               |    X    |    X     |     p     |    p    |    p     |  p
# Jour (date)        |    X    |    p     |     p     |    p    |    p     |  p
# Magasin            |         |          |     X     |    X    |    X     |
# Jour de semaine    |    X    |    p     |     X     |    X    |    p     |
# Commerciaux        |         |          |     X     |    X    |          |
# Semaine            |    p    |    p     |     p     |    p    |    X     |  p
# Clients            |         |          |     p     |    p    |          |
# Département        |    p    |    p     |     p     |    p    |    p     |  X
# Commune            |    p    |    p     |     p     |    p    |    p     |  X
# Sexe               |         |          |     X     |    X    |          |  X
# Niveau d'étude     |         |          |     X     |    p    |          |  X
# ════════════════════════════════════════

DIMS = {
    'region': {
        'table': 'dim_region', 'col': 'nom', 'join': 'region_id', 'label': 'Région',
        'compat': ['qte_matiere','cout_matiere','nb_ventes','montant_ventes','qte_livree','population'],
    },
    'matiere': {
        'table': 'dim_matiere', 'col': 'nom', 'join': 'matiere_id', 'label': 'Matière première',
        'compat': ['qte_matiere','cout_matiere','qte_livree'],
    },

    'usine': {
        'table': 'dim_usine', 'col': 'nom', 'join': 'usine_id', 'label': 'Usine',
        'compat': ['qte_matiere','cout_matiere','qte_livree'],
    },
    'produit': {
        'table': 'dim_produit', 'col': 'nom', 'join': 'produit_id', 'label': 'Produit',
        'compat': ['qte_matiere','cout_matiere','nb_ventes','montant_ventes','qte_livree'],
    },
    'type_produit': {
        'table': 'dim_produit', 'col': 'type_produit', 'join': 'produit_id', 'label': 'Type de produit',
        'compat': ['qte_matiere','cout_matiere','nb_ventes','montant_ventes','qte_livree'],
    },
    'magasin': {
        'table': 'dim_magasin', 'col': 'nom', 'join': 'magasin_id', 'label': 'Magasin',
        'compat': ['nb_ventes','montant_ventes','qte_livree'],
    },
    'commercial': {
        'table': 'dim_commercial', 'col': 'nom', 'join': 'commercial_id', 'label': 'Commercial',
        'compat': ['nb_ventes','montant_ventes'],
    },
    'client': {
        'table': 'dim_client', 'col': 'nom', 'join': 'client_id', 'label': 'Client',
        'compat': ['nb_ventes','montant_ventes'],
    },
    'sexe': {
        'table': 'dim_client', 'col': 'sexe', 'join': 'client_id', 'label': 'Sexe',
        'compat': ['nb_ventes','montant_ventes','population'],
    },
    'niveau_etude': {
        'table': 'dim_client', 'col': 'niveau_etude', 'join': 'client_id', "label": "Niveau d'étude",
        'compat': ['nb_ventes','montant_ventes','population'],
    },
    'mois': {
        'table': 'dim_temps', 'col': 'mois', 'join': 'temps_id', 'label': 'Mois',
        'compat': ['qte_matiere','cout_matiere','nb_ventes','montant_ventes','qte_livree','population'],
    },
    'jour': {
        'table': 'dim_temps', 'col': 'date_jour', 'join': 'temps_id', 'label': 'Jour (date)',
        'compat': ['qte_matiere','cout_matiere','nb_ventes','montant_ventes','qte_livree','population'],
    },
    'jour_semaine': {
        'table': 'dim_temps', 'col': 'jour_semaine', 'join': 'temps_id', 'label': 'Jour de la semaine',
        'compat': ['qte_matiere','cout_matiere','nb_ventes','montant_ventes','qte_livree'],
    },
    'semaine': {
        'table': 'dim_temps', 'col': 'semaine', 'join': 'temps_id', 'label': 'Semaine',
        'compat': ['qte_matiere','cout_matiere','nb_ventes','montant_ventes','qte_livree','population'],
    },
    'departement': {
        'table': 'dim_lieu', 'col': 'departement', 'join': 'lieu_id', 'label': 'Département',
        'compat': ['qte_matiere','cout_matiere','nb_ventes','montant_ventes','qte_livree','population'],
    },
    'commune': {
        'table': 'dim_lieu', 'col': 'commune', 'join': 'lieu_id', 'label': 'Commune',
        'compat': ['qte_matiere','cout_matiere','nb_ventes','montant_ventes','qte_livree','population'],
    },
}

@app.route('/api/meta', methods=['GET'])
@require_auth
def get_meta():
    db = get_db()
    dims_out = {}
    for did, m in DIMS.items():
        rows = db.execute(f"SELECT DISTINCT {m['col']} v FROM {m['table']} WHERE {m['col']} IS NOT NULL ORDER BY {m['col']}").fetchall()
        dims_out[did] = {'label':m['label'], 'values':[r['v'] for r in rows], 'compat':m['compat']}
    return jsonify({
        'faits': [{'id':k,'label':v[0],'unit':v[1]} for k,v in FACTS.items()],
        'dims':  dims_out
    })


# ════════════════════════════════════════
#  QUERY
# ════════════════════════════════════════
def _build_join_map(dims, filts):
    """
    Construit un dictionnaire join_col -> (alias, table).

    Plusieurs dimensions peuvent partager la même table physique et la même
    clé étrangère (ex: 'produit' et 'type_produit' pointent toutes deux vers
    dim_produit via produit_id). On utilise la clé étrangère comme identifiant
    unique d'alias, ce qui garantit un seul LEFT JOIN par clé étrangère.
    """
    all_dim_ids = list(dims) + [d for d in filts if d in DIMS and d not in dims]
    join_map = {}   # join_col -> (alias, table)
    for dim_id in all_dim_ids:
        m = DIMS[dim_id]
        jcol = m['join']
        if jcol not in join_map:
            join_map[jcol] = (f"j_{jcol}", m['table'])
    return join_map


@app.route('/api/query', methods=['POST'])
@require_auth
def run_query():
    d     = request.get_json() or {}
    faits = d.get('faits', [])
    dims  = d.get('dims',  [])
    filts = d.get('filtres', {})

    if not faits:
        return jsonify({'error': 'Selectionnez au moins un fait'}), 400
    if not dims:
        return jsonify({'error': 'Selectionnez au moins une dimension'}), 400
    for fact_id in faits:
        if fact_id not in FACTS:
            return jsonify({'error': f'Fait inconnu: {fact_id}'}), 400
    for dim_id in dims:
        if dim_id not in DIMS:
            return jsonify({'error': f'Dimension inconnue: {dim_id}'}), 400

    join_map = _build_join_map(dims, filts)

    # LEFT JOIN clauses
    join_clauses = [
        f"LEFT JOIN {table} {alias} ON f.{jcol} = {alias}.id"
        for jcol, (alias, table) in join_map.items()
    ]

    # SELECT
    sel_parts = []
    grp_parts = []
    for dim_id in dims:
        m     = DIMS[dim_id]
        alias = join_map[m['join']][0]
        expr  = f"{alias}.{m['col']}"
        sel_parts.append(f"{expr} AS {dim_id}")
        grp_parts.append(expr)
    for fact_id in faits:
        sel_parts.append(f"SUM(f.{fact_id}) AS {fact_id}")

    # WHERE
    where_parts = ["1=1"]
    params      = []
    for dim_id, val in filts.items():
        if val and val != 'all' and dim_id in DIMS:
            m     = DIMS[dim_id]
            alias = join_map[m['join']][0]
            where_parts.append(f"{alias}.{m['col']} = ?")
            params.append(val)

    group_clause = ("GROUP BY " + ", ".join(grp_parts)) if grp_parts else ""
    order_clause = ("ORDER BY " + grp_parts[0])         if grp_parts else ""

    sql_exec = (
        f"SELECT {', '.join(sel_parts)} "
        f"FROM fait_principal f "
        f"{' '.join(join_clauses)} "
        f"WHERE {' AND '.join(where_parts)} "
        f"{group_clause} {order_clause} LIMIT 500"
    )

    db = get_db()
    try:
        rows    = db.execute(sql_exec, params).fetchall()
        dataset = [dict(r) for r in rows]

        metrics = {
            fact_id: {
                'total': round(sum((row.get(fact_id) or 0) for row in dataset), 2),
                'label': FACTS[fact_id][0],
                'unit':  FACTS[fact_id][1],
            }
            for fact_id in faits
        }

        sql_disp = _sql_display(faits, dims, filts, join_map)

        nom_analyse = "Analyse du " + datetime.datetime.now().strftime('%d/%m/%Y %H:%M')
        db.execute(
            "INSERT INTO historique_analyses "
            "(user_id, nom_analyse, faits_json, dims_json, filtres_json, nb_lignes) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (g.user['uid'], nom_analyse,
             json.dumps(faits), json.dumps(dims), json.dumps(filts), len(dataset))
        )
        db.commit()

        return jsonify({
            'dataset': dataset,
            'sql':     sql_disp,
            'metrics': metrics,
            'count':   len(dataset),
        })

    except Exception as exc:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(exc)}), 500


def _sql_display(faits, dims, filts, join_map):
    """Requete SQL lisible pour affichage dans l'UI."""
    lines = ['SELECT']
    parts = []
    for dim_id in dims:
        m     = DIMS[dim_id]
        alias = join_map[m['join']][0]
        parts.append(f"  {alias}.{m['col']} AS {dim_id}")
    for fact_id in faits:
        parts.append(f"  SUM(f.{fact_id}) AS total_{fact_id}")
    lines.append(',\n'.join(parts))
    lines.append('FROM fait_principal f')
    for jcol, (alias, table) in join_map.items():
        lines.append(f"LEFT JOIN {table} {alias} ON f.{jcol} = {alias}.id")
    where = ['WHERE 1=1']
    for dim_id, val in filts.items():
        if val and val != 'all' and dim_id in DIMS:
            m     = DIMS[dim_id]
            alias = join_map[m['join']][0]
            where.append(f"  AND {alias}.{m['col']} = '{val}'")
    lines += where
    if dims:
        grp = [f"{join_map[DIMS[d]['join']][0]}.{DIMS[d]['col']}" for d in dims]
        lines.append(f"GROUP BY {', '.join(grp)}")
        lines.append(f"ORDER BY {grp[0]};")
    return '\n'.join(lines)


# ════════════════════════════════════════
#  HISTORY
# ════════════════════════════════════════
@app.route('/api/history', methods=['GET'])
@require_auth
def history():
    rows = get_db().execute(
        "SELECT * FROM historique_analyses WHERE user_id=? ORDER BY cree_le DESC LIMIT 30",
        (g.user['uid'],)
    ).fetchall()
    return jsonify([dict(r) for r in rows])

@app.route('/api/history/<int:hid>/rename', methods=['PUT'])
@require_auth
def rename(hid):
    name = (request.get_json() or {}).get('nom','').strip()
    if not name: return jsonify({'error':'Nom requis'}), 400
    get_db().execute("UPDATE historique_analyses SET nom_analyse=? WHERE id=? AND user_id=?",
                     (name, hid, g.user['uid']))
    get_db().commit()
    return jsonify({'message':'Renommé'})

@app.route('/api/history/<int:hid>', methods=['DELETE'])
@require_auth
def del_analysis(hid):
    get_db().execute("DELETE FROM historique_analyses WHERE id=? AND user_id=?",
                     (hid, g.user['uid']))
    get_db().commit()
    return jsonify({'message':'Supprimé'})


# ════════════════════════════════════════
#  PDF REPORT
# ════════════════════════════════════════
@app.route('/api/report/pdf', methods=['POST'])
@require_auth
def pdf_report():
    d       = request.get_json() or {}
    dataset = d.get('dataset', [])
    metrics = d.get('metrics', {})
    faits   = d.get('faits', [])
    dims    = d.get('dims', [])
    filts   = d.get('filtres', {})
    nom     = d.get('nom', "Rapport d'analyse")
    sql     = d.get('sql', '')
    user    = g.user
    now_str = datetime.datetime.now().strftime('%d/%m/%Y à %H:%M')

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=2*cm, rightMargin=2*cm,
                            topMargin=2.2*cm, bottomMargin=2*cm,
                            title=nom, author=f"{user['prenom']} {user['nom']}")

    C_DARK  = colors.HexColor('#0d1117')
    C_GREEN = colors.HexColor('#1a7a4a')
    C_GRAY  = colors.HexColor('#6b7280')
    C_LIGHT = colors.HexColor('#f8fafc')
    C_MID   = colors.HexColor('#e2e8f0')
    C_WHITE = colors.white
    C_ACCENT= colors.HexColor('#22c55e')
    C_BLUE  = colors.HexColor('#eef2ff')

    s_title  = ParagraphStyle('t',  fontName='Helvetica-Bold', fontSize=22, textColor=C_DARK, spaceAfter=4, leading=26)
    s_sub    = ParagraphStyle('s',  fontName='Helvetica',      fontSize=10, textColor=C_GRAY, spaceAfter=2)
    s_h2     = ParagraphStyle('h2', fontName='Helvetica-Bold', fontSize=13, textColor=C_DARK, spaceBefore=18, spaceAfter=8)
    s_body   = ParagraphStyle('b',  fontName='Helvetica',      fontSize=10, textColor=C_GRAY, leading=15)
    s_mono   = ParagraphStyle('m',  fontName='Courier',        fontSize=8.5, textColor=colors.HexColor('#1e3a5f'),
                              backColor=C_BLUE, borderPadding=(5,8,5,8), leading=13)
    s_mv     = ParagraphStyle('mv', fontName='Helvetica-Bold', fontSize=17, textColor=C_GREEN, alignment=TA_CENTER)
    s_ml     = ParagraphStyle('ml', fontName='Helvetica',      fontSize=8,  textColor=C_GRAY,  alignment=TA_CENTER)
    s_foot   = ParagraphStyle('f',  fontName='Helvetica',      fontSize=7,  textColor=C_GRAY,  alignment=TA_CENTER)

    story = []

    # ── Page de garde ──
    story.append(Paragraph("DataWarehouse Décisionnel", s_title))
    story.append(Paragraph(nom, ParagraphStyle('an', fontName='Helvetica-Bold', fontSize=15,
                                                textColor=C_GREEN, spaceAfter=4)))
    story.append(Paragraph(
        f"Généré le {now_str}  ·  {user['prenom']} {user['nom']}  ·  {user['email']}", s_sub))
    story.append(HRFlowable(width='100%', thickness=1.5, color=C_GREEN, spaceAfter=18))

    # ── Sélection ──
    story.append(Paragraph("1. Paramètres de l'analyse", s_h2))
    sel = [['Paramètre', 'Valeurs']]
    sel.append(['Faits analysés', ', '.join(FACTS.get(f, (f,))[0] for f in faits)])
    sel.append(['Dimensions', ', '.join(DIMS.get(d, {}).get('label', d) for d in dims)])
    active_filts = {k: v for k, v in filts.items() if v and v != 'all'}
    if active_filts:
        sel.append(['Filtres', ', '.join(f"{DIMS.get(k,{}).get('label',k)}={v}" for k,v in active_filts.items())])
    t_sel = Table(sel, colWidths=[5*cm, 12.5*cm])
    t_sel.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0), C_DARK), ('TEXTCOLOR',(0,0),(-1,0), C_WHITE),
        ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'), ('FONTSIZE',(0,0),(-1,-1), 10),
        ('FONTNAME',(0,1),(0,-1),'Helvetica-Bold'), ('TEXTCOLOR',(0,1),(-1,-1), C_DARK),
        ('ROWBACKGROUNDS',(0,1),(-1,-1),[C_WHITE, C_LIGHT]),
        ('GRID',(0,0),(-1,-1), 0.4, C_MID), ('PADDING',(0,0),(-1,-1), 7),
    ]))
    story.append(t_sel)

    # ── Métriques ──
    story.append(Paragraph("2. Indicateurs clés", s_h2))
    m_items = list(metrics.items())[:4]
    if m_items:
        row = [[Paragraph(f"{int(v['total']):,}".replace(',', '\xa0'), s_mv),
                Paragraph(f"{v['label']}<br/><font size='7'>{v['unit']}</font>", s_ml)]
               for _, v in m_items]
        t_m = Table([row], colWidths=[4.5*cm]*len(m_items))
        t_m.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,-1), C_LIGHT),
            ('GRID',(0,0),(-1,-1), 0.4, C_MID),
            ('PADDING',(0,0),(-1,-1), 10),
            ('ALIGN',(0,0),(-1,-1),'CENTER'),
            ('VALIGN',(0,0),(-1,-1),'MIDDLE'),
        ]))
        story.append(t_m)
    story.append(Spacer(1, 6))
    story.append(Paragraph(f"Nombre de lignes dans le dataset : {len(dataset)}", s_body))

    # ── SQL ──
    if sql:
        story.append(Paragraph("3. Requête SQL générée", s_h2))
        story.append(Paragraph(
            f"<font color='#6b7280'>La requête ci-dessous a été générée automatiquement et exécutée sur la base SQLite3.</font>",
            s_body))
        story.append(Spacer(1, 6))
        for line in sql.split('\n'):
            if line.strip():
                story.append(Paragraph(line.replace(' ', '&nbsp;').replace('<','&lt;').replace('>','&gt;'), s_mono))

    # ── Données ──
    story.append(PageBreak())
    story.append(Paragraph(f"4. Données du DataSet ({len(dataset)} lignes)", s_h2))

    if dataset:
        keys = list(dataset[0].keys())
        headers = []
        for k in keys:
            if k in DIMS:    headers.append(DIMS[k]['label'])
            elif k in FACTS: headers.append(FACTS[k][0])
            else:            headers.append(k)

        ncols  = len(keys)
        cw     = 17*cm / ncols
        t_data = [headers]
        for row in dataset[:120]:
            r = []
            for k in keys:
                v = row.get(k, '')
                if isinstance(v, float) and v == int(v): v = int(v)
                if isinstance(v, (int, float)): v = f"{v:,}".replace(',', '\xa0')
                r.append(str(v) if v is not None else '—')
            t_data.append(r)
        if len(dataset) > 120:
            t_data.append([f"… {len(dataset)-120} lignes supplémentaires"] + ['']*(ncols-1))

        t_dt = Table(t_data, colWidths=[cw]*ncols, repeatRows=1)
        t_dt.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,0), C_DARK), ('TEXTCOLOR',(0,0),(-1,0), C_WHITE),
            ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'), ('FONTSIZE',(0,0),(-1,-1), 8),
            ('FONTNAME',(0,1),(-1,-1),'Helvetica'), ('TEXTCOLOR',(0,1),(-1,-1), C_DARK),
            ('ROWBACKGROUNDS',(0,1),(-1,-1),[C_WHITE, C_LIGHT]),
            ('GRID',(0,0),(-1,-1), 0.3, C_MID),
            ('PADDING',(0,0),(-1,-1), 5), ('VALIGN',(0,0),(-1,-1),'MIDDLE'),
        ]))
        story.append(t_dt)

    # ── Pied de page ──
    story.append(Spacer(1, 24))
    story.append(HRFlowable(width='100%', thickness=0.5, color=C_MID))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        f"Rapport confidentiel · DataWarehouse Décisionnel · {now_str} · {user['prenom']} {user['nom']}",
        s_foot))

    doc.build(story)
    buf.seek(0)
    fname = f"rapport_dw_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
    return send_file(buf, mimetype='application/pdf', as_attachment=True, download_name=fname)


# ════════════════════════════════════════
#  STATS + HEALTH
# ════════════════════════════════════════
@app.route('/api/stats', methods=['GET'])
@require_auth
def stats():
    db = get_db()
    return jsonify({
        'nb_faits':    db.execute("SELECT COUNT(*) FROM fait_principal").fetchone()[0],
        'nb_users':    db.execute("SELECT COUNT(*) FROM utilisateurs WHERE actif=1").fetchone()[0],
        'nb_analyses': db.execute("SELECT COUNT(*) FROM historique_analyses WHERE user_id=?",
                                  (g.user['uid'],)).fetchone()[0],
        'nb_dims':     len(DIMS),
    })

@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({'status':'ok','db':DB_PATH,'version':'2.0.0'})


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8080,
                        help='Port d\'écoute (défaut: 8080)')
    args = parser.parse_args()

    init_db()
    print(f"\n✅  Base SQLite3 initialisée — dw.db")
    print("🔑  Comptes de démonstration :")
    print("     admin@dw.sn    / admin123      (admin)")
    print("     moussa@dw.sn   / decideur123   (décideur)")
    print("     fatou@dw.sn    / decideur123   (décideur)")
    print(f"🚀  Serveur : http://localhost:{args.port}\n")
    print("💡  Si le port est occupé : python3 app.py --port 8081\n")
    app.run(debug=True, host='0.0.0.0', port=args.port)
