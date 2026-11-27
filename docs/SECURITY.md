# Security notes

Webhook Lab is a local developer utility. Captured content is untrusted test data and must never be treated as proof that money moved. It does not initiate payments, verify transactions, or connect to Daraja's payment APIs.

## Replay boundary

- Replay targets must be explicitly listed in `REPLAY_TARGETS` and must use plain HTTP on loopback (`localhost`, `127.0.0.1`, or `::1`). Exact-match validation is enforced by the API.
- Redirects are disabled, proxy environment variables are ignored, response waits are short, and response text is truncated.
- Bind the app to `127.0.0.1` for local use. Do not expose the dashboard or callback receiver to the public internet. Do not put real customer information in the sample database.

## Captured information

The receiver accepts JSON only, limits request size, stores the payload in a local SQLite file, and saves only a small allowlist of request headers. The database is unencrypted; use synthetic data. Clear the inbox when finished.

If using a local tunnel to deliver callbacks from a sandbox, understand that the callback endpoint is reachable to anyone who learns the tunnel URL. Keep this tool's data synthetic and don't use its output to make financial decisions.

## Daraja-specific note

Daraja callback examples include result codes and identifiers such as `CheckoutRequestID`, and successful STK examples include `CallbackMetadata`. This app records these fields for inspection. It does not authenticate the sender or assert that a `ResultCode` means a real payment was completed. Confirm current integration behavior in the official [Safaricom Daraja developer portal](https://developer.safaricom.co.ke/) before using Daraja in a real application.
