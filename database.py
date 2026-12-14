
import sqlite3

connexion = sqlite3.connect("incendie.db")
curseur = connexion.cursor()

curseur.execute("""
CREATE TABLE IF NOT EXISTS capteurs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipe TEXT,
    temperature REAL,
    humidite REAL,
    fumee REAL,
    flamme REAL,
    etat INTEGER,
    nom_etat TEXT,
    date_heure DATETIME DEFAULT CURRENT_TIMESTAMP,
    uptime_ms INTEGER
)
""")

connexion.commit()
connexion.close()

print("Base de donnees et table creees avec succes !")
