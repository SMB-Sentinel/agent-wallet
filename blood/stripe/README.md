# Stripe for Blood

A test-mode Stripe client for Blood 0.0.27. It creates and looks up test payments. The client rejects live keys. Never use real money.

Pass an HTTP stub for offline tests. The caller supplies the transport. The wallet demo uses OpenSSL on Linux. Amounts are positive integer cents. Reuse the same idempotency key when retrying the same purchase.

The original project checked request shapes with Stripe’s mock server. Refunds, customer management and webhooks are outside this library.
