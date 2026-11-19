MIN_LEN = 1
MAX_LEN_FIRST_NAME = 128
MAX_LEN_SURNAME = 256
MAX_LEN_USERNAME = 128
MAX_LEN_EMAIL = 128
MAX_LEN_HASHED_PASSWORD = 128
MIN_LEN_PASSWORD = 8
MAX_LEN_PASSWORD = 128
TABLE_NAME = "users"

TABLE_SQL_CREATE = f"""
CREATE TABLE IF NOT EXISTS public.users
(
    uid uuid NOT NULL,
    first_name character varying({MAX_LEN_FIRST_NAME}) NOT NULL,
    surname character varying({MAX_LEN_SURNAME}) NOT NULL,
    username character varying({MAX_LEN_USERNAME}) NOT NULL UNIQUE,
    email character varying({MAX_LEN_EMAIL}) NOT NULL UNIQUE,
    hashed_password character varying({MAX_LEN_HASHED_PASSWORD}) NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    modified_at timestamp with time zone NOT NULL,
    PRIMARY KEY (uid)
);

ALTER TABLE IF EXISTS public.users
    OWNER to fastapiuser;
"""

WEAK_PASSWORD_MESSAGE = f"""Password must satisfy the following conditions:
- from {MIN_LEN_PASSWORD} to {MAX_LEN_PASSWORD} characters,
- at least one uppercase and lowercase character,
- at least one digit,
- at least one special character.
"""
