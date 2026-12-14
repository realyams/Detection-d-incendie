
import sqlite3

# 1. Connexion a la base de donnees
connexion = sqlite3.connect("data/incendie.db")
curseur = connexion.cursor()

# 2. Recuperer toutes les donnees
curseur.execute("SELECT * FROM capteurs")

# 3. Recuperer les resultats
resultats = curseur.fetchall()

# 4. Afficher les donnees
print("\n========== DONNEES DES CAPTEURS ==========")

for ligne in resultats:
    print("------------------------------------------")
    print("ID          :", ligne[0])
    print("Equipe      :", ligne[1])
    print("Temperature :", ligne[2], "C")
    print("Humidite    :", ligne[3], "%")
    print("Fumee       :", ligne[4], "%")
    print("Flamme      :", ligne[5], "%")
    print("Etat        :", ligne[6])
    print("Nom etat    :", ligne[7])
    print("Date/heure  :", ligne[8])
    print("Uptime      :", ligne[9], "ms")

print("------------------------------------------")
print("Nombre total de mesures :", len(resultats))

# 5. Fermer la connexion
connexion.close()
