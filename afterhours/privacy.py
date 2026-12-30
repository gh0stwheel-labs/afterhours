"""Best-effort redaction. No raw-to-token dictionary is persisted."""

import hashlib
import hmac
import os
import re
import unicodedata

from .contracts import Invalid

NOTICE = "Независимая демоверсия · Только вымышленные данные"
WARNING = (
    NOTICE + "\nИсследовательский проект. Сообщения могут передаваться внешним "
    "LLM-провайдерам. Автоматическое обезличивание несовершенно. Не отправляйте реальные данные."
)


def owner(user_id: int) -> str:
    key = os.environ["OWNER_SECRET"]
    if not key:
        raise Invalid("missing_owner_secret")
    return hmac.new(key.encode(), str(user_id).encode(), hashlib.sha256).hexdigest()


PATTERNS = [
    ("PHONE", r"(?:телефон|тел\.|phone|whatsapp)\s*[:№#]?\s*\+?(?:\d[ ().-]?){6,14}\d"),
    ("DOCUMENT", r"\b(?:паспорт|passport)\s*[:№#]?\s*[A-ZА-Я]{1,3}\d{6,12}\b"),
    (
        "SECRET",
        r"(?:sk-|ghp_|github_pat_|AKIA|xox[baprs]-)[\w-]{6,}|\b\d{6,}:[\w-]{15,}|(?<![^\W\d_])(?:bearer|api[_ -]?key|token|пароль|токен|password|секрет|cvv|cvc|pin)(?![^\W\d_])\s*[:=]?\s*\S+",
    ),
    ("EMAIL", r"[\w.+-]+@[\w.-]+\.[\w-]+"),
    (
        "ACCOUNT",
        r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b|(?<![^\W\d_])(?:сч[её]т[а]?|account|iban)\s*[:№#]?\s*(?:\d[ -]?){6,34}(?![ -]?\d)(?!\s*(?:бат|thb|baht|฿))",
    ),
    (
        "DOCUMENT",
        r"(?<![^\W\d_])(?:паспорт[а]?|passport|документ[а]?|снилс|инн|id)(?![^\W\d_])\s*[:№#]?\s*[A-ZА-Я]{0,3}\s*(?:\d[ -]?){4,20}|\b\d{2} \d{2} \d{6}\b",
    ),
    ("ACCOUNT", r"(?<!\d)(?:\d[ -]?){19}\d(?!\d)"),
    ("CARD", r"(?<![+\d])(?:\d[ -]?){12,18}\d(?!\d)"),
    (
        "PHONE",
        r"(?<!\w)(?![78]\d{0,5} \d{1,6}(?![ ().-]?\d))(?:\+\d|8|7|0)[\d ().-]{7,18}\d(?!\d)|(?<!\w)\d{3}[- ]\d{3}[- ]\d{2}[- ]\d{2}\b",
    ),
    ("ID", r"(?<!\w)\d{9,}(?!\w)|@[a-z0-9_]{4,}|https?://\S+"),
    ("NAME", r"(?:меня зовут|фио|my name is)\s*[:=]?\s*[а-яёa-z-]+(?: +[а-яёa-z-]+){0,2}"),
]
RULES = [(label, re.compile(pattern, re.IGNORECASE)) for label, pattern in PATTERNS]


def clean(raw: str, previous: str = "") -> str:
    text = unicodedata.normalize("NFC", raw).strip()
    if (
        not text
        or len(text) > 4096
        or re.search(
            r"PRIVATE KEY|seed phrase|мнемоническ|секретная фраза|data:[^,]*base64|[\u200b-\u200f\u202a-\u202e\x00]",
            text,
            re.IGNORECASE,
        )
    ):
        raise Invalid("unsafe_input")
    for label, pattern in RULES:
        offset = max(
            (int(i) for i in re.findall(r"\[" + label + r"_(\d+)\]", previous + text)), default=0
        )
        seen: dict[str, str] = {}

        def replace(
            m: re.Match[str], label: str = label, offset: int = offset, seen: dict[str, str] = seen
        ) -> str:
            return seen.setdefault(m[0], f"[{label}_{offset + len(seen) + 1}]")

        text = pattern.sub(replace, text)
    if re.search(r"(?i)\b(?:пароль|cvv|cvc|bearer|паспорт|iban)\b|(?:\d[\s().-]*){12,}", text):
        raise Invalid("unsafe_input")
    return text
