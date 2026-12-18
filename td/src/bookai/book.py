from typing import Literal

Status = Literal["available", "borrowed", "lost"]


class Book:
    def __init__(self, ttl: str, auth: str, yr: int, isbn: str) -> None:
        self._ttl = ttl
        self._auth = auth
        self._isbn = isbn
        self._yr = yr
        self._status: Status = "available"

    def ttl(self) -> str:
        return self._ttl

    def auth(self) -> str:
        return self._auth

    def yr(self) -> int:
        return self._yr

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
