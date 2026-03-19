# DataWarehouse Décisionnel — Guide d'installation

## Architecture

```
dw_app/
├── app.py          ← Backend Flask (API REST)
├── index.html      ← Frontend (ouvrir dans navigateur)
├── requirements.txt
├── dw.db           ← Base SQLite3 (créée au 1er lancement)
└── README.md
```

## Installation

### 1. Installer les dépendances Python

```bash
pip install flask reportlab werkzeug
```

### 2. Lancer le serveur

```bash
cd dw_app
python app.py
```

Le serveur démarre sur **http://localhost:5000**

La base SQLite3 `dw.db` est créée automatiquement avec **250 lignes de données** de démonstration.

### 3. Ouvrir le frontend

Ouvrir **index.html** dans votre navigateur (double-clic ou via un serveur local).

> **Note CORS** : Si votre navigateur bloque les requêtes, lancez un mini-serveur local :
> ```bash
> python -m http.server 8080
> # puis ouvrir http://localhost:8080/index.html
> ```

---

## Comptes de démonstration

| Email               | Mot de passe   | Rôle      |
|---------------------|----------------|-----------|
| admin@dw.sn         | admin123       | Admin     |
| moussa@dw.sn        | decideur123    | Décideur  |
| fatou@dw.sn         | decideur123    | Décideur  |

---

## Fonctionnalités

### Authentification
- Connexion par email / mot de passe
- Tokens de session (8h) stockés en SQLite3
- Rôles : `admin` et `decideur`
- Admin peut créer / activer / désactiver des utilisateurs

### Analyse (17 étapes du document)
1. Sélection des faits (cases à cocher)
2. Sélection des dimensions avec filtres/combos
3. Génération + exécution automatique de la requête SQL
4. Affichage du DataSet avec métriques
5. Graphiques (histogramme, camembert, courbe, anneau, polaire)
6. Tableau croisé dynamique avec totaux

### Export PDF
- Rapport complet avec page de garde
- Paramètres de l'analyse
- Métriques clés
- Requête SQL
- Tableau de données (max 120 lignes)
- Pied de page avec nom de l'utilisateur

### Export CSV
- Dataset brut
- Tableau croisé

### Historique
- Enregistrement automatique de chaque analyse
- Renommage et suppression

---

## Schéma de la base SQLite3

### Tables de dimensions
- `dim_region` (id, nom)
- `dim_produit` (id, nom, type_produit)
- `dim_magasin` (id, nom, region_id)
- `dim_commercial` (id, nom, agence)
- `dim_matiere` (id, nom, type_matiere)
- `dim_client` (id, nom, sexe, niveau_etude)
- `dim_temps` (id, date_jour, mois, semaine, jour_semaine, annee)

### Table de faits
- `fait_principal` (id + clés étrangères + qte_matiere + cout_matiere + nb_ventes + montant_ventes + qte_livree + population)

### Tables métier
- `utilisateurs` (id, nom, prenom, email, mot_de_passe, role, actif)
- `sessions` (id, user_id, token, expire_le)
- `historique_analyses` (id, user_id, nom_analyse, faits_json, dims_json, filtres_json, nb_lignes)

---

## API REST

| Méthode | Endpoint                   | Description                        |
|---------|----------------------------|------------------------------------|
| POST    | /api/auth/login            | Connexion                          |
| POST    | /api/auth/logout           | Déconnexion                        |
| GET     | /api/auth/me               | Utilisateur connecté               |
| POST    | /api/auth/register         | Créer un utilisateur (admin)       |
| GET     | /api/auth/users            | Lister les utilisateurs (admin)    |
| PUT     | /api/auth/users/:id        | Modifier un utilisateur (admin)    |
| GET     | /api/meta                  | Faits et dimensions disponibles    |
| POST    | /api/query                 | Exécuter une requête               |
| GET     | /api/history               | Historique des analyses            |
| PUT     | /api/history/:id/rename    | Renommer une analyse               |
| DELETE  | /api/history/:id           | Supprimer une analyse              |
| POST    | /api/report/pdf            | Générer le rapport PDF             |
| GET     | /api/stats                 | Statistiques générales             |
| GET     | /api/health                | Santé du serveur                   |

---

## Prochaines évolutions possibles

- **ETL réel** : import de fichiers CSV/Excel dans la base
- **Envoi par email** : rapport PDF envoyé par SMTP (flask-mail)
- **Multi-bases** : PostgreSQL ou MySQL en production
- **Tableau de bord** : graphiques persistants sur la page d'accueil
- **IA intégrée** : requête en langage naturel → SQL automatique
