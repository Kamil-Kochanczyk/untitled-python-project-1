from pydantic import UUID4


class UserNotFoundError(Exception):
    def __init__(self, uid: UUID4):
        self.uid = uid


class UserDeactivatedError(Exception):
    def __init__(self, uid: UUID4):
        self.uid = uid


class UsernameAlreadyExistsError(Exception):
    def __init__(self, username: str):
        self.username = username


class EmailAlreadyExistsError(Exception):
    def __init__(self, email: str):
        self.email = email
