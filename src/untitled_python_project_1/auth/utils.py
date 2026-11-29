import hashlib

from fastapi import Response

import untitled_python_project_1.auth.constants as ac
from untitled_python_project_1.auth.config import AuthSettings
from untitled_python_project_1.config import GlobalSettings


def hash_token(token: str) -> str:
    # sha256 is safe for properly generated tokens with high entropy (high unpredictability)
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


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
