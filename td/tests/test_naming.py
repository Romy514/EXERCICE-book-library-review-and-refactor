import pytest

from bookai.book import Book
from bookai.library import Library
from bookai.library_member import LibraryMember

EXPECTED = [
    (Book, "title"),
    (Book, "author"),
    (Book, "year"),
    (LibraryMember, "member_id"),
    (LibraryMember, "name"),
    (LibraryMember, "email"),
    (Library, "search_by_title"),
    (Library, "search_by_author"),
    (Library, "checkout"),
    (Library, "return_book"),
    (Library, "overdue_isbns"),
    (Library, "compute_fine"),
]


@pytest.mark.parametrize(("cls", "name"), EXPECTED)
def test_expected_name(cls: type, name: str) -> None:
    assert hasattr(cls, name), f"{cls.__name__} devrait avoir « {name} »"
