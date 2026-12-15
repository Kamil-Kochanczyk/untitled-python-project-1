import argparse
import os
from pathlib import Path

INIT_SQL = Path("init.sql")
BACKUP_SQL = Path(".init.sql.backup")
PASSWORD_PLACEHOLDER = "CREATE USER fastapiuser WITH PASSWORD '';"  # noqa: S105


def set_password() -> None:
    password = os.environ.get("FASTAPIUSER_PSWD", "")
    if not password:
        raise SystemExit("FASTAPIUSER_PSWD is empty")
    if "\0" in password:
        raise SystemExit("FASTAPIUSER_PSWD cannot contain a null byte")
    if BACKUP_SQL.exists():
        msg = f"Backup already exists: {BACKUP_SQL}"
        raise SystemExit(msg)

    sql = INIT_SQL.read_text(encoding="utf-8")
    if sql.count(PASSWORD_PLACEHOLDER) != 1:
        raise SystemExit("Expected exactly one fastapiuser password placeholder in init.sql")

    BACKUP_SQL.write_bytes(INIT_SQL.read_bytes())
    sql_password = password.replace("'", "''")
    INIT_SQL.write_text(
        sql.replace(
            PASSWORD_PLACEHOLDER,
            f"CREATE USER fastapiuser WITH PASSWORD '{sql_password}';",
        ),
        encoding="utf-8",
    )
    print("Applied the FastAPI user password to init.sql")


def restore_sql() -> None:
    if not BACKUP_SQL.exists():
        print("No temporary init.sql change to restore")
        return

    BACKUP_SQL.replace(INIT_SQL)
    print("Restored init.sql")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("set", "restore"))
    action = parser.parse_args().action

    if action == "set":
        set_password()
    else:
        restore_sql()


if __name__ == "__main__":
    main()
