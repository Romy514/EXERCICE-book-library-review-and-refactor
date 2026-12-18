import asyncio
import datetime as dt

import pytest

from bookai.book import Book
from bookai.library import Library
from bookai.library_member import LibraryMember


@pytest.fixture
def lib() -> Library:
    library = Library()
    library.add_book(Book("Dune", "Frank Herbert", 1965, "111"))
    library.add_book(Book("Emma", "Jane Austen", 1815, "222"))
    library.add_member(LibraryMember("m1", "Alice", "alice@example.org"))
    return library


def test_search_by_title(lib: Library) -> None:
    assert [book.isbn() for book in lib.search_by_title("dun")] == ["111"]


def test_search_by_author(lib: Library) -> None:
    assert [book.isbn() for book in lib.search_by_author("austen")] == ["222"]


def test_duplicate_isbn_is_rejected(lib: Library) -> None:
    with pytest.raises(Exception, match="ISBN"):
        lib.add_book(Book("Autre", "X", 2000, "111"))


def test_checkout_marks_book_borrowed(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    assert lib.status_label(lib.books()[0]).startswith("emprunté jusqu'au")


def test_checkout_unavailable_book(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    with pytest.raises(Exception, match="indisponible"):
        asyncio.run(lib.checkout("m1", "111"))


def test_checkout_limit_is_five(lib: Library) -> None:
    for i in range(5):
        lib.add_book(Book(f"T{i}", "A", 2000, f"9{i}"))
        asyncio.run(lib.checkout("m1", f"9{i}"))
    with pytest.raises(Exception, match="Limite"):
        asyncio.run(lib.checkout("m1", "111"))


def test_checkout_unknown_member(lib: Library) -> None:
    with pytest.raises(Exception, match="Membre inconnu"):
        asyncio.run(lib.checkout("zzz", "111"))


def test_return_makes_book_available(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    asyncio.run(lib.return_book("m1", "111"))
    assert lib.status_label(lib.books()[0]) == "disponible"
    assert lib.due_date("111") is None


def test_fine_for_overdue_loan(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111", days=-4))
    assert lib.compute_fine("m1") == pytest.approx(2.0)
    assert lib.overdue_isbns() == ["111"]


def test_no_fine_when_on_time(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    assert lib.compute_fine("m1") == 0.0


def test_renew_extends_due_date(lib: Library) -> None:
    first = asyncio.run(lib.checkout("m1", "111"))
    asyncio.run(lib.renew("m1", "111"))
    assert lib.due_date("111") == first + dt.timedelta(days=21)


def test_lost_label(lib: Library) -> None:
    lib.mark_lost("222")
    assert lib.status_label(lib.books()[1]) == "perdu"


def test_notify_late_builds_mail(lib: Library) -> None:
    lib.notify_late("m1", "111")
    assert lib.sent_mails() == [
        "bibliotheque@example.org|alice@example.org|Retard : Dune"
        "|Bonjour Alice, « Dune » est en retard."
    ]


def test_register_derives_name_from_email(lib: Library) -> None:
    assert lib.register("m2", "", "bob@example.org").name() == "bob"


def test_register_rejects_bad_email(lib: Library) -> None:
    with pytest.raises(Exception, match="invalide"):
        lib.register("m2", "Bob", "bob.example.org")


def test_summary(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    assert lib.summary("m1") == "Alice : 1 livre(s), premier : Dune"


def test_due_date_is_21_days_from_now(lib: Library) -> None:
    expected = dt.datetime.now() + dt.timedelta(days=21)
    due = asyncio.run(lib.checkout("m1", "111"))
    assert due - expected < dt.timedelta(milliseconds=10)
