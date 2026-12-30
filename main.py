import math
from fastapi import Request
from fastapi.responses import JSONResponse
from translations import choose_language, translate
from datetime import datetime, timedelta, timezone
from auth import current_user
from fastapi import Depends
from auth import hash_password, check_password, create_token, staff_only
import sqlite3
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from database import get_connection, create_tables

app = FastAPI(title="BookStack", dependencies=[Depends(choose_language)])

@app.exception_handler(HTTPException)
def translated_error(request: Request, error: HTTPException):
    lang = request.query_params.get("lang", "en")
    return JSONResponse({"detail": translate(error.detail, lang)},
                        status_code=error.status_code, headers=error.headers)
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
    sql = "SELECT * FROM books WHERE total_copies > 0 AND (title LIKE ? OR author LIKE ?)"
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

def now_text():
    return datetime.now(timezone.utc).isoformat()

def student_only(user=Depends(current_user)):
    if user["role"] != "student":
        raise HTTPException(403, "Students only")
    return user

@app.post("/books/{book_id}/borrow", status_code=201)
def borrow_book(book_id: int, user=Depends(student_only)):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        book = conn.execute("SELECT * FROM books WHERE id = ? AND total_copies > 0",
                            (book_id,)).fetchone()
        if book is None:
            raise HTTPException(404, "Book not found")
        loans = conn.execute("SELECT * FROM loans WHERE user_id = ? AND returned_at IS NULL",
                             (user["id"],)).fetchall()
        for loan in loans:
            if loan["due_at"] < now_text():
                raise HTTPException(409, "Return your overdue books first")
            if loan["book_id"] == book_id:
                raise HTTPException(409, "You already have this book")
        if len(loans) >= 3:
            raise HTTPException(409, "Borrowing limit reached")

        update_queue(conn, book_id)
        mine = conn.execute("SELECT * FROM waitlist WHERE user_id = ? AND book_id = ?",
                            (user["id"], book_id)).fetchone()
        has_hold = mine is not None and mine["hold_until"] is not None
        free = book["available_copies"] - count_holds(conn, book_id)
        if book["available_copies"] == 0 or (not has_hold and free <= 0):
            raise HTTPException(409, "No free copy. You can join the waitlist")

        due = (datetime.now(timezone.utc) + timedelta(days=14)).isoformat()
        conn.execute("UPDATE books SET available_copies = available_copies - 1 WHERE id = ?",
                     (book_id,))
        conn.execute("INSERT INTO loans (user_id, book_id, borrowed_at, due_at) VALUES (?, ?, ?, ?)",
                     (user["id"], book_id, now_text(), due))
        conn.execute("DELETE FROM waitlist WHERE user_id = ? AND book_id = ?",
                     (user["id"], book_id))
        conn.commit()
        return {"message": "Book borrowed", "due_at": due}
    finally:
        conn.close()

FINE_PER_DAY = 5

def fine_for(loan):
    end = datetime.fromisoformat(loan["returned_at"] or now_text())
    late = (end - datetime.fromisoformat(loan["due_at"])).total_seconds()
    return max(0, math.ceil(late / 86400)) * FINE_PER_DAY

def get_loans(where, values):
    conn = get_connection()
    rows = conn.execute(
        """SELECT loans.*, books.title, users.name AS student FROM loans
           JOIN books ON books.id = loans.book_id
           JOIN users ON users.id = loans.user_id """ + where + " ORDER BY loans.id DESC",
        values).fetchall()
    conn.close()
    return [dict(row, fine=fine_for(row)) for row in rows]

@app.get("/my-loans")
def my_loans(current: bool = False, user=Depends(student_only)):
    where = "WHERE loans.user_id = ?"
    if current:
        where += " AND returned_at IS NULL"
    return get_loans(where, (user["id"],))

@app.get("/loans", dependencies=[Depends(staff_only)])
def all_loans(overdue: bool = False):
    if overdue:
        return get_loans("WHERE returned_at IS NULL AND due_at < ?", (now_text(),))
    return get_loans("", ())

@app.post("/loans/{loan_id}/return", dependencies=[Depends(staff_only)])
def return_book(loan_id: int):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        loan = conn.execute("SELECT * FROM loans WHERE id = ?", (loan_id,)).fetchone()
        if loan is None:
            raise HTTPException(404, "Loan not found")
        if loan["returned_at"]:
            raise HTTPException(409, "Already returned")
        conn.execute("UPDATE loans SET returned_at = ? WHERE id = ?", (now_text(), loan_id))
        conn.execute("UPDATE books SET available_copies = available_copies + 1 WHERE id = ?",
                     (loan["book_id"],))
        update_queue(conn, loan["book_id"])
        conn.commit()
        return {"message": "Book returned"}
    finally:
        conn.close()

@app.put("/books/{book_id}", dependencies=[Depends(staff_only)])
def edit_book(book_id: int, book: Book):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        old = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        if old is None:
            raise HTTPException(404, "Book not found")
        on_loan = old["total_copies"] - old["available_copies"]
        if book.total_copies < on_loan:
            raise HTTPException(409, "More copies than that are on loan")
        conn.execute(
            """UPDATE books SET isbn = ?, title = ?, author = ?, course_code = ?,
               subject = ?, language = ?, total_copies = ?, available_copies = ?
               WHERE id = ?""",
            (book.isbn, book.title, book.author, book.course_code, book.subject,
             book.language, book.total_copies, book.total_copies - on_loan, book_id))
        update_queue(conn, book_id)
        conn.commit()
        return {"message": "Book updated"}
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Another book has this ISBN")
    finally:
        conn.close()

@app.delete("/books/{book_id}", dependencies=[Depends(staff_only)])
def remove_book(book_id: int):
    conn = get_connection()
    result = conn.execute(
        """UPDATE books SET total_copies = 0, available_copies = 0
           WHERE id = ? AND available_copies = total_copies""", (book_id,))
    conn.execute("DELETE FROM waitlist WHERE book_id IN (SELECT id FROM books WHERE id = ? AND total_copies = 0)", (book_id,))
    conn.commit()
    conn.close()
    if result.rowcount == 0:
        raise HTTPException(409, "Book not found or still on loan")
    return {"message": "Book removed"}
def count_holds(conn, book_id):
    return conn.execute(
        "SELECT COUNT(*) FROM waitlist WHERE book_id = ? AND hold_until IS NOT NULL",
        (book_id,)).fetchone()[0]

def update_queue(conn, book_id):
    # remove expired holds, then give spare copies to the next in line
    conn.execute("DELETE FROM waitlist WHERE book_id = ? AND hold_until < ?",
                 (book_id, now_text()))
    book = conn.execute("SELECT available_copies FROM books WHERE id = ?",
                        (book_id,)).fetchone()
    spare = book["available_copies"] - count_holds(conn, book_id)
    if spare > 0:
        until = (datetime.now(timezone.utc) + timedelta(hours=48)).isoformat()
        conn.execute(
            """UPDATE waitlist SET hold_until = ? WHERE id IN
               (SELECT id FROM waitlist WHERE book_id = ? AND hold_until IS NULL
                ORDER BY id LIMIT ?)""", (until, book_id, spare))

@app.post("/books/{book_id}/waitlist", status_code=201)
def join_waitlist(book_id: int, user=Depends(student_only)):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        book = conn.execute("SELECT * FROM books WHERE id = ? AND total_copies > 0",
                            (book_id,)).fetchone()
        if book is None:
            raise HTTPException(404, "Book not found")
        key = (user["id"], book_id)
        if conn.execute("SELECT 1 FROM loans WHERE user_id = ? AND book_id = ? AND returned_at IS NULL",
                        key).fetchone():
            raise HTTPException(409, "You already have this book")
        update_queue(conn, book_id)
        if conn.execute("SELECT 1 FROM waitlist WHERE user_id = ? AND book_id = ?", key).fetchone():
            raise HTTPException(409, "You are already on the waitlist")
        if book["available_copies"] > count_holds(conn, book_id):
            raise HTTPException(409, "A copy is free, borrow it now")
        conn.execute("INSERT INTO waitlist (user_id, book_id) VALUES (?, ?)", key)
        position = conn.execute("SELECT COUNT(*) FROM waitlist WHERE book_id = ?",
                                (book_id,)).fetchone()[0]
        conn.commit()
        return {"message": "Added to waitlist", "position": position}
    finally:
        conn.close()

@app.delete("/books/{book_id}/waitlist")
def leave_waitlist(book_id: int, user=Depends(student_only)):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        result = conn.execute("DELETE FROM waitlist WHERE user_id = ? AND book_id = ?",
                              (user["id"], book_id))
        if result.rowcount == 0:
            raise HTTPException(404, "You are not on this waitlist")
        update_queue(conn, book_id)
        conn.commit()
        return {"message": "Left the waitlist"}
    finally:
        conn.close()

def refresh_all_queues(conn):
    conn.execute("BEGIN IMMEDIATE")
    for row in conn.execute("SELECT DISTINCT book_id FROM waitlist").fetchall():
        update_queue(conn, row["book_id"])
    conn.commit()

@app.get("/my-waitlist")
def my_waitlist(user=Depends(student_only)):
    conn = get_connection()
    refresh_all_queues(conn)
    rows = conn.execute(
        """SELECT w.book_id, books.title, w.hold_until,
           (SELECT COUNT(*) FROM waitlist x
            WHERE x.book_id = w.book_id AND x.id <= w.id) AS position
           FROM waitlist w JOIN books ON books.id = w.book_id
           WHERE w.user_id = ?""", (user["id"],)).fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.get("/demand", dependencies=[Depends(staff_only)])
def demand_report():
    conn = get_connection()
    refresh_all_queues(conn)
    rows = conn.execute(
        """SELECT books.id, books.title, books.total_copies,
           COUNT(waitlist.id) AS students_waiting
           FROM waitlist JOIN books ON books.id = waitlist.book_id
           GROUP BY books.id ORDER BY students_waiting DESC""").fetchall()
    conn.close()
    return [dict(row) for row in rows]
@app.get("/books/{book_id}/alternatives")
def alternatives(book_id: int):
    conn = get_connection()
    try:
        refresh_all_queues(conn)
        book = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        if book is None:
            raise HTTPException(404, "Book not found")
        rows = conn.execute(
            """SELECT books.*, available_copies -
                 (SELECT COUNT(*) FROM waitlist
                  WHERE book_id = books.id AND hold_until IS NOT NULL) AS free_copies
               FROM books
               WHERE id != ? AND free_copies > 0
                 AND (UPPER(course_code) = UPPER(?) OR UPPER(subject) = UPPER(?))
               ORDER BY COALESCE(UPPER(course_code) = UPPER(?), 0) DESC, free_copies DESC""",
            (book_id, book["course_code"], book["subject"], book["course_code"])).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()
@app.post("/loans/{loan_id}/renew")
def renew_loan(loan_id: int, user=Depends(student_only)):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        loan = conn.execute(
            "SELECT * FROM loans WHERE id = ? AND user_id = ? AND returned_at IS NULL",
            (loan_id, user["id"])).fetchone()
        if loan is None:
            raise HTTPException(404, "Loan not found")
        if loan["due_at"] < now_text():
            raise HTTPException(409, "Overdue books cannot be renewed")
        if conn.execute("SELECT 1 FROM renewals WHERE loan_id = ?", (loan_id,)).fetchone():
            raise HTTPException(409, "Already renewed once")
        update_queue(conn, loan["book_id"])
        if conn.execute("SELECT 1 FROM waitlist WHERE book_id = ?", (loan["book_id"],)).fetchone():
            raise HTTPException(409, "Students are waiting for this book")
        due = (datetime.fromisoformat(loan["due_at"]) + timedelta(days=14)).isoformat()
        conn.execute("UPDATE loans SET due_at = ? WHERE id = ?", (due, loan_id))
        conn.execute("INSERT INTO renewals (loan_id) VALUES (?)", (loan_id,))
        conn.commit()
        return {"message": "Renewed", "due_at": due}
    finally:
        conn.close()

@app.get("/my-reminders")
def my_reminders(user=Depends(student_only)):
    soon = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    loans = get_loans("WHERE loans.user_id = ? AND returned_at IS NULL AND due_at < ?",
                      (user["id"], soon))
    for loan in loans:
        loan["reminder"] = "Overdue" if loan["due_at"] < now_text() else "Due soon"
    return loans