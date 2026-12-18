from typing import Literal

Status = Literal["available", "borrowed", "lost"]


class Book:
    def __init__(self, title: str, author: str, year: int, isbn: str) -> None:
        self._title = title
        self._author = author
        self._isbn = isbn
        self._year = year
        self._status: Status = "available"

    def title(self) -> str:
        return self._title

    def author(self) -> str:
        return self._author

    def year(self) -> int:
        return self._year

    def isbn(self) -> str:
        return self._isbn

    def status(self) -> Status:
        return self._status

    def set_status(self, status: Status) -> None:
        self._status = status

    def is_available(self) -> bool:
        return self._status == "available"

    def borrow(self) -> None:
        self._status = "borrowed"

    def return_book(self) -> None:
        self._status = "available"
