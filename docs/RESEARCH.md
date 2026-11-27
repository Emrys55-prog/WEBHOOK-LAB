# Research notes

Checked on 27 November 2026. Safaricom's live developer portal was not readable to the research tool during this check, so consult the portal directly before relying on any current endpoint-specific requirements.

## Daraja callback shape

Safaricom's public [M-PESA integration document](https://www.safaricom.co.ke/images/Downloads/Tender_Documents/EOI_Safaricom_M-PESA_Integration_V1_002.pdf) describes `CallBackURL` as the endpoint where transaction results are delivered. Safaricom's [PHP SDK callback parser](https://github.com/safaricom/mpesa-php-sdk/blob/master/src/TransactionCallbacks.php) reads STK callback fields including `Body.stkCallback.ResultCode`, `ResultDesc`, `MerchantRequestID`, and `CheckoutRequestID`, and also has parsers for transaction-status and reversal callbacks. The app's sample fixture illustrates the common STK shape, including successful `CallbackMetadata`.

The codebase records generic JSON instead of assuming every Daraja product shares an identical schema. Its success/failure badge is only a visual hint for STK-shaped payloads and is never payment verification.

## Security decisions

- OWASP's [Webhook Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Webhook_Security_Cheat_Sheet.html) recommends size limits, content-type/schema validation, safe output rendering, restricted methods, and avoiding logging full payloads/secrets.
- OWASP's [SSRF Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) explains that redirects, private addresses, and DNS rebinding can make URL-based webhook senders dangerous. This starter avoids public destinations entirely: replay URLs must be exact configured entries and local loopback HTTP only.
- Incoming authorization and cookie headers are not persisted. Only content type, user agent, and request/correlation IDs are kept.

This is a learning starter, not a production deployment guide. The official portal may change callback details; verify them before integrating other Daraja products.
