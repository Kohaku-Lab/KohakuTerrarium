"""Why a Gem wakes and what kept it from working, in the words of its page."""

from collections.abc import Callable

WHY = {
    "first": "Its first wake",
    "morning": "Morning",
    "look": "Time to look around",
    "evening": "Evening",
    "week": "End of the week",
    "day": "A new day",
    "again": "Again, because the last wake did not finish",
    "list": "Its list has open entries",
    "given": "You put something on its list",
    "asked": "You woke it",
    "endedText": "A session finished: {text}",
    "failedText": "A session failed: {text}",
    "asksText": "A session has a question: {text}",
    "chat": "Somebody wrote in a chat",
    "letter": "A creature wrote to it",
    "talk": "In a conversation",
    "chosen": "A time it chose",
    "chosenText": "A time it chose: {text}",
    "itemText": "On its list: {text}",
}
TROUBLE = {
    "cut": "KT stopped or restarted in the middle of it",
    "away": "its model could not be reached",
    "limit": "the limit of its model is reached for now",
    "key": "its model refused the login or the key",
    "long": "it took too long and was stopped",
    "outside": "its turn was stopped from outside",
    "model": "KT has no model for it yet",
}
LINKED = {
    "connected": "Connected",
    "connecting": "Connecting",
    "problem": "Not connected",
}
WORDS = {
    "Its first wake": (
        "第一次醒來",
        "第一次醒来",
        "はじめて起きた",
        "첫 기상",
        "Zum ersten Mal wach",
    ),
    "Morning": (
        "早上",
        "早上",
        "朝",
        "아침",
        "Morgen",
    ),
    "Time to look around": (
        "看一圈的時間",
        "看一圈的时间",
        "見回りの時間",
        "둘러볼 시간",
        "Zeit, sich umzusehen",
    ),
    "Evening": (
        "晚上收尾",
        "晚上收尾",
        "夜のまとめ",
        "저녁 마무리",
        "Abend",
    ),
    "End of the week": (
        "回頭看這一週",
        "回头看这一周",
        "一週間のふり返り",
        "한 주 돌아보기",
        "Ende der Woche",
    ),
    "A new day": (
        "新的一天",
        "新的一天",
        "新しい一日",
        "새로운 하루",
        "Ein neuer Tag",
    ),
    "Again, because the last wake did not finish": (
        "上次沒做完，再試一次",
        "上次没做完，再试一次",
        "前回終わらなかったのでもう一度",
        "지난번에 끝내지 못해 다시",
        "Noch einmal, weil es zuletzt nicht fertig wurde",
    ),
    "Its list has open entries": (
        "清單上還有事",
        "清单上还有事",
        "リストに残りがある",
        "목록에 남은 일이 있음",
        "Auf der Liste steht noch etwas",
    ),
    "You put something on its list": (
        "你在清單上交代了新的事",
        "你在清单上交代了新的事",
        "リストに新しい用件が入りました",
        "목록에 새 일을 적어 주셨습니다",
        "Du hast etwas auf seine Liste gesetzt",
    ),
    "You woke it": (
        "你叫醒它",
        "你叫醒了它",
        "あなたが起こした",
        "당신이 깨움",
        "Du hast es geweckt",
    ),
    "A session finished: {text}": (
        "工作階段做完了：{text}",
        "会话做完了：{text}",
        "セッションが終わった：{text}",
        "세션이 끝남: {text}",
        "Eine Sitzung ist fertig: {text}",
    ),
    "A session failed: {text}": (
        "工作階段失敗了：{text}",
        "会话失败了：{text}",
        "セッションが失敗した：{text}",
        "세션 실패: {text}",
        "Eine Sitzung ist fehlgeschlagen: {text}",
    ),
    "A session has a question: {text}": (
        "工作階段有問題要問：{text}",
        "会话有问题要问：{text}",
        "セッションからの質問：{text}",
        "세션의 질문: {text}",
        "Eine Sitzung hat eine Frage: {text}",
    ),
    "Somebody wrote in a chat": (
        "聊天軟體裡有人說話",
        "聊天软件里有人说话",
        "チャットで誰かが書いた",
        "채팅에 누군가 글을 씀",
        "Jemand hat in einem Chat geschrieben",
    ),
    "A creature wrote to it": (
        "有生物寫訊息給它",
        "有生物写消息给它",
        "クリーチャーからメッセージ",
        "크리처가 메시지를 보냄",
        "Eine Kreatur hat ihm geschrieben",
    ),
    "In a conversation": (
        "聊天時",
        "聊天时",
        "会話の中で",
        "대화 중에",
        "In einem Gespräch",
    ),
    "A time it chose": (
        "自己定的時間",
        "自己定的时间",
        "自分で決めた時刻",
        "스스로 정한 시간",
        "Eine Zeit, die es gewählt hat",
    ),
    "A time it chose: {text}": (
        "自己定的時間：{text}",
        "自己定的时间：{text}",
        "自分で決めた時刻：{text}",
        "스스로 정한 시간: {text}",
        "Selbst gewählte Zeit: {text}",
    ),
    "On its list: {text}": (
        "清單上的：{text}",
        "清单上的：{text}",
        "リストから：{text}",
        "목록에서: {text}",
        "Von seiner Liste: {text}",
    ),
    "KT stopped or restarted in the middle of it": (
        "KT 在中途停止或重新啟動了",
        "KT 在中途停止或重新启动了",
        "途中で KT が停止または再起動しました",
        "도중에 KT가 멈추거나 다시 시작되었습니다",
        "KT wurde mittendrin beendet oder neu gestartet",
    ),
    "its model could not be reached": (
        "連不上它的模型",
        "连不上它的模型",
        "モデルにつながりませんでした",
        "모델에 연결할 수 없었습니다",
        "sein Modell war nicht erreichbar",
    ),
    "the limit of its model is reached for now": (
        "模型的用量暫時到上限了",
        "模型的用量暂时到上限了",
        "モデルの利用上限に達しています",
        "모델 사용 한도에 도달했습니다",
        "das Limit seines Modells ist vorerst erreicht",
    ),
    "its model refused the login or the key": (
        "模型不接受現在的登入或金鑰",
        "模型不接受现在的登录或密钥",
        "モデルがログインまたはキーを受け付けませんでした",
        "모델이 로그인 또는 키를 받아들이지 않았습니다",
        "sein Modell hat die Anmeldung oder den Schlüssel abgelehnt",
    ),
    "it took too long and was stopped": (
        "花太久，被停下來了",
        "花太久，被停下来了",
        "時間がかかりすぎたので止められました",
        "너무 오래 걸려 중지되었습니다",
        "es dauerte zu lange und wurde gestoppt",
    ),
    "its turn was stopped from outside": (
        "那一輪從外面被停掉了",
        "那一轮从外面被停掉了",
        "外からターンが止められました",
        "외부에서 턴이 중지되었습니다",
        "sein Zug wurde von außen gestoppt",
    ),
    "KT has no model for it yet": (
        "KT 還沒有模型給它用",
        "KT 还没有模型给它用",
        "KT に使えるモデルがまだありません",
        "KT에 아직 쓸 모델이 없습니다",
        "KT hat noch kein Modell dafür",
    ),
    "Connected": (
        "已連接",
        "已连接",
        "接続済み",
        "연결됨",
        "Verbunden",
    ),
    "Connecting": (
        "連接中",
        "连接中",
        "接続中",
        "연결 중",
        "Verbindet",
    ),
    "Not connected": (
        "沒有連上",
        "没有连上",
        "接続できていません",
        "연결되지 않음",
        "Nicht verbunden",
    ),
}


def reason(told: dict[str, str], say: Callable[..., str]) -> str:
    """Why it wakes, from its ``kind`` and ``text``, in the language of ``say``."""
    kind, text = told["kind"], told["text"]
    known = WHY.get(f"{kind}Text" if text else kind)
    return say(known, text=text) if known else text


__all__ = ["LINKED", "TROUBLE", "WHY", "WORDS", "reason"]
