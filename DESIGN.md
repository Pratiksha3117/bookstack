# Design

## Architecture
A single FastAPI app:
- `main.py`: endpoints and library rules
- `database.py`: tables and connection
- `auth.py`: passwords, tokens and roles
- `translations.py`: Hindi and Tamil messages

## Database
| Table | Purpose |
|---|---|
| users | Students and staff |
| books | Catalogue and copy counts |
| loans | Current and past borrowing |
| sessions | Login tokens |
| waitlist | Queue and holds |
| renewals | Loans already renewed |

## API
| Access | Endpoints |
|---|---|
| Public | GET /, GET /books, GET /books/{id}/alternatives, POST /register, POST /login |
| Student | POST /books/{id}/borrow, POST and DELETE /books/{id}/waitlist, POST /loans/{id}/renew, GET /my-loans, /my-waitlist, /my-reminders |
| Staff | POST /books, PUT and DELETE /books/{id}, GET /loans, POST /loans/{id}/return, GET /demand |

## Key decisions
- **SQLite:** no separate server, suitable for a project of this size.
- **BEGIN IMMEDIATE:** borrow requests run one at a time, so the last copy cannot be issued twice.
- **Staff record returns:** students cannot mark a book returned while holding it.
- **Removing a book** sets its copies to 0, keeping history.
- **Hold expiry** is checked when a queue is used, so no background job is needed.
- **Passwords** are salted and hashed.

## Assumptions
14-day loans, 3 books per student, one renewal, a fine of 5 rupees per day, and overdue books block borrowing.

## Limitations
- Email ownership is not verified.
- No logout or login rate limit, and tokens are stored unhashed.
- Search results are not paginated.
- Available copies in search include copies on hold.
- Reminders are shown in the API, not emailed. Fine payment is not tracked.
- Only error messages are translated.
- No migration tool for later schema changes.