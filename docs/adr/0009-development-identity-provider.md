# 9. A development identity provider for local runs and the Playwright suites

Status: accepted.

`scripts/dev_idp.py` is a small OpenID Connect provider (discovery, JWKS, authorize without a password for a chosen
demo person, PKCE token exchange, a `/token` helper) that binds to loopback only. It lets the web app's real sign-in
code, the API's real token verification and the end-to-end tests run without Core. A test can make up a person
(`sub=usr_…`), so contribution caps and access never leak between runs. It is a development tool and is not shipped in
any image.
