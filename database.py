import sqlite3
import json

DB_PATH = "settings.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Users table
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        first_name TEXT,
        premium INTEGER DEFAULT 0,
        joined_date INTEGER
    )''')
    # Settings table (key-value)
    c.execute('''CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )''')
    # Logs for payment requests
    c.execute('''CREATE TABLE IF NOT EXISTS payment_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        photo_file_id TEXT,
        timestamp INTEGER,
        status TEXT DEFAULT 'pending'
    )''')
    conn.commit()
    conn.close()

def get_setting(key, default=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else default

def set_setting(key, value):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()

def add_user(user_id, username, first_name, joined_date):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, username, first_name, joined_date, premium) VALUES (?, ?, ?, ?, 0)",
              (user_id, username, first_name, joined_date))
    conn.commit()
    conn.close()

def set_premium(user_id, premium=1):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET premium = ? WHERE user_id = ?", (premium, user_id))
    conn.commit()
    conn.close()

def is_premium(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT premium FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row[0] == 1 if row else False

def total_users():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users")
    count = c.fetchone()[0]
    conn.close()
    return count

def add_payment_log(user_id, username, photo_file_id, timestamp):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO payment_logs (user_id, username, photo_file_id, timestamp, status) VALUES (?, ?, ?, ?, 'pending')",
              (user_id, username, photo_file_id, timestamp))
    log_id = c.lastrowid
    conn.commit()
    conn.close()
    return log_id

def get_pending_logs():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, user_id, username, photo_file_id, timestamp FROM payment_logs WHERE status = 'pending' ORDER BY timestamp DESC")
    rows = c.fetchall()
    conn.close()
    return rows

def update_log_status(log_id, status):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE payment_logs SET status = ? WHERE id = ?", (status, log_id))
    conn.commit()
    conn.close()