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

@app.post("/books", status_code=201)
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