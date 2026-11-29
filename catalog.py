"""Persistent catalog, circulation rules and one-time database upgrades."""
import csv
import io
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAGE_SIZE = 25
MAX_CSV_ROWS = 10000


def field(value, label, limit=160, required=True):
    if not isinstance(value, str):
        raise ValueError(f"Enter a valid {label}.")
    value = value.strip()
    if (required and not value) or len(value) > limit:
        raise ValueError(f"Check {label} (maximum {limit} characters).")
    return value


class Library:
    def __init__(self, path, empty=False):
        self.path = Path(path).resolve()
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL,
                category TEXT COLLATE NOCASE NOT NULL,
                available INTEGER NOT NULL CHECK(available IN (0,1)))""")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(books)")}
            for name in ("shelf", "borrower", "due", "source_id"):
                if name not in columns:
                    db.execute(f"ALTER TABLE books ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
            db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            if not db.execute("SELECT 1 FROM settings WHERE key='initialized'").fetchone():
                if not empty:
                    with (ROOT / "starter.csv").open(encoding="utf-8", newline="") as source:
                        records = csv.DictReader(source)
                        db.executemany("""INSERT INTO books(title, author, category, source_id, available)
                            VALUES(:title, :author, :category, :source_id, 1)""", records)
                db.executemany("INSERT INTO settings VALUES(?,?)", [
                    ("initialized", "1"), ("name", "My Library" if empty else "Smart Library"),
                ])
            db.execute("CREATE INDEX IF NOT EXISTS books_category ON books(category)")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=8)
        db.row_factory = sqlite3.Row
        return db

    def rename(self, name):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE settings SET value=? WHERE key='name'", (field(name, "library name", 80),))

    def display_books(self):
        """Original full-catalog interface, also used by older clients."""
        with closing(self.connect()) as db:
            books = [dict(row) for row in db.execute("SELECT * FROM books ORDER BY id")]
        titles = [b["title"] for b in books]
        availability = {b["id"]: bool(b["available"]) for b in books}
        categories = {b["category"] for b in books}
        available = sum(availability.values())
        status = (len(titles), available, len(titles) - available)
        return dict(books=books, categories=sorted(categories, key=str.casefold), status=status)

    def page(self, query="", category="", status="", page=1):
        clauses, params = [], []
        if query.strip():
            # Treat input literally, including %, apostrophes and underscores.
            clauses.append("""(instr(lower(title),lower(?)) OR instr(lower(author),lower(?))
                OR instr(lower(shelf),lower(?)) OR lower(printf('BK-%03d',id))=lower(?))""")
            params.extend([query.strip()] * 4)
        if category:
            clauses.append("category=?")
            params.append(category)
        if status in ("0", "1"):
            clauses.append("available=?")
            params.append(int(status))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            name = db.execute("SELECT value FROM settings WHERE key='name'").fetchone()[0]
            total, available = db.execute("SELECT COUNT(*), COALESCE(SUM(available),0) FROM books").fetchone()
            categories = [dict(row) for row in db.execute(
                "SELECT category, COUNT(*) AS n FROM books GROUP BY category ORDER BY category COLLATE NOCASE")]
            matches = db.execute("SELECT COUNT(*) FROM books" + where, params).fetchone()[0]
            pages = max(1, (matches + PAGE_SIZE - 1) // PAGE_SIZE)
            page = min(max(int(page), 1), pages)
            books = [dict(row) for row in db.execute("SELECT * FROM books" + where +
                " ORDER BY id LIMIT ? OFFSET ?", [*params, PAGE_SIZE, (page - 1) * PAGE_SIZE])]
        return dict(name=name, status=(total, available, total-available), categories=categories,
                    books=books, matches=matches, page=page, pages=pages, page_size=PAGE_SIZE)

    def insert_copy(self, db, title, author, category, shelf, known):
        title = field(title, "title", 500)
        author = field(author, "author", 300)
        category = field(category, "category")
        category = known.setdefault(category.casefold(), category)
        shelf = field(shelf, "shelf", 100, required=False)
        return db.execute("""INSERT INTO books(title,author,category,shelf,available)
            VALUES(?,?,?,?,1)""", (title,author,category,shelf)).lastrowid

    def categories(self, db):
        return {r[0].casefold(): r[0] for r in db.execute("SELECT DISTINCT category FROM books")}

    def add_book(self, title, author, category, shelf=""):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return self.insert_copy(db, title, author, category, shelf, self.categories(db))

    def import_csv(self, content):
        if not isinstance(content, str):
            raise ValueError("Choose a UTF-8 CSV file.")
        reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff"), newline=""), strict=True)
        headers = reader.fieldnames or []
        if not {"title","author","category"}.issubset(headers) or len(set(headers)) != len(headers):
            raise ValueError("Use unique column headers including title, author and category.")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            known = self.categories(db)
            count = 0
            for row in reader:
                if count >= MAX_CSV_ROWS:
                    raise ValueError("Import up to 10,000 copies at a time.")
                try:
                    if None in row:
                        raise ValueError("Too many columns. Put commas inside quoted fields.")
                    self.insert_copy(db,row["title"],row["author"],row["category"],row.get("shelf",""),known)
                except ValueError as exc:
                    raise ValueError(f"CSV line {reader.line_num}: {exc}") from exc
                count += 1
            if not count:
                raise ValueError("The file contains no book rows.")
        return count

    def issue_book(self, book_id, borrower="", due=""):
        borrower = field(borrower, "borrower reference", 80, required=False)
        if due:
            try:
                due = date.fromisoformat(due).isoformat()
            except (ValueError, TypeError):
                raise ValueError("Choose a valid due date.") from None
        self.change(book_id, 0, borrower, due or "")

    def return_book(self, book_id):
        self.change(book_id, 1, "", "")

    def change(self, book_id, available, borrower, due):
        if type(book_id) is not int or not 0 < book_id < 2**63:
            raise ValueError("Choose a valid copy.")
        with closing(self.connect()) as db, db:
            changed = db.execute("""UPDATE books SET available=?, borrower=?, due=?
                WHERE id=? AND available=?""", (available,borrower,due,book_id,1-available)).rowcount
            if not changed:
                raise ValueError("This copy is missing or its status has changed. Refresh the catalog.")
