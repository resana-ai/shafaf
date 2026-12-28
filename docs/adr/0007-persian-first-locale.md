# 7. Persian first, English complete

Status: accepted.

`fa` is the default locale at `/`, `en` lives under `/en` (`localePrefix: as-needed`, no automatic detection: many
Iranian browsers send an English `Accept-Language`). Digits follow the locale, ranges read «۲۵ تا ۴۹» (a hyphen
between digits reads backwards in right-to-left text), dates are Jalali in Asia/Tehran, amounts are rials on the wire
and toman on the screen. Both catalogues are generated from one table (`apps/web/scripts/messages*.py`) and
`scripts/check_messages.py` fails when a page asks for a key that is missing in either language.
