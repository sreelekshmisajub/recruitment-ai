import sqlite3
conn = sqlite3.connect('db.sqlite3')
cursor = conn.cursor()
cursor.execute("SELECT username,email,date_joined FROM users_user WHERE role = 'candidate' LIMIT 5")
for row in cursor.fetchall():
    print(row)
