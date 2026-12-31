# BookStack

A backend for VIT Vellore's Central Library. Students can search, borrow and track books. Staff manage the catalogue and loans.

## Features
- Search by title, author, course code and language
- Borrow, return, renew and view history
- Waitlist with 48-hour holds, and a demand report for staff
- Alternative book suggestions
- Late fines and due date reminders
- Error messages in English, Hindi and Tamil

## Tech stack
Python, FastAPI, SQLite and pytest.

## Setup (Windows Command Prompt)
```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python create_staff.py
python -m uvicorn main:app --reload
```
API documentation: http://127.0.0.1:8000/docs

## Using protected endpoints
Call POST /login, copy the token, click Authorize and paste it.

## Tests
```
python -m pytest
```

## Environment variables
None are needed. Data is stored in `bookstack.db`, created automatically.sssss