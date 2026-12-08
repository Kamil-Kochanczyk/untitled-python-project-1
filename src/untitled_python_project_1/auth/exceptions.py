from fastapi import HTTPException, status
from pydantic import UUID4


class InvalidCredentialsError(HTTPException):
    def __init__(self) -> None:
        super().__init__(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid credentials in the token",
            {"WWW-Authenticate": "Bearer"},
        )


class LogInInvalidError(HTTPException):
    def __init__(self) -> None:
        super().__init__(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid username/email or password",
        )


class RefreshTokenReusedError(HTTPException):
    def __init__(self, uid: UUID4, *, grace_period_tolerated: bool) -> None:
        super().__init__(
            status.HTTP_401_UNAUTHORIZED,
            "Refresh token reuse detected",
        )
        self.uid = uid
        self.grace_period_tolerated = grace_period_tolerated


class UnauthorizedError(HTTPException):
    def __init__(self) -> None:
        super().__init__(
            status.HTTP_401_UNAUTHORIZED,
            "Unauthorized access",
            {"WWW-Authenticate": "Bearer"},
        )
