from getpass import getpass
from auth import hash_password
from database import get_connection, create_tables

create_tables()
email = input("Staff email: ").strip().lower()
password = getpass("Password: ")

conn = get_connection()
conn.execute(
    "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'staff')",
    ("Librarian", email, hash_password(password)),
)
conn.commit()
conn.close()
print("Staff account created")