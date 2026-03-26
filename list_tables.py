import sqlite3
conn=sqlite3.connect('db.sqlite3')
cur=conn.cursor()
cur.execute('SELECT name FROM sqlite_master WHERE type= table;')
print(sorted(row[0] for row in cur))
