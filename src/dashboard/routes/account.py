"""
Self-service account routes — signup and signin for the shared container.

When COVE_MODE=multi, provides:
  - POST /api/account/create  — Free-tier self-signup
  - POST /api/account/signin  — Email-based sign-in link

These endpoints are called by landing.html's signup/signin forms.
Sign-in link emails sent via Brevo transactional API (see email.py).
"""

import hmac
import logging
import os
from src.env import env, env_bool
import json
import uuid
import hashlib
import secrets
import random
import string
from typing import Optional

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse

router = APIRouter()
log = logging.getLogger(__name__)

COVE_MODE = env("COVE_MODE", "single")
COVE_NAME = env("COVE_NAME")
UPGRADE_SECRET = env("SHARED_CONTAINER_SECRET")

_ADMIN_SORT = {
    "newest": "a.created_at DESC NULLS LAST",
    "oldest": "a.created_at ASC",
    "last_access": "last_seen DESC NULLS LAST",
    "name": "LOWER(COALESCE(a.display_name, a.username, '')) ASC",
}

# F3: accounts.preferences.test_observer. Event joins MUST be LEFT JOIN and
# keep anonymous rows (a.id IS NULL). An inner join drops logged-out plays.
_SQL_NOT_TEST_OBSERVER = (
    "(a.id IS NULL OR COALESCE((a.preferences->>'test_observer')::boolean, false) "
    "IS NOT TRUE)"
)
_SQL_ACCOUNT_NOT_TEST_OBSERVER = (
    "COALESCE((preferences->>'test_observer')::boolean, false) IS NOT TRUE"
)
_SQL_ACCOUNT_A_NOT_TEST_OBSERVER = (
    "COALESCE((a.preferences->>'test_observer')::boolean, false) IS NOT TRUE"
)


def _require_upgrade_secret(
    request: Request, query_secret: str = "", body: Optional[dict] = None
) -> None:
    """Prefer X-Shared-Secret. Query/body fallback stays for one release."""
    header = (request.headers.get("X-Shared-Secret") or "").strip()
    body_secret = str((body or {}).get("secret") or "").strip()
    secret = header or body_secret or (query_secret or "").strip()
    if not UPGRADE_SECRET or not secret or not hmac.compare_digest(secret, UPGRADE_SECRET):
        raise HTTPException(403, "Invalid secret")


def _iso(val):
    return val.isoformat() if val else None


def _hash_token(token: str) -> str:
    """Hash a sign-in link token for storage."""
    return hashlib.sha256(token.encode()).hexdigest()


async def _generate_referral_code(conn) -> str:
    """Generate a unique referral code like LP-A3KN9F.

    Format: LP- + 6 alphanumeric chars from a safe alphabet
    (no 0/O/1/I/L to avoid confusion when shared verbally).
    Pool: 29^6 = ~594 million combinations.
    """
    safe_chars = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # 29 chars, no 0/O/1/I/L
    for _ in range(50):
        suffix = "".join(random.choices(safe_chars, k=6))
        code = f"LP-{suffix}"
        result = await conn.execute(
            "SELECT 1 FROM accounts WHERE referral_code = %s", (code,)
        )
        if not await result.fetchone():
            return code
    # Extremely unlikely fallback: 8 chars
    suffix = "".join(random.choices(safe_chars, k=8))
    return f"LP-{suffix}"


# =============================================================================
# Referral Bounce — cross-domain cookie setter
# =============================================================================

ALLOWED_REDIRECT_DOMAINS = {
    "lucidtuner.com", "www.lucidtuner.com", "app.lucidtuner.com",
    "lucidcove.org", "www.lucidcove.org", "app.lucidcove.org",
    "lucidprinciples.com", "www.lucidprinciples.com",
}
DEFAULT_REDIRECT = "https://lucidtuner.com"


def signin_link_url(*, scheme: str, request_host: str, raw_token: str,
                    username: str = "", cove: Optional[dict] = None) -> str:
    """Build the /p/{token} URL for a sign-in email.

    Public Tuner Host stays on app.lucidtuner.com even when Cove subdomain
    routing is on — otherwise the email sends people to lucidcove.org.
    """
    from src.dashboard.host_context import is_public_tuner_host
    host = (request_host or "localhost").split(":")[0].strip().lower() or "localhost"
    scheme = (scheme or "https").split(",")[0].strip() or "https"
    if is_public_tuner_host(host):
        return f"{scheme}://{host}/p/{raw_token}"
    cove = cove or {}
    handle = (username or "").lstrip("@").strip().lower()
    cdom = (cove.get("domain") or "").strip()
    if cove.get("subdomain_routing") and cdom and handle:
        return f"{scheme}://{handle}.{cdom}/p/{raw_token}"
    if cdom:
        return f"https://{cdom}/p/{raw_token}"
    return f"{scheme}://{host}/p/{raw_token}"


def _signin_email_kwargs(request: Request) -> dict:
    """Tuner Host mail: Lucid Tuner account, sign-in copy only."""
    from src.dashboard.host_context import is_public_tuner_host, request_host
    if is_public_tuner_host(request_host(request)):
        return {"product_name": "Lucid Tuner"}
    return {}


_MAIL_FAIL = "We couldn't send the email. Try again in a minute."


def _request_names_public_hub(request: Request) -> bool:
    """True when Host or X-Forwarded-Host names the public hub.

    Any comma-separated part counts. A spoofed Host does not bypass the
    lock while the other header is app.lucidtuner.com.
    """
    from src.dashboard.host_context import is_public_tuner_host
    for header in ("host", "x-forwarded-host"):
        raw = request.headers.get(header) or ""
        for part in raw.split(","):
            if is_public_tuner_host(part):
                return True
    return False


def _allow_signin_link_in_response(request: Request) -> bool:
    """Dev and self-host only. Off by default. Never for the public hub."""
    if _request_names_public_hub(request):
        return False
    return env_bool("SIGNIN_LINK_IN_RESPONSE")


def _finish_signin_delivery(request: Request, resp: dict, *, email_sent: bool,
                            signin_link: str, is_signup: bool) -> dict:
    """Return the link only when the dev flag allows it.

    A failed send on the public hub, or with the flag off, is a 503.
    The response and the log omit the link and the address.
    """
    if email_sent:
        return resp
    if _allow_signin_link_in_response(request):
        resp["signin_link"] = signin_link
        return resp
    from src.dashboard.host_context import request_host
    log.warning(
        "signin email was not sent; withholding the link (signup=%s host=%s)",
        is_signup,
        request_host(request),
    )
    raise HTTPException(503, _MAIL_FAIL)


@router.get("/r/{code}")
async def referral_bounce(code: str, to: Optional[str] = None):
    """Set a 90-day referral cookie on app.lucidcove.org, then redirect.

    Usage: app.lucidcove.org/r/LP-XXXXXX
           app.lucidcove.org/r/LP-XXXXXX?to=https://lucidprinciples.com

    Any site can detect ?ref= and bounce through this URL to set the cookie
    on the domain where signup actually happens. The redirect is instant.
    """
    # Validate redirect target to prevent open redirect
    redirect_url = DEFAULT_REDIRECT
    if to:
        try:
            from urllib.parse import urlparse
            parsed = urlparse(to)
            if parsed.hostname in ALLOWED_REDIRECT_DOMAINS:
                redirect_url = to
        except Exception:
            pass

    # Append ?ref= to redirect URL so destination page can capture the code
    # (cookie is domain-locked to app.lucidcove.org, won't be readable on other sites)
    from urllib.parse import urlparse, urlencode, parse_qs, urlunparse
    parsed_redir = urlparse(redirect_url)
    existing_params = parse_qs(parsed_redir.query)
    existing_params['ref'] = [code.upper()]
    new_query = urlencode(existing_params, doseq=True)
    redirect_url = urlunparse(parsed_redir._replace(query=new_query))

    response = RedirectResponse(url=redirect_url, status_code=302)
    response.set_cookie(
        key="lp_ref",
        value=code.upper(),
        max_age=90 * 86400,
        path="/",
        httponly=False,
        samesite="lax",
    )
    return response



async def _replace_unverified_signup(conn, replace_raw, email, username, email_row, user_row):
    """Return the signup row whose email may be corrected, or None.

    None keeps today's 409. The signup link is unused when last_access is
    still null. A click does not add a session, so a later session is any
    auth_sessions row whose label is not signup.
    """
    if email_row is None and user_row is None:
        return None
    raw = str(replace_raw or "").strip()
    if not raw:
        return None
    try:
        replace_id = str(uuid.UUID(raw))
    except (ValueError, AttributeError, TypeError):
        return None
    result = await conn.execute(
        """SELECT id, username, email, display_name, created_at, last_access
           FROM accounts WHERE id = %s""",
        (replace_id,),
    )
    target = await result.fetchone()
    if not target:
        return None
    tid = str(target["id"])
    if email_row and str(email_row["id"]) != tid:
        return None
    if user_row and str(user_row["id"]) != tid:
        return None
    if (target["username"] or "").lower() != username:
        return None
    if (target["email"] or "").lower() == email:
        return None
    if target["last_access"] is not None:
        return None
    created = target["created_at"]
    if created is None:
        return None
    from datetime import datetime, timedelta, timezone
    if getattr(created, "tzinfo", None) is None:
        created = created.replace(tzinfo=timezone.utc)
    if created < datetime.now(timezone.utc) - timedelta(hours=24):
        return None
    later = await conn.execute(
        """SELECT 1 FROM auth_sessions
           WHERE account_id = %s
             AND LOWER(COALESCE(device_label, '')) <> 'signup'""",
        (tid,),
    )
    if await later.fetchone():
        return None
    return target


# =============================================================================
# Self-Service Signup
# =============================================================================

@router.post("/api/account/create")
async def create_account(request: Request):
    """Create a free-tier account. No operator auth required.

    Body: {
        "email": "user@example.com",
        "username": "handle",
        "display_name": "Display Name",  // optional
        "referred_by": "affiliate-code"  // optional, future use
    }

    Returns ok, presence_id, display_name, and email_sent.
    The sign-in link is emailed. It is in this response only when
    SIGNIN_LINK_IN_RESPONSE is on and this host is not app.lucidtuner.com.
    If the email does not send and the link is withheld, this is a 503.
    """
    if COVE_MODE != "multi":
        raise HTTPException(400, "Account creation not available in single mode")

    body = await request.json()
    email = (body.get("email") or "").strip().lower()
    username = (body.get("username") or "").strip().lower()
    display_name = (body.get("display_name") or "").strip()
    referred_by = (body.get("referred_by") or "").strip()
    signup_source = (body.get("source") or "direct").strip()
    frequency_choice = (body.get("frequency_choice") or "").strip()
    replace_presence_id = body.get("replace_presence_id") or ""

    if not email:
        raise HTTPException(400, "Email is required")
    if not username:
        raise HTTPException(400, "Username is required")

    # Basic validation
    if "@" not in email or "." not in email:
        raise HTTPException(400, "Invalid email address")
    if len(username) < 2 or len(username) > 30:
        raise HTTPException(400, "Username must be 2-30 characters")
    if not username.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(400, "Username can only contain letters, numbers, hyphens, underscores")

    presence_id = uuid.uuid4()
    raw_token = secrets.token_urlsafe(32)
    hashed_token = _hash_token(raw_token)
    email_corrected = False
    corrected_from = ""

    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            # Check for duplicate email
            result = await conn.execute(
                "SELECT id FROM accounts WHERE email = %s", (email,)
            )
            email_row = await result.fetchone()

            # Check for duplicate username
            result = await conn.execute(
                "SELECT id FROM accounts WHERE username = %s", (username,)
            )
            user_row = await result.fetchone()

            replaced_row = None
            if email_row or user_row:
                replaced_row = await _replace_unverified_signup(
                    conn, replace_presence_id, email, username, email_row, user_row,
                )
                if not replaced_row:
                    if email_row:
                        raise HTTPException(409, "An account with this email already exists. Try signing in instead.")
                    raise HTTPException(409, "This username is taken. Try another one.")
                # Rotate auth_token too. /p/{token} still accepts that column
                # when no active session matches, so the old link would live on.
                presence_id = replaced_row["id"]
                corrected_from = replaced_row["email"] or ""
                email_corrected = True
                stored_name = str(replaced_row["display_name"] or "").strip()
                if stored_name:
                    display_name = stored_name
                await conn.execute(
                    """UPDATE accounts SET email = %s, auth_token = %s, updated_at = NOW()
                       WHERE id = %s""",
                    (email, hashed_token, presence_id),
                )
                await conn.execute(
                    "UPDATE auth_sessions SET active = FALSE WHERE account_id = %s",
                    (presence_id,),
                )
                from src.dashboard.routes.presence import _create_session
                await _create_session(conn, presence_id, hashed_token, "signup")

            if not email_corrected:
                # Resolve referral code of referring account
                referrer_id = None
                if referred_by:
                    ref_result = await conn.execute(
                        "SELECT id FROM accounts WHERE referral_code = %s AND active = TRUE",
                        (referred_by.upper(),)
                    )
                    ref_row = await ref_result.fetchone()
                    if ref_row:
                        referrer_id = ref_row["id"]

                # Generate unique referral code for this new account
                referral_code = await _generate_referral_code(conn)

                # Create the account
                await conn.execute(
                    """INSERT INTO accounts (id, display_name, username, email, agent_name,
                                              last_name, tier, cove_role, auth_token, active,
                                              referred_by, referral_code)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, %s, %s)""",
                    (presence_id,
                     display_name or username,
                     username,
                     email,
                     "",
                     COVE_NAME,
                     "free",
                     "member",
                     hashed_token,
                     referrer_id,
                     referral_code)
                )
                # Create a session for the initial token
                from src.dashboard.routes.presence import _create_session
                await _create_session(conn, presence_id, hashed_token, "signup")

                # Affiliate edge (#169): reserve this handle in the Haven registry and record
                # who recruited them — the top of the funnel for the marketplace affiliate
                # program. `referred_by` is the captured referral code/handle; reserve_handle
                # resolves it → canonical handle, validates, and stores it set-once. Best-
                # effort so a registry hiccup never blocks signup.
                try:
                    from src.dashboard.routes.registry import reserve_handle
                    await reserve_handle(conn, username, referred_by=referred_by)
                except Exception as _reg_err:
                    import logging
                    logging.warning(f"registry handle reserve skipped for {username}: {_reg_err}")
    except HTTPException:
        raise
    except Exception as e:
        import logging
        logging.error(f"Account creation failed: {e}")
        detail = "Something went wrong creating your account. Please try again."
        err_str = str(e).lower()
        if "duplicate key" in err_str or "unique" in err_str:
            if "email" in err_str:
                detail = "An account with this email already exists"
            elif "username" in err_str:
                detail = "This username is already taken"
        raise HTTPException(500, detail)

    # Register the new account as a marketplace member (#128), fire-and-forget so a
    # marketplace outage never blocks signup. Every Operator becomes a customers row
    # (keyed by external_id = stable account id) → can buy/sell from day one.
    try:
        market_url = env("MARKETPLACE_API_URL")
        if market_url and UPGRADE_SECRET:
            import httpx
            async with httpx.AsyncClient(timeout=8) as client:
                await client.post(
                    market_url.rstrip("/") + "/api/marketplace/member",
                    headers={"X-Shared-Secret": UPGRADE_SECRET},
                    json={"external_id": str(presence_id), "email": email,
                          "name": display_name or username},
                )
    except Exception as e:
        import logging
        logging.warning(f"Marketplace member registration skipped: {e}")

    # Log signup source event
    try:
        from datetime import datetime, timezone as tz
        now = datetime.now(tz.utc)
        from src.memory.database import get_db
        async with get_db() as conn:
            if email_corrected:
                await conn.execute(
                    """INSERT INTO tuning_events (presence_id, event_type, event_data, date, time)
                       VALUES (%s, 'email_corrected', %s, %s, %s)""",
                    (presence_id,
                     json.dumps({"previous_email": corrected_from, "email": email}),
                     now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"))
                )
            else:
                await conn.execute(
                    """INSERT INTO tuning_events (presence_id, event_type, event_data, date, time)
                       VALUES (%s, 'signup', %s, %s, %s)""",
                    (presence_id,
                     json.dumps({"source": signup_source, "referred_by": referred_by or None, "frequency_choice": frequency_choice or None}),
                     now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"))
                )
    except Exception:
        pass  # Never block signup on tracking failure

    # Build sign-in link
    scheme = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("host", "localhost")
    signin_link = f"{scheme}://{host}/p/{raw_token}"

    # Send sign-in link via email + add to Brevo contact list
    from src.dashboard.routes.email import send_signin_link, add_to_brevo_list
    email_sent = await send_signin_link(email, signin_link, is_signup=True, **_signin_email_kwargs(request))
    await add_to_brevo_list(email, display_name or username)

    resp = {
        "ok": True,
        "presence_id": str(presence_id),
        "display_name": display_name or username,
        "email_sent": email_sent,
    }
    return _finish_signin_delivery(
        request, resp, email_sent=email_sent, signin_link=signin_link, is_signup=True,
    )


# =============================================================================
# Email-based Signin
# =============================================================================

@router.post("/api/account/signin")
async def signin(request: Request):
    """Look up the account by email and email a sign-in link.

    Body: { "email": "user@example.com" }

    Returns ok and email_sent. The link is in this response only when
    SIGNIN_LINK_IN_RESPONSE is on and this host is not app.lucidtuner.com.
    If the email does not send and the link is withheld, this is a 503.
    """
    if COVE_MODE != "multi":
        raise HTTPException(400, "Signin not available in single mode")

    body = await request.json()
    email = (body.get("email") or "").strip().lower()

    if not email:
        raise HTTPException(400, "Email is required")

    try:
        from src.memory.database import get_db
        from src.dashboard.routes.presence import _create_session
        async with get_db() as conn:
            # Find the Presence by email
            result = await conn.execute(
                "SELECT id, display_name, active, username FROM accounts WHERE email = %s",
                (email,)
            )
            row = await result.fetchone()
            if not row:
                raise HTTPException(404, "No account found with this email. Create one first.")

            if not row["active"]:
                raise HTTPException(403, "This account has been deactivated. Contact the Cove operator.")

            # Generate a new token — does NOT invalidate existing sessions
            raw_token = secrets.token_urlsafe(32)
            hashed_token = _hash_token(raw_token)

            # Update auth_token on accounts (for backward compat)
            await conn.execute(
                "UPDATE accounts SET auth_token = %s, updated_at = NOW() WHERE id = %s",
                (hashed_token, row["id"])
            )
            # Create a session for the new token
            await _create_session(conn, row["id"], hashed_token, "signin")
    except HTTPException:
        raise
    except Exception as e:
        import logging
        logging.error(f"Signin failed: {e}")
        raise HTTPException(500, "Something went wrong. Please try again.")

    # Build the sign-in link. Tuner Host stays on app.lucidtuner.com. On a Cove
    # with wildcard routing, land on {handle}.{domain}. Else the request host.
    scheme = request.headers.get("x-forwarded-proto") or request.url.scheme
    try:
        from src.config import load_cove_config as _lcc
        _cove = _lcc()
    except Exception:
        _cove = {}
    from src.dashboard.host_context import request_host as _rh
    signin_link = signin_link_url(
        scheme=scheme,
        request_host=_rh(request),
        raw_token=raw_token,
        username=row.get("username") or "",
        cove=_cove,
    )

    # Send sign-in link via email
    from src.dashboard.routes.email import send_signin_link
    email_sent = await send_signin_link(email, signin_link, is_signup=False, **_signin_email_kwargs(request))

    resp = {
        "ok": True,
        "email_sent": email_sent,
    }
    return _finish_signin_delivery(
        request, resp, email_sent=email_sent, signin_link=signin_link, is_signup=False,
    )


@router.post("/api/account/connect-key")
async def connect_key(request: Request):
    """#200 / Path B (#4): a signed-in operator retrieves a 'connect key' (their operator
    token) to connect a self-hosted Cove to their existing handle. Rotates the account's
    auth_token and returns the new raw token ONCE. Requires a valid session.
    NOTE: rotation invalidates any previous key — fine for the upgrade case (no Cove yet)."""
    from src.dashboard.routes.presence import get_current_presence
    p = await get_current_presence(request)
    if not p or not p.get("id"):
        raise HTTPException(401, "Sign in first to get your connect key.")
    import secrets as _secrets, hashlib
    raw = _secrets.token_urlsafe(32)
    h = hashlib.sha256(raw.encode()).hexdigest()
    from src.memory.database import get_db
    async with get_db() as conn:
        await conn.execute(
            "UPDATE accounts SET auth_token = %s, updated_at = NOW() WHERE id = %s",
            (h, str(p["id"])))
    return {"ok": True, "handle": p.get("username"), "connect_key": raw}


# =============================================================================
# Tier Upgrade (called by Socrates webhook after Stripe payment)
# =============================================================================

VALID_TIERS = {"free", "pro", "operator", "presence", "cove"}

@router.post("/api/account/upgrade")
async def upgrade_account(request: Request):
    """Upgrade an account's tier after successful payment.

    Called by Socrates commerce webhook. Protected by shared secret.

    Body: {
        "secret": "shared-secret",
        "email": "user@example.com",
        "tier": "pro"
    }
    """
    body = await request.json()
    secret = (body.get("secret") or "").strip()
    email = (body.get("email") or "").strip().lower()
    new_tier = (body.get("tier") or "").strip().lower()

    if not UPGRADE_SECRET or not hmac.compare_digest(secret, UPGRADE_SECRET):
        raise HTTPException(403, "Invalid secret")

    if not email:
        raise HTTPException(400, "Email is required")
    if new_tier not in VALID_TIERS:
        raise HTTPException(400, f"Invalid tier: {new_tier}")

    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            result = await conn.execute(
                "SELECT id, tier FROM accounts WHERE email = %s AND active = TRUE",
                (email,)
            )
            row = await result.fetchone()
            if not row:
                raise HTTPException(404, "No active account found with this email")

            old_tier = row["tier"]
            row_id = str(row["id"])
            await conn.execute(
                "UPDATE accounts SET tier = %s, updated_at = NOW() WHERE id = %s",
                (new_tier, row_id)
            )

        # Auto-provision Nextcloud OUTSIDE the DB context to avoid row-lock deadlock
        if new_tier in ("operator", "presence", "cove") and old_tier in ("free", "pro"):
            try:
                from src.dashboard.routes.nextcloud import provision_nc_user
                nc_result = await provision_nc_user(
                    row_id, email.split("@")[0], tier=new_tier,
                )
                if not nc_result.get("ok"):
                    import logging
                    logging.getLogger("account").warning(
                        "NC provision failed for %s: %s", email, nc_result.get("error", "unknown")
                    )
            except Exception as nc_err:
                import logging
                logging.getLogger("account").warning("NC provision error for %s: %s", email, nc_err)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, "Something went wrong. Please try again.")

    return {"ok": True, "email": email, "old_tier": old_tier, "new_tier": new_tier}


# =============================================================================
# Referral Code Lookup (for checkout flow — frontend needs the ref code)
# =============================================================================

@router.get("/api/account/referral-code")
async def get_referral_code(request: Request):
    """Get the referral code of whoever referred the current user.

    Used by the upgrade flow to pass the referral attribution to Stripe checkout.
    Returns the referrer's code (not the current user's code).
    """
    if COVE_MODE != "multi":
        return {"ref": None}

    from src.dashboard.routes.presence import get_current_presence
    presence = await get_current_presence(request)
    if not presence:
        return {"ref": None}

    referred_by = presence.get("referred_by")
    if not referred_by:
        return {"ref": None}

    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            result = await conn.execute(
                "SELECT referral_code FROM accounts WHERE id = %s",
                (referred_by,)
            )
            row = await result.fetchone()
            if row and row["referral_code"]:
                return {"ref": row["referral_code"]}
    except Exception:
        pass

    return {"ref": None}


# =============================================================================
# Affiliate Reporting (for Reports → Affiliates tab)
# =============================================================================

@router.get("/api/account/affiliates")
async def get_affiliates(request: Request):
    """Get affiliate stats for the current user.

    Returns the user's referral code, all accounts referred by them,
    and basic stats (total signups, upgraded count).

    Auth modes:
      - Multi mode (shared container): session-based presence auth
      - Multi mode + X-Shared-Secret header + ?email=: inter-service auth (Stuart/Atlas)
      - Single mode: proxies to SHARED_CONTAINER_URL with secret
    """
    if COVE_MODE != "multi":
        # Single-operator mode — proxy to shared container for live stats
        shared_url = env("SHARED_CONTAINER_URL")
        shared_secret = env("SHARED_CONTAINER_SECRET")
        operator_account_id = env("OPERATOR_ACCOUNT_ID")
        if not shared_url or not shared_secret or not operator_account_id:
            return {"referrals": [], "stats": {}, "error": "Shared container not configured"}
        try:
            import httpx
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{shared_url}/api/account/affiliates",
                    params={"account_id": operator_account_id},
                    headers={"X-Shared-Secret": shared_secret},
                )
                return resp.json()
        except Exception:
            return {"referrals": [], "stats": {}}

    # Inter-service auth: secret + account_id param (from Stuart/Atlas)
    secret_header = request.headers.get("X-Shared-Secret", "")
    account_id_param = request.query_params.get("account_id", "")
    if secret_header and account_id_param and UPGRADE_SECRET and hmac.compare_digest(secret_header, UPGRADE_SECRET):
        try:
            from src.memory.database import get_db
            async with get_db() as conn:
                acct = await conn.execute(
                    "SELECT id, referral_code FROM accounts WHERE id = %s AND active = TRUE",
                    (account_id_param,)
                )
                acct_row = await acct.fetchone()
                if not acct_row:
                    return {"referrals": [], "stats": {}}
                my_id = acct_row["id"]
                my_code = acct_row["referral_code"]
                return await _get_affiliate_data(conn, my_id, my_code)
        except Exception:
            return {"referrals": [], "stats": {}}

    # Session-based auth (normal multi-user login)
    from src.dashboard.routes.presence import get_current_presence
    presence = await get_current_presence(request)
    if not presence:
        # Explicit signed-out shape so the client doesn't confuse "no code" with auth.
        return {"ok": False, "signed_in": False, "referrals": [], "stats": {}}

    my_id = presence.get("id")
    my_code = presence.get("referral_code")
    if not my_id:
        return {"ok": False, "signed_in": True, "referrals": [], "stats": {}}

    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            # Woods / Jules 1310: invitee seeds never got a referral_code on INSERT,
            # so Affiliates showed "Sign in…" for a fully signed-in member. Mint once.
            if not my_code:
                my_code = await _generate_referral_code(conn)
                await conn.execute(
                    "UPDATE accounts SET referral_code = %s, updated_at = NOW() WHERE id = %s "
                    "AND (referral_code IS NULL OR referral_code = '')",
                    (my_code, my_id),
                )
            data = await _get_affiliate_data(conn, my_id, my_code)
            data["ok"] = True
            data["signed_in"] = True
            return data
    except Exception:
        return {"ok": False, "signed_in": True, "referrals": [], "stats": {},
                "error": "Could not load affiliate data"}


async def _get_affiliate_data(conn, account_id: str, referral_code: str):
    """Shared helper — query affiliate stats for a given account."""
    result = await conn.execute(
        """SELECT display_name, username, email, tier, created_at
           FROM accounts
           WHERE referred_by = %s AND active = TRUE
             AND """ + _SQL_ACCOUNT_NOT_TEST_OBSERVER + """
           ORDER BY created_at DESC""",
        (account_id,),
    )
    rows = await result.fetchall()

    referrals = []
    upgraded_count = 0
    for r in rows:
        is_paid = r["tier"] not in ("free", None)
        if is_paid:
            upgraded_count += 1
        referrals.append({
            "display_name": r["display_name"],
            "username": r["username"],
            "email": r["email"],
            "tier": r["tier"],
            "is_paid": is_paid,
            "joined": r["created_at"].isoformat() if r["created_at"] else None,
        })

    # L2 referrals (people referred by YOUR referrals)
    l1_ids = []
    if rows:
        l1_result = await conn.execute(
            """SELECT id FROM accounts WHERE referred_by = %s AND active = TRUE
                 AND """ + _SQL_ACCOUNT_NOT_TEST_OBSERVER,
            (account_id,),
        )
        l1_ids = [r["id"] for r in await l1_result.fetchall()]

    l2_count = 0
    if l1_ids:
        placeholders = ",".join(["%s"] * len(l1_ids))
        l2_result = await conn.execute(
            f"SELECT COUNT(*) as cnt FROM accounts WHERE referred_by IN ({placeholders}) AND active = TRUE AND {_SQL_ACCOUNT_NOT_TEST_OBSERVER}",
            tuple(l1_ids),
        )
        l2_row = await l2_result.fetchone()
        l2_count = l2_row["cnt"] if l2_row else 0

    return {
        "referral_code": referral_code,
        "referrals": referrals,
        "stats": {
            "total_signups": len(referrals),
            "upgraded": upgraded_count,
            "l2_referrals": l2_count,
        },
    }


# =============================================================================
# Referral Lookup (called by Socrates webhook to resolve referral codes)
# =============================================================================

@router.get("/api/account/lookup-referral")
async def lookup_referral(code: str = "", email: str = "", secret: str = ""):
    """Look up an account by referral code or email. Protected by shared secret.

    Used by Socrates commerce webhook to:
    - Resolve referral codes into account info for commission attribution
    - Look up a paying user's referral code by their email

    Returns: { "found": true, "email": "...", "account_id": "...", "referral_code": "..." }
    """
    if not UPGRADE_SECRET or not hmac.compare_digest(secret, UPGRADE_SECRET):
        raise HTTPException(403, "Invalid secret")

    if not code and not email:
        return {"found": False}

    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            if code:
                result = await conn.execute(
                    """SELECT id, email, display_name, username, referral_code
                       FROM accounts WHERE referral_code = %s AND active = TRUE""",
                    (code.upper(),)
                )
            else:
                result = await conn.execute(
                    """SELECT id, email, display_name, username, referral_code
                       FROM accounts WHERE email = %s AND active = TRUE""",
                    (email.lower(),)
                )
            row = await result.fetchone()
            if row:
                return {
                    "found": True,
                    "account_id": str(row["id"]),
                    "email": row["email"],
                    "display_name": row["display_name"],
                    "username": row["username"],
                    "referral_code": row["referral_code"],
                }
    except Exception:
        pass

    return {"found": False}


# =============================================================================
# Admin API — Haven MC proxy endpoints (protected by shared secret)
# =============================================================================

@router.get("/api/admin/accounts")
async def admin_list_accounts(
    request: Request,
    secret: str = "",
    include_inactive: bool = False,
    q: str = "",
    tier: str = "",
    sort: str = "newest",
):
    """List hub accounts for Haven MC. Default: active only, newest first."""
    _require_upgrade_secret(request, secret)

    sort_key = (sort or "newest").strip().lower()
    order_sql = _ADMIN_SORT.get(sort_key, _ADMIN_SORT["newest"])
    q_term = (q or "").strip()
    tier_term = (tier or "").strip().lower()

    where = []
    params: list = []
    if not include_inactive:
        where.append("a.active = TRUE")
    if q_term:
        like = f"%{q_term}%"
        where.append(
            "(COALESCE(a.display_name, '') ILIKE %s OR COALESCE(a.username, '') ILIKE %s OR COALESCE(a.email, '') ILIKE %s)"
        )
        params.extend([like, like, like])
    if tier_term:
        if tier_term not in VALID_TIERS:
            raise HTTPException(400, f"Invalid tier: {tier_term}")
        where.append("a.tier = %s")
        params.append(tier_term)
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            count_result = await conn.execute(
                """SELECT
                       COUNT(*) FILTER (WHERE active = TRUE) AS active_count,
                       COUNT(*) FILTER (WHERE COALESCE(active, TRUE) = FALSE) AS deactivated_count
                   FROM accounts"""
            )
            counts_row = await count_result.fetchone() or {}
            active_count = int(counts_row.get("active_count") or 0)
            deactivated_count = int(counts_row.get("deactivated_count") or 0)

            # Read-only. last_seen is the latest of sign-in, a session
            # last_used that is later than that row's created_at (inactive
            # rows included), and any event timestamp. A row written with
            # last_used equal to created_at is not use. A real sign-in also
            # writes last_access, so a session that has not been touched yet
            # still shows. last_access stays the sign-in time. The count
            # above does not join.
            list_sql = f"""SELECT a.id, a.display_name, a.username, a.email, a.tier,
                          a.referral_code, a.referred_by, a.stripe_customer_id,
                          a.active, a.created_at, a.last_access, a.updated_at,
                          a.deactivated_at, a.deactivated_by, a.deactivated_reason,
                          GREATEST(a.last_access, sess.last_used, ev.last_event) AS last_seen
                   FROM accounts a
                   LEFT JOIN LATERAL (
                       SELECT s.last_used
                       FROM auth_sessions s
                       WHERE s.account_id = a.id
                         AND s.last_used > s.created_at
                       ORDER BY s.last_used DESC
                       LIMIT 1
                   ) sess ON TRUE
                   LEFT JOIN LATERAL (
                       SELECT te.timestamp AS last_event
                       FROM tuning_events te
                       WHERE te.presence_id = a.id
                       ORDER BY te.timestamp DESC NULLS LAST
                       LIMIT 1
                   ) ev ON TRUE{where_sql}
                   ORDER BY {order_sql}"""
            if params:
                result = await conn.execute(list_sql, tuple(params))
            else:
                result = await conn.execute(list_sql)
            rows = await result.fetchall()
            accounts = []
            for r in rows:
                accounts.append({
                    "id": str(r["id"]),
                    "display_name": r["display_name"],
                    "username": r["username"],
                    "email": r["email"],
                    "tier": r["tier"],
                    "referral_code": r.get("referral_code"),
                    "referred_by": str(r["referred_by"]) if r["referred_by"] else None,
                    "stripe_customer_id": r["stripe_customer_id"],
                    "active": r["active"],
                    "created_at": _iso(r["created_at"]),
                    "last_access": _iso(r["last_access"]),
                    "last_seen": _iso(r.get("last_seen")),
                    "updated_at": _iso(r["updated_at"]),
                    "deactivated_at": _iso(r.get("deactivated_at")),
                    "deactivated_by": r.get("deactivated_by"),
                    "deactivated_reason": r.get("deactivated_reason"),
                })
            return {
                "accounts": accounts,
                "count": len(accounts),
                "active_count": active_count,
                "deactivated_count": deactivated_count,
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, "Something went wrong. Please try again.")


def _jsonish(val):
    if val is None:
        return []
    if isinstance(val, (list, dict)):
        return val
    if isinstance(val, (bytes, bytearray)):
        val = val.decode("utf-8", "ignore")
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
        except Exception:
            return []
        return parsed if isinstance(parsed, (list, dict)) else []
    return []


def _handle_key(value) -> str:
    return str(value or "").lstrip("@").strip().lower()


@router.get("/api/admin/registry")
async def admin_list_registry(request: Request, secret: str = ""):
    """List hub registry Coves, Havens, and handles for Haven MC Network.

    Includes inactive Tuner accounts so a Cove still shows when its owner
    cannot sign in. Does not ping health — that is a later slice.
    """
    _require_upgrade_secret(request, secret)
    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            cove_result = await conn.execute(
                """SELECT cove_id, name, owner_handle, domain, homeserver,
                          space_id, mesh_ip, created_at, last_seen, updated_at
                   FROM registry_coves
                   ORDER BY lower(name) ASC"""
            )
            cove_rows = await cove_result.fetchall() or []

            haven_result = await conn.execute(
                """SELECT haven_id, name, owner_handle, space_id, commons_id,
                          members, member_coves, created_at, updated_at
                   FROM registry_havens
                   ORDER BY lower(name) ASC"""
            )
            haven_rows = await haven_result.fetchall() or []

            handle_result = await conn.execute(
                """SELECT h.handle, h.cove_id, h.matrix_user, h.referred_by,
                          h.last_seen, h.created_at,
                          a.id AS account_id, a.display_name, a.email,
                          a.tier, a.active AS account_active
                   FROM registry_handles h
                   LEFT JOIN accounts a ON lower(a.username) = lower(h.handle)
                   ORDER BY lower(h.handle) ASC"""
            )
            handle_rows = await handle_result.fetchall() or []

            cove_name_by_id = {}
            coves = []
            for r in cove_rows:
                cid = r.get("cove_id")
                cove_name_by_id[cid] = r.get("name")
                coves.append({
                    "cove_id": cid,
                    "name": r.get("name"),
                    "owner_handle": _handle_key(r.get("owner_handle")) or None,
                    "domain": r.get("domain"),
                    "homeserver": r.get("homeserver"),
                    "space_id": r.get("space_id"),
                    "mesh_ip": r.get("mesh_ip"),
                    "created_at": _iso(r.get("created_at")),
                    "last_seen": _iso(r.get("last_seen")),
                    "updated_at": _iso(r.get("updated_at")),
                })

            havens = []
            for r in haven_rows:
                member_coves = _jsonish(r.get("member_coves"))
                if not isinstance(member_coves, list):
                    member_coves = []
                members = _jsonish(r.get("members"))
                if not isinstance(members, list):
                    members = []
                havens.append({
                    "haven_id": r.get("haven_id"),
                    "name": r.get("name"),
                    "owner_handle": _handle_key(r.get("owner_handle")) or None,
                    "space_id": r.get("space_id"),
                    "commons_id": r.get("commons_id"),
                    "members": members,
                    "member_coves": member_coves,
                    "created_at": _iso(r.get("created_at")),
                    "updated_at": _iso(r.get("updated_at")),
                })

            handles = []
            handles_by_cove: dict = {c["cove_id"]: [] for c in coves}
            for r in handle_rows:
                handle = _handle_key(r.get("handle"))
                cid = r.get("cove_id")
                item = {
                    "handle": handle,
                    "cove_id": cid,
                    "cove_name": cove_name_by_id.get(cid),
                    "matrix_user": r.get("matrix_user"),
                    "referred_by": r.get("referred_by"),
                    "last_seen": _iso(r.get("last_seen")),
                    "created_at": _iso(r.get("created_at")),
                    "account_id": str(r["account_id"]) if r.get("account_id") else None,
                    "display_name": r.get("display_name"),
                    "email": r.get("email"),
                    "tier": r.get("tier"),
                    "account_active": r.get("account_active"),
                }
                handles.append(item)
                if cid in handles_by_cove:
                    handles_by_cove[cid].append(handle)

            for cove in coves:
                cove["handles"] = handles_by_cove.get(cove["cove_id"]) or []

            return {
                "coves": coves,
                "havens": havens,
                "handles": handles,
                "cove_count": len(coves),
                "haven_count": len(havens),
                "handle_count": len(handles),
            }
    except HTTPException:
        raise
    except Exception as e:
        log.error("admin registry list failed err=%s", e)
        raise HTTPException(500, "Something went wrong. Please try again.")


@router.patch("/api/admin/accounts/{account_id}/active")
async def admin_set_active(account_id: str, request: Request):
    """Deactivate or reactivate a hub account. Does not touch Stripe."""
    body = await request.json()
    _require_upgrade_secret(request, body=body)
    if "active" not in body:
        raise HTTPException(400, "active is required")
    want_active = body.get("active")
    if not isinstance(want_active, bool):
        raise HTTPException(400, "active must be a boolean")
    reason = str(body.get("reason") or "").strip()[:500]
    actor = str(body.get("actor") or "").strip()[:120]

    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            result = await conn.execute(
                """SELECT id, email, username, active, stripe_customer_id
                   FROM accounts WHERE id = %s""",
                (account_id,),
            )
            row = await result.fetchone()
            if not row:
                raise HTTPException(404, "Account not found")

            if want_active:
                await conn.execute(
                    """UPDATE accounts
                       SET active = TRUE,
                           deactivated_at = NULL,
                           deactivated_by = NULL,
                           deactivated_reason = NULL,
                           updated_at = NOW()
                       WHERE id = %s""",
                    (account_id,),
                )
                log.info(
                    "account reactivated id=%s actor=%s previous_active=%s",
                    account_id,
                    actor or "-",
                    row.get("active"),
                )
            else:
                await conn.execute(
                    """UPDATE accounts
                       SET active = FALSE,
                           deactivated_at = NOW(),
                           deactivated_by = %s,
                           deactivated_reason = %s,
                           updated_at = NOW()
                       WHERE id = %s""",
                    (actor or None, reason or None, account_id),
                )
                await conn.execute(
                    "UPDATE auth_sessions SET active = FALSE WHERE account_id = %s",
                    (account_id,),
                )

            return {
                "ok": True,
                "id": account_id,
                "active": want_active,
                "email": row["email"],
                "username": row["username"],
                "stripe_customer_id": row["stripe_customer_id"],
                "deactivated_reason": None if want_active else (reason or None),
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, "Something went wrong. Please try again.")


# Optional keep list (comma-separated usernames in ADMIN_PURGE_KEEP).
# Cooling is hours since deactivated_at; default 30 days.
PURGE_DEFAULT_AGE_HOURS = 720
_PURGE_PRESENCE_TABLES = (
    "tuning_sessions",
    "tuning_events",
    "tuning_favorites",
    "tuning_streaks",
    "tuning_preferences",
)


def _username_key(value) -> str:
    return str(value or "").lstrip("@").strip().lower()


def _purge_keep_usernames() -> set:
    raw = env("ADMIN_PURGE_KEEP", "") or ""
    return {_username_key(part) for part in raw.split(",") if part.strip()}


@router.delete("/api/admin/accounts/{account_id}")
async def admin_purge_account(account_id: str, request: Request):
    """Hard-delete a deactivated hub account after cooling. Does not touch Stripe."""
    body = await request.json()
    _require_upgrade_secret(request, body=body)
    confirm = _username_key(body.get("confirm"))
    actor = str(body.get("actor") or "").strip()[:120]
    reason = str(body.get("reason") or "").strip()[:500]
    try:
        min_age_hours = int(body.get("min_age_hours", PURGE_DEFAULT_AGE_HOURS))
    except (TypeError, ValueError):
        raise HTTPException(400, "min_age_hours must be an integer")
    if min_age_hours < 0:
        raise HTTPException(400, "min_age_hours must be >= 0")

    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            result = await conn.execute(
                """SELECT id, email, username, active, stripe_customer_id,
                          deactivated_at, deactivated_by, deactivated_reason
                   FROM accounts WHERE id = %s""",
                (account_id,),
            )
            row = await result.fetchone()
            if not row:
                raise HTTPException(404, "Account not found")

            username = _username_key(row.get("username"))
            if not confirm or confirm != username:
                raise HTTPException(400, "confirm must match username")
            if username in _purge_keep_usernames():
                raise HTTPException(403, "Kept accounts cannot be purged")
            if row.get("active") is not False:
                raise HTTPException(409, "Account must be deactivated before purge")
            if row.get("stripe_customer_id"):
                raise HTTPException(409, "Account has a Stripe customer; cancel there first")

            deactivated_at = row.get("deactivated_at")
            if min_age_hours > 0:
                if not deactivated_at:
                    raise HTTPException(409, "Account has no deactivated_at")
                age = await conn.execute(
                    "SELECT EXTRACT(EPOCH FROM (NOW() - %s)) / 3600 AS hours",
                    (deactivated_at,),
                )
                age_row = await age.fetchone() or {}
                hours = float(age_row.get("hours") or 0)
                if hours < min_age_hours:
                    raise HTTPException(
                        409,
                        f"Cooling window: {hours:.1f}h of {min_age_hours}h",
                    )

            handle_row = await conn.execute(
                "SELECT handle, cove_id FROM registry_handles WHERE lower(handle) = %s",
                (username,),
            )
            handle = await handle_row.fetchone()
            cove_id = (handle or {}).get("cove_id") if handle else None
            if cove_id:
                cove_row = await conn.execute(
                    """SELECT cove_id, name, owner_handle, domain, homeserver
                       FROM registry_coves WHERE cove_id = %s""",
                    (cove_id,),
                )
                cove = await cove_row.fetchone()
                raise HTTPException(
                    409,
                    f"Handle still attached to cove {cove_id}"
                    + (f" ({cove.get('name')})" if cove and cove.get("name") else ""),
                )

            for table in _PURGE_PRESENCE_TABLES:
                await conn.execute(
                    f"DELETE FROM {table} WHERE presence_id = %s",
                    (account_id,),
                )
            await conn.execute(
                "UPDATE contact_messages SET account_id = NULL WHERE account_id = %s",
                (account_id,),
            )
            await conn.execute(
                "UPDATE accounts SET referred_by = NULL WHERE referred_by = %s",
                (account_id,),
            )
            if handle:
                await conn.execute(
                    "DELETE FROM registry_handles WHERE lower(handle) = %s AND cove_id IS NULL",
                    (username,),
                )
            await conn.execute("DELETE FROM accounts WHERE id = %s", (account_id,))
            log.info(
                "account purged id=%s username=%s actor=%s reason=%s",
                account_id,
                username,
                actor or "-",
                reason or "-",
            )
            return {
                "ok": True,
                "id": account_id,
                "username": username,
                "purged": True,
                "handle_released": bool(handle),
            }
    except HTTPException:
        raise
    except Exception as e:
        log.error("account purge failed id=%s err=%s", account_id, e)
        raise HTTPException(500, "Something went wrong. Please try again.")


@router.patch("/api/admin/accounts/{account_id}/tier")
async def admin_update_tier(account_id: str, request: Request):
    """Change an account's tier directly (bypasses Stripe)."""
    body = await request.json()
    new_tier = (body.get("tier") or "").strip().lower()

    _require_upgrade_secret(request, body=body)
    if new_tier not in VALID_TIERS:
        raise HTTPException(400, f"Invalid tier: {new_tier}")

    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            result = await conn.execute(
                "SELECT id, email, tier FROM accounts WHERE id = %s",
                (account_id,)
            )
            row = await result.fetchone()
            if not row:
                raise HTTPException(404, "Account not found")

            old_tier = row["tier"]
            await conn.execute(
                "UPDATE accounts SET tier = %s, updated_at = NOW() WHERE id = %s",
                (new_tier, account_id)
            )
            # Capture row data before closing connection
            row_email = row["email"]
            row_id = str(row["id"])

        # Auto-provision Nextcloud OUTSIDE the DB context to avoid row-lock deadlock
        nc_info = None
        if new_tier in ("operator", "presence", "cove") and old_tier in ("free", "pro"):
            try:
                from src.dashboard.routes.nextcloud import provision_nc_user
                display = row_email.split("@")[0] if row_email else "user"
                nc_info = await provision_nc_user(row_id, display, tier=new_tier)
            except Exception as nc_err:
                nc_info = {"ok": False, "error": str(nc_err)}

        return {
            "ok": True,
            "id": account_id,
            "email": row_email,
            "old_tier": old_tier,
            "new_tier": new_tier,
            "nextcloud": nc_info,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, "Something went wrong. Please try again.")


@router.get("/api/admin/stats")
async def admin_stats(request: Request, secret: str = ""):
    """System stats for Haven MC dashboard — account counts, session counts."""
    _require_upgrade_secret(request, secret)

    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            # Account counts by tier
            result = await conn.execute(
                "SELECT tier, COUNT(*) as count FROM accounts WHERE active = TRUE "
                "AND " + _SQL_ACCOUNT_NOT_TEST_OBSERVER + " GROUP BY tier ORDER BY tier"
            )
            tier_counts = {r["tier"]: r["count"] for r in await result.fetchall()}

            # Total accounts
            result = await conn.execute(
                "SELECT COUNT(*) as total FROM accounts WHERE active = TRUE "
                "AND " + _SQL_ACCOUNT_NOT_TEST_OBSERVER
            )
            total = (await result.fetchone())["total"]

            # Session count (keep sessions with no account; skip test observers)
            session_count = 0
            try:
                result = await conn.execute(
                    "SELECT COUNT(*) as total FROM tuning_sessions ts "
                    "LEFT JOIN accounts a ON ts.presence_id = a.id "
                    "WHERE " + _SQL_NOT_TEST_OBSERVER
                )
                session_count = (await result.fetchone())["total"]
            except Exception:
                pass

            # Contact messages (unread)
            msg_count = 0
            try:
                result = await conn.execute(
                    "SELECT COUNT(*) as total FROM contact_messages WHERE archived = FALSE"
                )
                msg_count = (await result.fetchone())["total"]
            except Exception:
                pass

            return {
                "total_accounts": total,
                "tier_counts": tier_counts,
                "tuning_sessions": session_count,
                "unread_messages": msg_count,
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, "Something went wrong. Please try again.")


@router.get("/api/admin/activity")
async def admin_activity(request: Request, secret: str = "", limit: int = 50, user: str = ""):
    """Recent activity feed for Haven MC dashboard.

    Returns recent events (logins, listens, mirror clicks, etc.) with user info,
    plus aggregate stats for today/week. Optional `user` param filters by username.
    """
    _require_upgrade_secret(request, secret)

    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            # Recent events with account info (last N events)
            if user:
                result = await conn.execute(
                    """SELECT te.event_type, te.echo_name, te.echo_album,
                              te.frequency, te.play_source, te.play_duration,
                              te.principle, te.signal_type, te.event_data,
                              te.position_in_playlist, te.context,
                              te.timestamp, te.date, te.time,
                              a.display_name, a.username, a.tier
                       FROM tuning_events te
                       LEFT JOIN accounts a ON te.presence_id = a.id
                       WHERE a.username = %s
                       ORDER BY te.timestamp DESC
                       LIMIT %s""",
                    (user, limit)
                )
            else:
                result = await conn.execute(
                    """SELECT te.event_type, te.echo_name, te.echo_album,
                              te.frequency, te.play_source, te.play_duration,
                              te.principle, te.signal_type, te.event_data,
                              te.position_in_playlist, te.context,
                              te.timestamp, te.date, te.time,
                              a.display_name, a.username, a.tier
                       FROM tuning_events te
                       LEFT JOIN accounts a ON te.presence_id = a.id
                       WHERE """ + _SQL_NOT_TEST_OBSERVER + """
                       ORDER BY te.timestamp DESC
                       LIMIT %s""",
                    (limit,),
                )
            recent = []
            for r in await result.fetchall():
                evt = {
                    "event_type": r["event_type"],
                    "echo_name": r["echo_name"] or "",
                    "echo_album": r["echo_album"] or "",
                    "frequency": r["frequency"] or "",
                    "play_source": r["play_source"] or "",
                    "play_duration": r["play_duration"],
                    "principle": r["principle"] or "",
                    "timestamp": r["timestamp"].isoformat() if r["timestamp"] else "",
                    "display_name": r["display_name"] or r["username"] or "Unknown",
                    "username": r["username"] or "",
                    "tier": r["tier"] or "free",
                }
                # Include raw event_data for detail views
                if r["event_data"] and r["event_data"] != {}:
                    evt["event_data"] = r["event_data"]
                if r["position_in_playlist"] is not None:
                    evt["position"] = r["position_in_playlist"]
                recent.append(evt)

            # Today's aggregate stats
            from datetime import datetime, timezone
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            result = await conn.execute(
                """SELECT te.event_type, COUNT(*) as count
                   FROM tuning_events te
                   LEFT JOIN accounts a ON te.presence_id = a.id
                   WHERE te.date = %s AND """ + _SQL_NOT_TEST_OBSERVER + """
                   GROUP BY te.event_type ORDER BY count DESC""",
                (today,),
            )
            today_stats = {r["event_type"]: r["count"] for r in await result.fetchall()}

            # Total play duration today
            result = await conn.execute(
                """SELECT COALESCE(SUM(te.play_duration), 0) as total_duration
                   FROM tuning_events te
                   LEFT JOIN accounts a ON te.presence_id = a.id
                   WHERE te.date = %s AND te.play_duration IS NOT NULL
                     AND """ + _SQL_NOT_TEST_OBSERVER,
                (today,),
            )
            total_duration = (await result.fetchone())["total_duration"]

            # Recently active users (last 7 days)
            result = await conn.execute(
                """SELECT a.display_name, a.username, a.tier, a.last_access,
                          COUNT(te.id) as event_count,
                          MAX(te.timestamp) as last_event
                   FROM accounts a
                   LEFT JOIN tuning_events te ON te.presence_id = a.id
                       AND te.timestamp > NOW() - INTERVAL '7 days'
                   WHERE a.active = TRUE
                     AND """ + _SQL_ACCOUNT_A_NOT_TEST_OBSERVER + """
                   GROUP BY a.id, a.display_name, a.username, a.tier, a.last_access
                   ORDER BY last_event DESC NULLS LAST
                   LIMIT 20""",
            )
            active_users = []
            for r in await result.fetchall():
                active_users.append({
                    "display_name": r["display_name"] or r["username"] or "Unknown",
                    "username": r["username"] or "",
                    "tier": r["tier"] or "free",
                    "last_access": r["last_access"].isoformat() if r["last_access"] else "",
                    "event_count": r["event_count"],
                    "last_event": r["last_event"].isoformat() if r["last_event"] else "",
                })

            return {
                "recent": recent,
                "today_stats": today_stats,
                "today_listen_minutes": round(total_duration / 60, 1) if total_duration else 0,
                "active_users": active_users,
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, "Something went wrong. Please try again.")


# =============================================================================
# Self-host operator token (#200) — the token a self-hoster needs so their own
# box joins the registry as their OWN @handle (X-Operator-Token / LP_OPERATOR_TOKEN).
# =============================================================================

@router.post("/api/account/self-host-token")
async def mint_self_host_token(request: Request):
    """Mint (rotate) the operator's self-host token and return it ONCE, with a
    ready-to-paste config bundle.

    The registry matches X-Operator-Token against accounts.auth_token (sha256). The
    raw token is never stored, so we mint a fresh one, store its hash, and show it a
    single time. SESSION-SAFE: live logins live in auth_sessions (the cookie), not
    auth_token, so rotating auth_token does NOT log the operator out (it only
    invalidates an unused sign-in link, which is fine). Self-scoped — acts on the
    logged-in account only.
    """
    if COVE_MODE != "multi":
        raise HTTPException(400, "Self-host tokens are issued from your app account.")
    from src.dashboard.routes.presence import get_current_presence
    presence = await get_current_presence(request)
    if not presence or not presence.get("id"):
        raise HTTPException(401, "Sign in first.")
    raw_token = secrets.token_urlsafe(32)
    try:
        from src.memory.database import get_db
        async with get_db() as conn:
            await conn.execute(
                "UPDATE accounts SET auth_token = %s, updated_at = NOW() WHERE id = %s",
                (_hash_token(raw_token), str(presence["id"])),
            )
    except Exception:
        raise HTTPException(500, "Could not issue a token. Please try again.")
    handle = (presence.get("username") or "").lstrip("@")
    cove_name = (presence.get("last_name") or presence.get("display_name") or "").strip()
    registry_url = env("LP_REGISTRY_URL") or "https://app.lucidcove.org"
    return {
        "ok": True,
        "token": raw_token,            # shown ONCE — not retrievable again
        "handle": handle,
        "cove_name": cove_name,
        "registry_url": registry_url,
        # Two forms: .env for the running container, or operator.token for the cove.config
        # the self-host CLI consumes. Either makes the box register as @handle.
        "env_snippet": f"LP_OPERATOR_TOKEN={raw_token}\nLP_REGISTRY_URL={registry_url}",
        "config_snippet": f"operator:\n  handle: {handle}\n  token: {raw_token}",
        "note": (f"Save this now — it is shown only once. In the Cove setup wizard, paste it "
                 f"where it asks for your connect key and your box joins the network as "
                 f"@{handle}. (Hand setup: same key as LP_OPERATOR_TOKEN in .env or "
                 f"operator.token in cove.config.)"),
    }
