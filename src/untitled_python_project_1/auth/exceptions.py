from fastapi import HTTPException, status


class InvalidCredentialsError(HTTPException):
    def __init__(self) -> None:
        super().__init__(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid credentials in access token",
            {"WWW-Authenticate": "Bearer"},
        )


class UnauthorizedError(HTTPException):
    def __init__(self) -> None:
        super().__init__(
            status.HTTP_401_UNAUTHORIZED,
            "Unauthorized access",
            {"WWW-Authenticate": "Bearer"},
        )


class LogInInvalidError(HTTPException):
    def __init__(self) -> None:
        super().__init__(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid username/email or password",
        )
