from pydantic import UUID4


class ChatNotFoundError(Exception):
    def __init__(self, cid: UUID4) -> None:
        self.cid = cid
