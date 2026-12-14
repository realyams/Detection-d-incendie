
import sqlite3

DATABASE = "data/incendie.db"

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

cursor.execute("""
    SELECT id, temperature, humidity, wind_speed, rain, date_heure
    FROM weather_data
    ORDER BY id DESC
    LIMIT 10
""")

rows = cursor.fetchall()

print("\n===== WEATHER DATA - TEAM 08 =====\n")

if rows:
    for row in rows:
        print("ID:", row[0])
        print("Temperature:", row[1])
        print("Humidity:", row[2])
        print("Wind speed:", row[3])
        print("Rain:", row[4])
        print("Date:", row[5])
        print("-" * 35)
else:
    print("No weather data found.")

conn.close()
