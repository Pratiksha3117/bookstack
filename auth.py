import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer
from database import get_connection

bearer = HTTPBearer()

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600_000)
    return salt + "$" + hashed.hex()

def check_password(password, stored):
    salt = stored.split("$")[0]
    return hmac.compare_digest(hash_password(password, salt), stored)

def create_token(conn, user_id):
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(hours=8)
    conn.execute("INSERT INTO sessions VALUES (?, ?, ?)",
                 (token, user_id, expires.isoformat()))
    conn.commit()
    return token

def current_user(credentials=Depends(bearer)):
    conn = get_connection()
    user = conn.execute(
        """SELECT users.* FROM sessions JOIN users ON users.id = sessions.user_id
           WHERE token = ? AND expires_at > ?""",
        (credentials.credentials, datetime.now(timezone.utc).isoformat()),
    ).fetchone()
    conn.close()
    if user is None:
        raise HTTPException(401, "Please log in again")
    return dict(user)

def staff_only(user=Depends(current_user)):
    if user["role"] != "staff":
        raise HTTPException(403, "Staff only")
    return user