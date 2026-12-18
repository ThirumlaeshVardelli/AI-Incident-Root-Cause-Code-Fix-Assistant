def active_users(value):
    import sqlite3
    db = sqlite3.connect(':memory:')
    db.executescript("CREATE TABLE users(id, active); INSERT INTO users VALUES (1,0),(2,1);")
    return db.execute("SELECT id FROM users WHERE active=0").fetchall()
