"""Fails when a page or component asks the message catalogue for a key that does not exist.

next-intl reports a missing key only at run time, on the page that uses it. This reads every
``useTranslations("ns")`` / ``getTranslations("ns")`` binding in ``src`` and checks each literal
``t("key")`` call against ``src/i18n/messages/{fa,en}.json``; of a dynamic key
``t(`group.${x}`)`` the group has to exist.
Usage: ``python scripts/check_messages.py`` (exit status 1 on a missing key or a key in only one language).
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MESSAGES = {
    lang: json.loads((ROOT / "src/i18n/messages" / f"{lang}.json").read_text(encoding="utf-8"))
    for lang in ("fa", "en")
}
BIND = re.compile(
    r"(?:const|let)\s+(\w+)\s*=\s*(?:await\s+)?(?:useTranslations|getTranslations)\(\s*(?:\{[^}]*namespace:\s*)?\"([\w.]+)\""
)
GROUP = re.compile(r"\b(\w+)(?:\.(?:has|rich|raw))?\(\s*`([\w.\-]+)\.\$\{")
CALL = re.compile(r"\b(\w+)(?:\.(?:has|rich|raw))?\(\s*\"([\w.\-+<>]+)\"")


def has(tree: dict[str, object], dotted: str) -> bool:
    node: object = tree
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


def flat(tree: dict[str, object], prefix: str = "") -> set[str]:
    out: set[str] = set()
    for key, value in tree.items():
        out |= flat(value, f"{prefix}{key}.") if isinstance(value, dict) else {f"{prefix}{key}"}
    return out


def main() -> int:
    problems: list[str] = []
    for path in sorted((ROOT / "src").rglob("*.tsx")) + sorted((ROOT / "src").rglob("*.ts")):
        text = path.read_text(encoding="utf-8")
        bindings = [(m.start(), m[1], m[2]) for m in BIND.finditer(text)]
        calls = [(m.start(), m[1], m[2]) for m in CALL.finditer(text)]
        # t(`benefit.${name}`): the group itself has to exist
        calls += [(m.start(), m[1], m[2]) for m in GROUP.finditer(text)]
        for at, name, key in calls:
            # one file may bind the same name in several components: the nearest one above counts
            ns = next((ns for start, n, ns in reversed(bindings) if n == name and start < at), None)
            if ns is None:
                continue
            full = f"{ns}.{key}"
            for lang, tree in MESSAGES.items():
                if not has(tree, full):
                    problems.append(f"{path.relative_to(ROOT)}: {full} missing in {lang}")
    only = flat(MESSAGES["fa"]) ^ flat(MESSAGES["en"])
    problems += [f"key in one language only: {key}" for key in sorted(only)]
    for line in sorted(set(problems)):
        print(line)
    print(f"{len(set(problems))} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
