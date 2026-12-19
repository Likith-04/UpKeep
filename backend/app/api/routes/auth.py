import logging
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedSession, get_current_session, require_csrf
from app.core.config import settings
from app.core.logging_config import log_event
from app.database.session import get_db
from app.schemas.auth import AuthMeResponse, UserResponse
from app.services.auth_service import (
    InvalidOAuthStateError,
    OAuthNotConfiguredError,
    OAuthVerificationError,
    build_google_authorize_url,
    consume_oauth_state,
    create_oauth_state,
    create_session,
    exchange_google_code_and_verify_id_token,
    list_user_organizations,
    resolve_active_workspace,
    revoke_session,
    sanitize_redirect_path,
    upsert_google_user,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


def _frontend_redirect(path: str = "/", error: str | None = None) -> RedirectResponse:
    base = settings.FRONTEND_URL.rstrip("/")
    safe_path = sanitize_redirect_path(path)
    if error:
        query = urlencode({"error": error})
        return RedirectResponse(url=f"{base}/login?{query}", status_code=status.HTTP_302_FOUND)
    return RedirectResponse(url=f"{base}{safe_path}", status_code=status.HTTP_302_FOUND)


@router.get("/google/login", summary="Initiate Google OAuth 2.0 / OIDC login")
def google_login(
    redirect_to: str = Query(default="/", max_length=255),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    if not settings.google_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth is not configured on this server.",
        )
    state, nonce = create_oauth_state(db, redirect_path=redirect_to)
    authorize_url = build_google_authorize_url(state=state, nonce=nonce)
    log_event(logger, logging.INFO, "auth.login_started", "Redirecting user to Google OAuth")
    return RedirectResponse(url=authorize_url, status_code=status.HTTP_302_FOUND)


@router.get("/google/callback", summary="Handle Google OAuth 2.0 / OIDC callback")
def google_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    if error:
        log_event(logger, logging.WARNING, "auth.oauth_denied", "Google OAuth returned error")
        return _frontend_redirect(error="access_denied")
    if not settings.google_oauth_configured:
        return _frontend_redirect(error="oauth_not_configured")

    try:
        oauth_state = consume_oauth_state(db, state)
    except InvalidOAuthStateError:
        log_event(logger, logging.WARNING, "auth.invalid_state", "Invalid or expired OAuth state")
        return _frontend_redirect(error="invalid_state")

    if not code:
        return _frontend_redirect(error="missing_code")

    try:
        claims = exchange_google_code_and_verify_id_token(
            code=code,
            nonce=oauth_state.nonce,
        )
        user = upsert_google_user(db, claims=claims)
    except (OAuthNotConfiguredError, OAuthVerificationError) as exc:
        log_event(
            logger,
            logging.WARNING,
            "auth.verification_failed",
            "OAuth verification failed",
            error_type=type(exc).__name__,
        )
        return _frontend_redirect(error="verification_failed")

    _session_row, raw_token = create_session(db, user_id=user.id)
    log_event(
        logger,
        logging.INFO,
        "auth.login_succeeded",
        "User authenticated via Google OIDC",
        user_id=str(user.id),
    )

    response = _frontend_redirect(path=oauth_state.redirect_path)
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.SESSION_TTL_HOURS * 3600,
        path="/",
    )
    return response


@router.get("/me", response_model=AuthMeResponse, summary="Get current authenticated user and workspace")
def get_me(
    auth: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> AuthMeResponse:
    orgs = list_user_organizations(db, user_id=auth.user.id)
    active = resolve_active_workspace(db, user_session=auth.session, organizations=orgs)
    return AuthMeResponse(
        user=UserResponse.model_validate(auth.user),
        csrf_token=auth.session.csrf_token,
        active_workspace=active,
        organizations=orgs,
        google_oauth_configured=settings.google_oauth_configured,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke current session and clear cookie")
def logout(
    response: Response,
    auth: AuthenticatedSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> Response:
    revoke_session(db, user_session=auth.session)
    log_event(
        logger,
        logging.INFO,
        "auth.logout",
        "User session revoked",
        user_id=str(auth.user.id),
    )
    response.delete_cookie(
        key=settings.SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
