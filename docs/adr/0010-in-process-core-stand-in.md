# 10. An in-process Core stand-in for standalone runs and tests

Status: accepted.

`SHAFAF_PLATFORM_MODE=fake` selects `FakePlatform`, which implements the Platform API calls Shafaf makes (membership,
one-time codes, notifications, documents, AI with a choosable behaviour, approvals) and records what it was asked for
assertions. Integration tests use it against a real PostgreSQL. `SHAFAF_DEV_ORG_MEMBERS` seeds memberships for local
runs. Staging and production refuse the stand-in (settings validation). The same client interface is what
`CoreClient` implements against the real Core, so the stand-in cannot drift in what the code calls.
