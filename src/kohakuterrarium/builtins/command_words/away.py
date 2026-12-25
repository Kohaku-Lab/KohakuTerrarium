"""How KT says that another machine is not there to do what was asked."""

from collections.abc import Callable

from kohakuterrarium.errors import UnansweredError
from kohakuterrarium.utils.wording.template import values_of

AWAY = (
    "{machine} is not connected now, so nothing was changed. Try again when it is back."
)
HOST_AWAY = (
    "The host is not connected now, so nothing was changed. Try again when it is back."
)

# In the order of the other tables: zh-TW, zh-CN, ja, ko, de. The sentence of the host
# comes first: the other one fits it too.
WORDS = {
    HOST_AWAY: (
        "主機現在沒有連線，所以什麼都沒有改。等它回來後再試一次。",
        "主机现在没有连接，所以什么都没有改。等它回来后再试一次。",
        "ホストは現在接続されていないため、何も変更していません。戻ったらもう一度試してください。",
        "호스트가 지금 연결되어 있지 않아 아무것도 바꾸지 않았습니다. 돌아오면 다시 시도하세요.",
        "Der Host ist gerade nicht verbunden, es wurde nichts geändert. Versuche es noch einmal, wenn er wieder da ist.",
    ),
    AWAY: (
        "{machine} 現在沒有連線，所以什麼都沒有改。等它回來後再試一次。",
        "{machine} 现在没有连接，所以什么都没有改。等它回来后再试一次。",
        "{machine} は現在接続されていないため、何も変更していません。戻ったらもう一度試してください。",
        "{machine}이(가) 지금 연결되어 있지 않아 아무것도 바꾸지 않았습니다. 돌아오면 다시 시도하세요.",
        "{machine} ist gerade nicht verbunden, es wurde nichts geändert. Versuche es noch einmal, wenn die Maschine wieder da ist.",
    ),
}


def words(place: int) -> dict[str, str]:
    """The sentences of the language at ``place`` in ``WORDS``."""
    return {sentence: said[place] for sentence, said in WORDS.items()}


def said_unanswered(say: Callable[..., str], error: UnansweredError) -> str:
    """Why a machine did not do it, in the language of ``say`` where that is known."""
    for sentence in WORDS:
        if (values := values_of(sentence, str(error))) is not None:
            return say(sentence, **values)
    return str(error)


__all__ = ["AWAY", "HOST_AWAY", "WORDS", "said_unanswered", "words"]
