import base64
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx

from .config import Settings

SANDBOX_BASE = "https://sandbox.safaricom.co.ke"


class DarajaConfigurationError(Exception):
    pass


async def initiate_sandbox_stk(settings: Settings, *, phone_number: str, amount: int,
                               account_reference: str, transaction_desc: str) -> dict:
    required = (settings.sandbox_consumer_key, settings.sandbox_consumer_secret,
               settings.sandbox_shortcode, settings.sandbox_passkey,
               settings.sandbox_callback_base_url, settings.sandbox_callback_token)
    if not all(required):
        raise DarajaConfigurationError("Sandbox Daraja settings are incomplete. Configure the sandbox credentials and callback URL in .env.")
    if len(settings.sandbox_callback_token) < 32:
        raise DarajaConfigurationError("Sandbox callback token must be at least 32 characters.")
    parsed = urlsplit(settings.sandbox_callback_base_url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise DarajaConfigurationError("Sandbox callback base URL must be a public HTTPS URL without credentials, query, or fragment.")
    callback_url = f"{settings.sandbox_callback_base_url.rstrip('/')}/hooks/daraja/sandbox/{settings.sandbox_callback_token}"
    timestamp = (datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(f"{settings.sandbox_shortcode}{settings.sandbox_passkey}{timestamp}".encode()).decode()
    digits = phone_number.lstrip("+")
    if digits.startswith("0"):
        digits = "254" + digits[1:]
    payload = {
        "BusinessShortCode": settings.sandbox_shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": "CustomerPayBillOnline",
        "Amount": amount,
        "PartyA": digits,
        "PartyB": settings.sandbox_shortcode,
        "PhoneNumber": digits,
        "CallBackURL": callback_url,
        "AccountReference": account_reference,
        "TransactionDesc": transaction_desc,
    }
    timeout = httpx.Timeout(20.0, connect=8.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, trust_env=False) as client:
        token_response = await client.get(
            f"{SANDBOX_BASE}/oauth/v1/generate",
            params={"grant_type": "client_credentials"},
            auth=(settings.sandbox_consumer_key, settings.sandbox_consumer_secret),
        )
        token_response.raise_for_status()
        access_token = token_response.json().get("access_token")
        if not access_token:
            raise DarajaConfigurationError("Daraja sandbox did not return an access token.")
        response = await client.post(
            f"{SANDBOX_BASE}/mpesa/stkpush/v1/processrequest",
            json=payload,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        response.raise_for_status()
        return response.json()