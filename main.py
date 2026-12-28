from fastapi import Depends
from auth import hash_password, check_password, create_token, staff_only
import sqlite3
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from database import get_connection, create_tables

app = FastAPI(title="BookStack")
create_tables()

# What a new book must contain
class Book(BaseModel):
    isbn: str
    title: str
    author: str
    course_code: str | None = None
    subject: str
    language: str = "English"
    total_copies: int = Field(ge=0)

@app.get("/")
def home():
    return {"message": "Welcome to BookStack"}

@app.post("/books", status_code=201, dependencies=[Depends(staff_only)])
def add_book(book: Book):
    conn = get_connection()
    try:
        cursor = conn.execute(
            """INSERT INTO books (isbn, title, author, course_code, subject,
               language, total_copies, available_copies)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (book.isbn, book.title, book.author, book.course_code,
             book.subject, book.language, book.total_copies, book.total_copies),
        )
        conn.commit()
        return {"id": cursor.lastrowid, "message": "Book added"}
    except sqlite3.IntegrityError:
        raise HTTPException(409, "A book with this ISBN already exists")
    finally:
        conn.close()

@app.get("/books")
def search_books(q: str = "", course_code: str = "", language: str = ""):
    sql = "SELECT * FROM books WHERE (title LIKE ? OR author LIKE ?)"
    values = [f"%{q}%", f"%{q}%"]

    if course_code:
        sql += " AND UPPER(course_code) = UPPER(?)"
        values.append(course_code)

    if language:
        sql += " AND UPPER(language) = UPPER(?)"
        values.append(language)

    conn = get_connection()
    rows = conn.execute(sql, values).fetchall()
    conn.close()
    return [dict(row) for row in rows]
class NewUser(BaseModel):
    name: str
    email: str
    password: str = Field(min_length=8)

class Login(BaseModel):
    email: str
    password: str

@app.post("/register", status_code=201)
def register(user: NewUser):
    email = user.email.strip().lower()
    if not email.endswith("@vitstudent.ac.in"):
        raise HTTPException(400, "Use your VIT student email")
    conn = get_connection()
    try:
        conn.execute("INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                     (user.name, email, hash_password(user.password)))
        conn.commit()
        return {"message": "Registered"}
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Email already registered")
    finally:
        conn.close()

@app.post("/login")
def login(details: Login):
    conn = get_connection()
    try:
        user = conn.execute("SELECT * FROM users WHERE email = ?",
                            (details.email.strip().lower(),)).fetchone()
        if user is None or not check_password(details.password, user["password_hash"]):
            raise HTTPException(401, "Wrong email or password")
        return {"token": create_token(conn, user["id"])}
    finally:
        conn.close()    