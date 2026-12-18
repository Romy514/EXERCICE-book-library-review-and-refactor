from bookai.book import Book


def test_new_book_is_available() -> None:
    book = Book("Dune", "Frank Herbert", 1965, "111")
    assert book.is_available()


def test_borrow_then_return() -> None:
    book = Book("Dune", "Frank Herbert", 1965, "111")
    book.borrow()
    assert not book.is_available()
    book.return_book()
    assert book.is_available()
