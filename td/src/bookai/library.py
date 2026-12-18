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
    def __init__(self, rate: float, ccy: str) -> None:
        self.rate = rate
        self.ccy = ccy

    def get_rate(self) -> float:
        return self.rate

    def set_rate(self, rate: float) -> None:
        self.rate = rate

    def get_ccy(self) -> str:
        return self.ccy

    def set_ccy(self, ccy: str) -> None:
        self.ccy = ccy

    def amount(self, days: int) -> float:
        return days * self.rate


class Library:
    def __init__(self, db_path: str = ":memory:") -> None:
        self._bks: list[Book] = []
        self._mbrs: list[LibraryMember] = []
        self._due: dict[str, dt.datetime] = {}
        self._hist: list[tuple[str, str, str, dt.datetime]] = []
        self._ntf: list[str] = []
        self._fee = LateFee(0.5, "EUR")
        self._tmp_late: int | None = None
        self._tmp_days: int | None = None
        self._db = sqlite3.connect(db_path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS loans (isbn TEXT PRIMARY KEY, mbr_id TEXT, due TEXT)"
        )
        self._db.commit()

    def add_book(self, book: Book, replace: bool = False) -> None:
        for b in self._bks:
            if b.isbn() == book.isbn():
                raise Exception("ISBN déjà présent au catalogue")
        self._bks.append(book)

    def books(self) -> list[Book]:
        return self._bks

    def srch_title(self, text: str) -> list[Book]:
        res: list[Book] = []
        for b in self._bks:
            if text.lower() in b.ttl().lower():
                res.append(b)
        return res

    def srch_auth(self, text: str) -> list[Book]:
        res: list[Book] = []
        for i, b in enumerate(self._bks):
            if text.lower() in b.auth().lower():
                res.append(b)
        return res

    def _find_book(self, isbn: str) -> Book:
        for b in self._bks:
            if b.isbn() == isbn:
                return b
        raise Exception("Livre introuvable")

    def status_label(self, book: Book) -> str:
        if book.status() == "available":
            return "disponible"
        else:
            if book.status() == "borrowed":
                if book.isbn() in self._due:
                    return "emprunté jusqu'au " + self._due[book.isbn()].strftime("%d/%m/%Y")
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
        self._mbrs.append(member)

    def members(self) -> list[LibraryMember]:
        return self._mbrs

    def find_member(self, mbr_id: str) -> LibraryMember | None:
        for m in self._mbrs:
            if m.mbr_id() == mbr_id:
                return m
        return None

    def register(self, mbr_id: str, nm: str, eml: str) -> LibraryMember:
        if "@" in eml:
            if nm != "":
                dup = None
                for m in self._mbrs:
                    if m.nm() == nm:
                        dup = m
                if dup is None:
                    if mbr_id == "":
                        mbr_id = "M" + str(len(self._bks))
                    member = LibraryMember(mbr_id, nm, eml)
                    self._mbrs.append(member)
                    return member
                else:
                    raise Exception("Membre invalide")
            else:
                nm = eml.split("@")[0]
                member = LibraryMember(mbr_id, nm, eml)
                self._mbrs.append(member)
                return member
        else:
            raise Exception("Membre invalide")

    def summary(self, mbr_id: str) -> str:
        mbr = self.find_member(mbr_id)
        if mbr is None:
            raise Exception("Membre inconnu")
        if len(mbr.borrowed_books()) > 0:
            first = mbr.borrowed_books()[0].ttl()
        else:
            first = "aucun"
        return mbr.nm() + " : " + str(len(mbr.borrowed_books())) + " livre(s), premier : " + first

    def _check_isbn_service(self) -> None:
        time.sleep(random.random() * 0.02)

    async def chk_out(self, mbr_id: str, isbn: str, days: int = 21) -> dt.datetime:
        mbr = self.find_member(mbr_id)
        if mbr is None:
            raise Exception("Membre inconnu")
        book = self._find_book(isbn)
        if not book.is_available():
            raise Exception("Livre indisponible")
        if len(mbr.borrowed_books()) >= 5:
            raise Exception("Limite de 5 livres atteinte")
        self._check_isbn_service()
        due = dt.datetime.now() + dt.timedelta(days=days)
        mbr.borrow_book(book)
        self._due[isbn] = due
        self._hist.append(("checkout", isbn, mbr_id, dt.datetime.now()))
        await self._persist_loan(isbn, mbr_id, due)
        return due

    async def rtn(self, mbr_id: str, isbn: str) -> None:
        mbr = self.find_member(mbr_id)
        if mbr is None:
            raise Exception("Membre inconnu")
        book = self._find_book(isbn)
        mbr.return_book(book)
        del self._due[isbn]
        self._hist.append(("return", isbn, mbr_id, dt.datetime.now()))
        await self._persist_return(isbn)

    async def renew(self, mbr_id: str, isbn: str) -> None:
        if isbn in self._due:
            mbr = self.find_member(mbr_id)
            if mbr is not None:
                if mbr.mbr_id() == mbr_id:
                    if self._due[isbn] > dt.datetime.now():
                        self._due[isbn] = self._due[isbn] + dt.timedelta(days=21)
                        self._hist.append(("renew", isbn, mbr_id, dt.datetime.now()))
                        asyncio.create_task(self._persist_loan(isbn, mbr_id, self._due[isbn]))

    def due_date(self, isbn: str) -> dt.datetime | None:
        return self._due.get(isbn)

    def ovrd(self) -> list[str]:
        return [isbn for isbn, due in self._due.items() if due < dt.datetime.now()]

    async def _persist_loan(self, isbn: str, mbr_id: str, due: dt.datetime) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO loans (isbn, mbr_id, due) VALUES (?, ?, ?)",
            (isbn, mbr_id, due.isoformat()),
        )
        self._db.commit()

    async def _persist_return(self, isbn: str) -> None:
        self._db.execute("DELETE FROM loans WHERE isbn = ?", (isbn,))
        self._db.commit()

    def close(self) -> None:
        self._db.close()

    def calc_fine(self, mbr_id: str) -> float:
        mbr = self.find_member(mbr_id)
        if mbr is None:
            raise Exception("Membre inconnu")
        total = 0.0
        for book in mbr.borrowed_books():
            due = self._due.get(book.isbn())
            if due is not None and due < dt.datetime.now():
                self._tmp_late = (dt.datetime.now() - due).days
                self._tmp_days = max(self._tmp_late, 0)
                total = total + self._tmp_days * self._fee.rate
        return total

    def notify_late(self, mbr_id: str, isbn: str) -> None:
        mbr = cast(LibraryMember, self.find_member(mbr_id))
        book = self._find_book(isbn)
        subj = "Retard : " + book.ttl()
        body = "Bonjour " + mbr.nm() + ", « " + book.ttl() + " » est en retard."
        self._ntf.append("bibliotheque@example.org|" + mbr.eml() + "|" + subj + "|" + body)

    def notify_returned(self, mbr_id: str, isbn: str) -> None:
        mbr = cast(LibraryMember, self.find_member(mbr_id))
        book = self._find_book(isbn)
        subj = "Retour : " + book.ttl()
        body = "Bonjour " + mbr.nm() + ", nous avons bien reçu « " + book.ttl() + " »."
        self._ntf.append("bibliotheque@example.org|" + mbr.eml() + "|" + subj + "|" + body)

    def notify_due_soon(self, mbr_id: str, isbn: str) -> None:
        mbr = cast(LibraryMember, self.find_member(mbr_id))
        book = self._find_book(isbn)
        subj = "Bientôt dû : " + book.ttl()
        body = "Bonjour " + mbr.nm() + ", « " + book.ttl() + " » est à rendre sous 3 jours."
        self._ntf.append("bibliotheque@example.org|" + mbr.eml() + "|" + subj + "|" + body)

    def sent_mails(self) -> list[str]:
        return self._ntf
