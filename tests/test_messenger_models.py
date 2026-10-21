import pytest
from dekko_tools.services.messenger_models import normalize_chat, unique_chats


def test_aliases_share_identity():
    a = normalize_chat("https://messenger.com/t/123?x=1", "Group")
    b = normalize_chat("https://www.facebook.com/messages/t/123/", "Other")
    assert a.key == b.key == "123"
    assert a.url == "https://www.messenger.com/t/123"
    assert unique_chats((a, b)) == (a,)


@pytest.mark.parametrize(
    "url",
    [
        "http://messenger.com/t/1",
        "https://messenger.com.evil/t/1",
        "https://user@messenger.com/t/1",
        "https://messenger.com:443/t/1",
        "https://messenger.com/",
        "https://facebook.com/messages/",
        "https://messenger.com/t/",
        "https://messenger.com/t/a%2fb",
        "https://messenger.com/t/a/b",
        "https://evil.com/t/1",
    ],
)
def test_reject_invalid_urls(url):
    with pytest.raises(ValueError):
        normalize_chat(url, "")
