
import sqlite3

# 1. Connexion a la base de donnees
connexion = sqlite3.connect("incendie.db")
curseur = connexion.cursor()

# 2. Donnees de test inspirees de notre projet Wokwi
donnees = [
    ("08", 25.5, 60.0, 20.0, 10.0, 0, "NORMAL", 2000),

    ("08", 46.0, 40.0, 68.0, 50.0, 1, "ALERTE PRECOCE", 4000),

    ("08", 55.0, 25.0, 90.0, 80.0, 2, "INCENDIE CONFIRME", 6000)
]

# 3. Insertion des donnees dans la table capteurs
curseur.executemany("""
INSERT INTO capteurs
(equipe, temperature, humidite, fumee, flamme,
 etat, nom_etat, uptime_ms)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
""", donnees)

# 4. Enregistrement des donnees
connexion.commit()

# 5. Fermeture de la connexion
connexion.close()

print("Les donnees ont ete inserees avec succes !")
