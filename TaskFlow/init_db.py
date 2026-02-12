import sqlite3


conn = sqlite3.connect("taskflow.db")
cursor = conn.cursor()



cursor.execute(""" delete from users where id=1; """)

conn.commit()
conn.close()

print("Database updated correctly")
