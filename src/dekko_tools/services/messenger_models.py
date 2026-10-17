"""Immutable recipient and reviewed-content records for Messenger."""

from dataclasses import dataclass
import re
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Chat:
    key: str
    name: str
    url: str


@dataclass(frozen=True)
class Attachment:
    name: str
    mime: str
    data: bytes


@dataclass(frozen=True)
class Batch:
    token: str
    revision: int
    chats: tuple[Chat, ...]
    message: str
    attachment: Attachment | None


@dataclass(frozen=True)
class SendResult:
    key: str
    status: str
    reason: str = ""


def normalize_chat(url: str, name: str) -> Chat:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in {
        "messenger.com",
        "www.messenger.com",
        "facebook.com",
        "www.facebook.com",
    }:
        raise ValueError("Choose an HTTPS Messenger conversation URL.")
    pattern = (
        r"/t/([A-Za-z0-9_-]+)/?" if "messenger.com" in parsed.netloc else r"/messages/t/([A-Za-z0-9_-]+)/?"
    )
    match = re.fullmatch(pattern, parsed.path)
    if not match:
        raise ValueError("Open a conversation, not the inbox.")
    key = match[1]
    return Chat(key, name.strip() or key, "https://www.messenger.com/t/" + key)


def unique_chats(chats: tuple[Chat, ...]) -> tuple[Chat, ...]:
    found = {}
    for chat in chats:
        normalized = normalize_chat(chat.url, chat.name)
        found.setdefault(normalized.key, normalized)
    return tuple(found.values())
