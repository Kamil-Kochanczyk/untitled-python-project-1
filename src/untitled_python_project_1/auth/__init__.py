"""Module responsible for authentication of users."""

from fastapi.security import HTTPBearer

# automatically rejects requests with missing bearer header
bearer = HTTPBearer(bearerFormat="JWT", auto_error=True)

# returns none instead of rejecting
optional_bearer = HTTPBearer(bearerFormat="JWT", auto_error=False)
