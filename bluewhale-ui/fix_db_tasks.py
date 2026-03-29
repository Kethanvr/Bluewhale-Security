import sqlite3

conn = sqlite3.connect('/home/kethanvr/Documents/Main-Projects/bluewhale/backend/bluewhale.db')
cursor = conn.cursor()

cursor.execute("UPDATE audit_tasks SET status = 'failed' WHERE status IN ('pending', 'running')")
conn.commit()
print("Updated tasks: ", cursor.rowcount)
conn.close()
