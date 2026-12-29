"""Why a Gem wakes and what kept it from working, in the words of its page."""

from collections.abc import Callable
from typing import Any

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
    "room": "You called it into a chat room",
    "letter": "A creature wrote to it",
    "talk": "In a conversation",
    "chosen": "A time it chose",
    "chosenText": "A time it chose: {text}",
    "itemText": "On its list: {text}",
    "charging": "Your phone began to charge",
    "unplugged": "You unplugged your phone",
    "tag": "You touched a tag",
    "tagText": "You touched the tag “{text}”",
    "arrived": "You arrived at a place",
    "arrivedText": "You arrived at “{text}”",
    "left": "You left a place",
    "leftText": "You left “{text}”",
}
TROUBLE = {
    "cut": "KT stopped or restarted in the middle of it",
    "away": "its model could not be reached",
    "limit": "the limit of its model is reached for now",
    "key": "its model refused the login or the key",
    "program": "the program that runs its model cannot be started",
    "credit": "the account of its model has no credit left",
    "unavailable": "its model is not offered to this account",
    "address": "what answers at the address of its model is not a model service",
    "context": "its conversation is too long for its model",
    "content": "its model refused to answer",
    "long": "it took too long and was stopped",
    "outside": "its turn was stopped from outside",
    "model": "KT has no model for it yet",
}
LINKED = {
    "connected": "Connected",
    "connecting": "Connecting",
    "problem": "Not connected",
}
# What it uses in a month: whether it is measured, and whether there is a price.
MONTH = {
    (False, True): "About {tokens} tokens and ${usd} a month. A guess, until it has "
    "woken a few times.",
    (False, False): "About {tokens} tokens a month. A guess, until it has woken a few "
    "times.",
    (True, True): "About {tokens} tokens and ${usd} a month, by its last days.",
    (True, False): "About {tokens} tokens a month, by its last days.",
}
# The same in a list, by whether there is a price.
A_MONTH = {
    True: "about {tokens} tokens and ${usd} a month",
    False: "about {tokens} tokens a month",
}
WORDS = {
    A_MONTH[True]: (
        "每月約 {tokens} 個 token、{usd} 美元",
        "每月约 {tokens} 个 Token、{usd} 美元",
        "月におよそ {tokens} トークン、{usd} ドル",
        "한 달에 약 {tokens} 토큰, {usd}달러",
        "etwa {tokens} Tokens und {usd} $ im Monat",
    ),
    A_MONTH[False]: (
        "每月約 {tokens} 個 token",
        "每月约 {tokens} 个 Token",
        "月におよそ {tokens} トークン",
        "한 달에 약 {tokens} 토큰",
        "etwa {tokens} Tokens im Monat",
    ),
    MONTH[False, True]: (
        "每月約 {tokens} 個 token、{usd} 美元。這是估計，等它醒過幾次就照實際的算。",
        "每月约 {tokens} 个 Token、{usd} 美元。这是估计，等它醒过几次就按实际的算。",
        "月におよそ {tokens} トークン、{usd} ドル。何度か起きるまでは目安です。",
        "한 달에 약 {tokens} 토큰, {usd}달러. 몇 번 깨어나기 전까지는 추정치입니다.",
        "Etwa {tokens} Tokens und {usd} $ im Monat. Geschätzt, bis es ein paar Mal wach war.",
    ),
    MONTH[False, False]: (
        "每月約 {tokens} 個 token。這是估計，等它醒過幾次就照實際的算。",
        "每月约 {tokens} 个 Token。这是估计，等它醒过几次就按实际的算。",
        "月におよそ {tokens} トークン。何度か起きるまでは目安です。",
        "한 달에 약 {tokens} 토큰. 몇 번 깨어나기 전까지는 추정치입니다.",
        "Etwa {tokens} Tokens im Monat. Geschätzt, bis es ein paar Mal wach war.",
    ),
    MONTH[True, True]: (
        "照最近幾天算，每月約 {tokens} 個 token、{usd} 美元。",
        "按最近几天算，每月约 {tokens} 个 Token、{usd} 美元。",
        "ここ数日の実績では、月におよそ {tokens} トークン、{usd} ドル。",
        "최근 며칠 기준으로 한 달에 약 {tokens} 토큰, {usd}달러.",
        "Nach den letzten Tagen etwa {tokens} Tokens und {usd} $ im Monat.",
    ),
    MONTH[True, False]: (
        "照最近幾天算，每月約 {tokens} 個 token。",
        "按最近几天算，每月约 {tokens} 个 Token。",
        "ここ数日の実績では、月におよそ {tokens} トークン。",
        "최근 며칠 기준으로 한 달에 약 {tokens} 토큰.",
        "Nach den letzten Tagen etwa {tokens} Tokens im Monat.",
    ),
    "Its first wake": (
        "第一次醒來",
        "第一次醒来",
        "はじめての目覚め",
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
        "前回終わらなかったため、もう一度",
        "지난번에 끝내지 못해 다시",
        "Noch einmal, weil es zuletzt nicht fertig wurde",
    ),
    "Its list has open entries": (
        "清單上還有事",
        "清单上还有事",
        "リストに残っている用件",
        "목록에 남은 일이 있음",
        "Auf der Liste steht noch etwas",
    ),
    "You put something on its list": (
        "你在清單上交代了新的事",
        "你在清单上交代了新的事",
        "リストに新しい用件",
        "사용자가 목록에 새 일을 추가함",
        "Du hast etwas auf seine Liste gesetzt",
    ),
    "You woke it": (
        "你叫醒了它",
        "你叫醒了它",
        "あなたからの呼びかけ",
        "사용자가 깨움",
        "Du hast es geweckt",
    ),
    "A session finished: {text}": (
        "對話做完了：{text}",
        "对话做完了：{text}",
        "セッションの完了：{text}",
        "세션이 끝남: {text}",
        "Eine Sitzung ist fertig: {text}",
    ),
    "A session failed: {text}": (
        "對話失敗了：{text}",
        "对话失败了：{text}",
        "セッションの失敗：{text}",
        "세션 실패: {text}",
        "Eine Sitzung ist fehlgeschlagen: {text}",
    ),
    "A session has a question: {text}": (
        "對話裡有問題要問：{text}",
        "对话里有问题要问：{text}",
        "セッションからの質問：{text}",
        "세션의 질문: {text}",
        "Eine Sitzung hat eine Frage: {text}",
    ),
    "You called it into a chat room": (
        "你在聊天室裡叫了它",
        "你在聊天室里叫了它",
        "あなたがチャットルームに呼んだ",
        "대화방에서 당신이 부름",
        "Du hast es in einen Chatraum gerufen",
    ),
    "Somebody wrote in a chat": (
        "聊天軟體裡有人說話",
        "聊天软件里有人说话",
        "チャットへの書き込み",
        "채팅에 누군가 글을 씀",
        "Jemand hat in einem Chat geschrieben",
    ),
    "Your phone began to charge": (
        "手機開始充電了",
        "手机开始充电了",
        "スマホの充電が始まった",
        "휴대폰이 충전을 시작함",
        "Dein Handy lädt",
    ),
    "You unplugged your phone": (
        "手機拔掉充電線了",
        "手机拔掉充电线了",
        "スマホの充電をやめた",
        "휴대폰 충전기를 뽑음",
        "Du hast dein Handy vom Strom genommen",
    ),
    "You touched a tag": (
        "手機感應到貼紙了",
        "手机碰了一下标签",
        "タグにタッチした",
        "태그에 댐",
        "Du hast einen Tag berührt",
    ),
    "You touched the tag “{text}”": (
        "手機感應到「{text}」貼紙了",
        "手机碰了一下“{text}”标签",
        "タグ「{text}」にタッチした",
        "‘{text}’ 태그에 댐",
        "Du hast den Tag „{text}“ berührt",
    ),
    "You arrived at a place": (
        "你到了一個地點",
        "你到了一个地点",
        "ある場所に着いた",
        "어떤 장소에 도착함",
        "Du bist an einem Ort angekommen",
    ),
    "You arrived at “{text}”": (
        "你到「{text}」了",
        "你到“{text}”了",
        "「{text}」に着いた",
        "‘{text}’에 도착함",
        "Du bist bei „{text}“ angekommen",
    ),
    "You left a place": (
        "你離開了一個地點",
        "你离开了一个地点",
        "ある場所を離れた",
        "어떤 장소에서 떠남",
        "Du hast einen Ort verlassen",
    ),
    "You left “{text}”": (
        "你離開「{text}」了",
        "你离开“{text}”了",
        "「{text}」を離れた",
        "‘{text}’에서 떠남",
        "Du hast „{text}“ verlassen",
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
        "做到一半 KT 停掉或重新啟動了",
        "KT 中途停止或重启了",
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
    "the program that runs its model cannot be started": (
        "執行它的模型的程式無法啟動",
        "运行它的模型的程序无法启动",
        "モデルを動かすプログラムを起動できません",
        "모델을 실행하는 프로그램을 시작할 수 없습니다",
        "das Programm für sein Modell lässt sich nicht starten",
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
    "the account of its model has no credit left": (
        "它的模型帳號沒有餘額了",
        "它的模型账号没有余额了",
        "モデルのアカウントに残高がありません",
        "모델 계정에 잔액이 없습니다",
        "das Konto seines Modells hat kein Guthaben mehr",
    ),
    "its model is not offered to this account": (
        "這個帳號不能用它的模型",
        "这个账号不能用它的模型",
        "このアカウントではそのモデルを使えません",
        "이 계정에서는 그 모델을 쓸 수 없습니다",
        "sein Modell steht diesem Konto nicht zur Verfügung",
    ),
    "what answers at the address of its model is not a model service": (
        "它的模型網址上回應的不是模型服務",
        "它的模型地址上响应的不是模型服务",
        "モデルのアドレスで応答したのはモデルのサービスではありません",
        "모델 주소에서 응답한 것은 모델 서비스가 아닙니다",
        "unter der Adresse seines Modells antwortet kein Modelldienst",
    ),
    "its conversation is too long for its model": (
        "對話對它的模型來說太長了",
        "上下文对它的模型来说太长了",
        "会話がモデルには長すぎます",
        "대화가 너무 길어 모델이 처리할 수 없습니다",
        "sein Gespräch ist zu lang für sein Modell",
    ),
    "its model refused to answer": (
        "模型拒絕回答",
        "模型拒绝回答",
        "モデルが回答を拒否しました",
        "모델이 답변을 거부했습니다",
        "sein Modell hat die Antwort verweigert",
    ),
    "it took too long and was stopped": (
        "花太久，被停下來了",
        "花太久，被停下来了",
        "時間がかかりすぎたので止められました",
        "너무 오래 걸려 중지되었습니다",
        "es dauerte zu lange und wurde angehalten",
    ),
    "its turn was stopped from outside": (
        "那一輪從外面被停掉了",
        "那一轮被外部停掉了",
        "外からターンが止められました",
        "외부에서 턴이 중지되었습니다",
        "seine Runde wurde von außen angehalten",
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
        "接続しています",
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


def a_month(
    told: dict[str, Any], rhythm: str, say: Callable[..., str], short: bool = False
) -> str:
    """What ``rhythm`` uses in a month, from the answer of ``gems.month``; ``short``:
    without how that is known."""
    one = told["rhythms"][rhythm]
    paid = one["usd"] is not None
    said = A_MONTH[paid] if short else MONTH[told["measured"], paid]
    tokens = one["tokens"]
    for unit, suffix in ((1_000_000, "M"), (1000, "k")):
        if tokens >= unit:
            return say(said, tokens=f"{tokens / unit:g}{suffix}", usd=one["usd"])
    return say(said, tokens=tokens, usd=one["usd"])


__all__ = ["LINKED", "MONTH", "TROUBLE", "WHY", "WORDS", "a_month", "reason"]
