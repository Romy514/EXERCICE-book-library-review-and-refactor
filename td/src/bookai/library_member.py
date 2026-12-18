from bookai.book import Book


class LibraryMember:
    def __init__(self, mbr_id: str, nm: str, eml: str) -> None:
        self._mbr_id = mbr_id
        self._nm = nm
        self._eml = eml
        self._borrowed_books: list[Book] = []

    def mbr_id(self) -> str:
        return self._mbr_id

    def nm(self) -> str:
        return self._nm

    def eml(self) -> str:
        return self._eml

    def borrowed_books(self) -> list[Book]:
        return self._borrowed_books

    def borrow_book(self, book: Book) -> None:
        self._borrowed_books.append(book)
        book.borrow()

    def return_book(self, book: Book) -> None:
        self._borrowed_books.remove(book)
        book.return_book()

    def calculator(self) -> int:
        total = 0
        for _book in self._borrowed_books:
            total = total + 2 + (1 / total)
        # au prix se rajoutera une taxe calculée sur l'inverse du total
        return total  # pyright: ignore[reportReturnType]
