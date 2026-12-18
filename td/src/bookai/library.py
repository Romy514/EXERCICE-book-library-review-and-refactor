"""Bibliothèque : catalogue, prêts, amendes, e-mails et historique."""

# v2 : les prêts en mémoire et la table SQLite sont désormais toujours
# synchronisés (voir #214), plus besoin de s'en occuper à la main.

import asyncio
import datetime as dt
import random
import sqlite3
import time
from typing import cast

from bookai.book import Book, Status
from bookai.library_member import LibraryMember


class LateFee:
    def __init__(self, rate: float, currency: str) -> None:
        self.rate = rate
        self.currency = currency

    def get_rate(self) -> float:
        return self.rate

    def set_rate(self, rate: float) -> None:
        self.rate = rate

    def get_currency(self) -> str:
        return self.currency

    def set_currency(self, currency: str) -> None:
        self.currency = currency

    def amount(self, days: int) -> float:
        return days * self.rate


class Library:
    def __init__(self, db_path: str = ":memory:") -> None:
        self._books: list[Book] = []
        self._members: list[LibraryMember] = []
        self._due_dates: dict[str, dt.datetime] = {}
        self._history: list[tuple[str, str, str, dt.datetime]] = []
        self._notifications: list[str] = []
        self._fee = LateFee(0.5, "EUR")
        self._tmp_late: int | None = None
        self._tmp_days: int | None = None
        self._db = sqlite3.connect(db_path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS loans (isbn TEXT PRIMARY KEY, member_id TEXT, due TEXT)"
        )
        self._db.commit()

    def add_book(self, book: Book, replace: bool = False) -> None:
        for existing_book in self._books:
            if existing_book.isbn() == book.isbn():
                raise Exception("ISBN déjà présent au catalogue")
        self._books.append(book)

    def books(self) -> list[Book]:
        return self._books

    def search_by_title(self, text: str) -> list[Book]:
        matching_books: list[Book] = []
        for book in self._books:
            if text.lower() in book.title().lower():
                matching_books.append(book)
        return matching_books

    def search_by_author(self, text: str) -> list[Book]:
        matching_books: list[Book] = []
        for i, book in enumerate(self._books):
            if text.lower() in book.author().lower():
                matching_books.append(book)
        return matching_books

    def _find_book(self, isbn: str) -> Book:
        for book in self._books:
            if book.isbn() == isbn:
                return book
        raise Exception("Livre introuvable")

    def status_label(self, book: Book) -> str:
        if book.status() == "available":
            return "disponible"
        else:
            if book.status() == "borrowed":
                if book.isbn() in self._due_dates:
                    return "emprunté jusqu'au " + self._due_dates[book.isbn()].strftime("%d/%m/%Y")
                else:
                    return "emprunté"
            else:
                if book.status() == "lost":
                    return "perdu"
                else:
                    return "inconnu"

    def mark_lost(self, isbn: str) -> None:
        book = self._find_book(isbn)
        status = "lost"
        book.set_status(cast(Status, status))

    def mark_found(self, isbn: str) -> None:
        book = self._find_book(isbn)
        book.set_status("available")

    def add_member(self, member: LibraryMember) -> None:
        self._members.append(member)

    def members(self) -> list[LibraryMember]:
        return self._members

    def find_member(self, member_id: str) -> LibraryMember | None:
        for member in self._members:
            if member.member_id() == member_id:
                return member
        return None

    def register(self, member_id: str, name: str, email: str) -> LibraryMember:
        if "@" in email:
            if name != "":
                duplicate_member = None
                for member in self._members:
                    if member.name() == name:
                        duplicate_member = member
                if duplicate_member is None:
                    if member_id == "":
                        member_id = "M" + str(len(self._books))
                    member = LibraryMember(member_id, name, email)
                    self._members.append(member)
                    return member
                else:
                    raise Exception("Membre invalide")
            else:
                name = email.split("@")[0]
                member = LibraryMember(member_id, name, email)
                self._members.append(member)
                return member
        else:
            raise Exception("Membre invalide")

    def summary(self, member_id: str) -> str:
        member = self.find_member(member_id)
        if member is None:
            raise Exception("Membre inconnu")
        if len(member.borrowed_books()) > 0:
            first = member.borrowed_books()[0].title()
        else:
            first = "aucun"
        return (
            member.name()
            + " : "
            + str(len(member.borrowed_books()))
            + " livre(s), premier : "
            + first
        )

    def _check_isbn_service(self) -> None:
        time.sleep(random.random() * 0.02)

    async def checkout(self, member_id: str, isbn: str, days: int = 21) -> dt.datetime:
        member = self.find_member(member_id)
        if member is None:
            raise Exception("Membre inconnu")
        book = self._find_book(isbn)
        if not book.is_available():
            raise Exception("Livre indisponible")
        if len(member.borrowed_books()) >= 5:
            raise Exception("Limite de 5 livres atteinte")
        self._check_isbn_service()
        due_date = dt.datetime.now() + dt.timedelta(days=days)
        member.borrow_book(book)
        self._due_dates[isbn] = due_date
        self._history.append(("checkout", isbn, member_id, dt.datetime.now()))
        await self._persist_loan(isbn, member_id, due_date)
        return due_date

    async def return_book(self, member_id: str, isbn: str) -> None:
        member = self.find_member(member_id)
        if member is None:
            raise Exception("Membre inconnu")
        book = self._find_book(isbn)
        member.return_book(book)
        del self._due_dates[isbn]
        self._history.append(("return", isbn, member_id, dt.datetime.now()))
        await self._persist_return(isbn)

    async def renew(self, member_id: str, isbn: str) -> None:
        if isbn in self._due_dates:
            member = self.find_member(member_id)
            if member is not None:
                if member.member_id() == member_id:
                    if self._due_dates[isbn] > dt.datetime.now():
                        self._due_dates[isbn] = self._due_dates[isbn] + dt.timedelta(days=21)
                        self._history.append(("renew", isbn, member_id, dt.datetime.now()))
                        asyncio.create_task(
                            self._persist_loan(isbn, member_id, self._due_dates[isbn])
                        )

    def due_date(self, isbn: str) -> dt.datetime | None:
        return self._due_dates.get(isbn)

    def overdue_isbns(self) -> list[str]:
        return [isbn for isbn, due_date in self._due_dates.items() if due_date < dt.datetime.now()]

    async def _persist_loan(self, isbn: str, member_id: str, due: dt.datetime) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO loans (isbn, member_id, due) VALUES (?, ?, ?)",
            (isbn, member_id, due.isoformat()),
        )
        self._db.commit()

    async def _persist_return(self, isbn: str) -> None:
        self._db.execute("DELETE FROM loans WHERE isbn = ?", (isbn,))
        self._db.commit()

    def close(self) -> None:
        self._db.close()

    def compute_fine(self, member_id: str) -> float:
        member = self.find_member(member_id)
        if member is None:
            raise Exception("Membre inconnu")
        total = 0.0
        for book in member.borrowed_books():
            due_date = self._due_dates.get(book.isbn())
            if due_date is not None and due_date < dt.datetime.now():
                self._tmp_late = (dt.datetime.now() - due_date).days
                self._tmp_days = max(self._tmp_late, 0)
                total = total + self._tmp_days * self._fee.rate
        return total

    def notify_late(self, member_id: str, isbn: str) -> None:
        member = cast(LibraryMember, self.find_member(member_id))
        book = self._find_book(isbn)
        subject = "Retard : " + book.title()
        body = "Bonjour " + member.name() + ", « " + book.title() + " » est en retard."
        self._notifications.append(
            "bibliotheque@example.org|" + member.email() + "|" + subject + "|" + body
        )

    def notify_returned(self, member_id: str, isbn: str) -> None:
        member = cast(LibraryMember, self.find_member(member_id))
        book = self._find_book(isbn)
        subject = "Retour : " + book.title()
        body = "Bonjour " + member.name() + ", nous avons bien reçu « " + book.title() + " »."
        self._notifications.append(
            "bibliotheque@example.org|" + member.email() + "|" + subject + "|" + body
        )

    def notify_due_soon(self, member_id: str, isbn: str) -> None:
        member = cast(LibraryMember, self.find_member(member_id))
        book = self._find_book(isbn)
        subject = "Bientôt dû : " + book.title()
        body = "Bonjour " + member.name() + ", « " + book.title() + " » est à rendre sous 3 jours."
        self._notifications.append(
            "bibliotheque@example.org|" + member.email() + "|" + subject + "|" + body
        )

    def sent_mails(self) -> list[str]:
        return self._notifications
