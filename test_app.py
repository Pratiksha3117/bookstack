from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from auth import hash_password
from database import create_tables, get_connection
from main import app

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # use a fresh, temporary database
    create_tables()
    return TestClient(app)

def login(client, email):
    r = client.post("/login", json={"email": email, "password": "testpass123"})
    return {"Authorization": "Bearer " + r.json()["token"]}

def student(client, n=1):
    email = f"s{n}@vitstudent.ac.in"
    client.post("/register", json={"name": "S", "email": email, "password": "testpass123"})
    return login(client, email)

def staff(client):
    conn = get_connection()
    conn.execute("INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'staff')",
                 ("Lib", "lib@vit.ac.in", hash_password("testpass123")))
    conn.commit()
    conn.close()
    return login(client, "lib@vit.ac.in")

def add_book(client, lib, n=1, copies=1):
    book = {"isbn": str(n), "title": f"Book {n}", "author": "A",
            "subject": "CS", "total_copies": copies}
    return client.post("/books", json=book, headers=lib).json()["id"]

def borrow(client, book_id, user):
    return client.post(f"/books/{book_id}/borrow", headers=user)

def test_borrow_and_return(client):
    lib, s = staff(client), student(client)
    book = add_book(client, lib)
    assert borrow(client, book, s).status_code == 201
    assert borrow(client, book, s).status_code == 409
    assert client.post("/loans/1/return", headers=s).status_code == 403
    assert client.post("/loans/1/return", headers=lib).status_code == 200
    assert client.post("/loans/1/return", headers=lib).status_code == 409
    assert len(client.get("/my-loans", headers=s).json()) == 1

def test_borrow_limit(client):
    lib, s = staff(client), student(client)
    books = [add_book(client, lib, n) for n in range(1, 5)]
    codes = [borrow(client, b, s).status_code for b in books]
    assert codes == [201, 201, 201, 409]

def test_last_copy_goes_to_only_one_student(client):
    book = add_book(client, staff(client))
    users = [student(client, n) for n in range(5)]
    with ThreadPoolExecutor(5) as pool:
        codes = list(pool.map(lambda u: borrow(client, book, u).status_code, users))
    assert sorted(codes) == [201, 409, 409, 409, 409]

def test_waitlist_hold(client):
    lib = staff(client)
    a, b, c = student(client, 1), student(client, 2), student(client, 3)
    book = add_book(client, lib)
    borrow(client, book, a)
    r = client.post(f"/books/{book}/waitlist", headers=b)
    assert r.json()["position"] == 1
    assert client.post("/loans/1/renew", headers=a).status_code == 409
    client.post("/loans/1/return", headers=lib)
    assert borrow(client, book, c).status_code == 409  # held for b
    assert borrow(client, book, b).status_code == 201

def test_overdue_and_fine(client):
    lib, s = staff(client), student(client)
    first, second = add_book(client, lib, 1), add_book(client, lib, 2)
    borrow(client, first, s)
    conn = get_connection()
    conn.execute("UPDATE loans SET due_at = '2020-01-01T00:00:00+00:00'")
    conn.commit()
    conn.close()
    assert borrow(client, second, s).status_code == 409
    assert client.get("/my-reminders", headers=s).json()[0]["fine"] > 0

def test_renew_only_once(client):
    lib, s = staff(client), student(client)
    borrow(client, add_book(client, lib), s)
    assert client.post("/loans/1/renew", headers=s).status_code == 200
    assert client.post("/loans/1/renew", headers=s).status_code == 409

def test_access_rules(client):
    assert client.post("/books/1/borrow").status_code in (401, 403)
    assert client.post("/books", json={}, headers=student(client)).status_code == 403
    bad = {"name": "X", "email": "x@gmail.com", "password": "testpass123"}
    assert client.post("/register", json=bad).status_code == 400

def test_alternatives_and_hindi(client):
    lib = staff(client)
    first = add_book(client, lib, 1)
    add_book(client, lib, 2)
    result = client.get(f"/books/{first}/alternatives").json()
    assert [b["title"] for b in result] == ["Book 2"]
    r = client.get("/books/999/alternatives?lang=hi")
    assert r.json()["detail"] == "किताब नहीं मिली"