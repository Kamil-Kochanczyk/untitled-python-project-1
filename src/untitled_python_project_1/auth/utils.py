import base64
import hashlib
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import Response

import untitled_python_project_1.auth.constants as ac
from untitled_python_project_1.auth.config import AuthSettings
from untitled_python_project_1.config import GlobalSettings


def hash_token(token: str) -> str:
    # sha256 is safe for properly generated tokens with high entropy (high unpredictability)
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _refresh_token_key() -> bytes:
    # turn initial secret material into a symmetric key
    # info labels this key's purpose
    secret = AuthSettings.get_auth_settings().secret.get_secret_value()
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"untitled-python-project-1/refresh-token-grace-period",
    ).derive(secret.encode("utf-8"))


def encrypt_refresh_token(token: str) -> str:
    # never reuse the same nonce+key pair
    nonce = os.urandom(ac._AES_GCM_NONCE_BYTES)  # noqa: SLF001
    encrypted = AESGCM(_refresh_token_key()).encrypt(nonce, token.encode("utf-8"), None)
    return base64.urlsafe_b64encode(nonce + encrypted).decode("ascii")


def decrypt_refresh_token(encrypted_token: str) -> str:
    payload = base64.urlsafe_b64decode(encrypted_token.encode("ascii"))
    if len(payload) < ac._AES_GCM_NONCE_BYTES + ac._AES_GCM_TAG_BYTES:  # noqa: SLF001
        raise ValueError("Encrypted refresh token is too short")
    nonce = payload[: ac._AES_GCM_NONCE_BYTES]  # noqa: SLF001
    ciphertext = payload[ac._AES_GCM_NONCE_BYTES :]  # noqa: SLF001
    return AESGCM(_refresh_token_key()).decrypt(nonce, ciphertext, None).decode("utf-8")


def set_refresh_token_cookie(response: Response, refresh_token: str) -> None:
    # samesite="strict" assumes frontend and backend are same-site
    # if they're cross-site, consider changing to samesite="lax" or samesite="none"
    # but add additional defense against CSRF
    auth_settings = AuthSettings.get_auth_settings()
    secure = GlobalSettings.get_global_settings().mode == "prod"
    response.set_cookie(
        key=ac.RT_COOKIE_KEY,
        value=refresh_token,
        max_age=auth_settings.refresh_token_expire_days * 24 * 60 * 60,
        path="/auth",
        secure=secure,
        httponly=True,
        samesite="strict",
    )


def delete_refresh_token_cookie(response: Response) -> None:
    # samesite="strict" assumes frontend and backend are same-site
    # if they're cross-site, consider changing to samesite="lax" or samesite="none"
    # but add additional defense against CSRF
    secure = GlobalSettings.get_global_settings().mode == "prod"
    response.delete_cookie(
        key=ac.RT_COOKIE_KEY, path="/auth", secure=secure, httponly=True, samesite="strict"
    )
