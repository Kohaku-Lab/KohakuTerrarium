"""How the terminals say why a Drive has no turn now (``terrarium.drive.standing``)."""

# In the order zh-TW, zh-CN, ja, ko, de.
WORDS: dict[str, tuple[str, ...]] = {
    "reason": ("原因", "原因", "理由", "이유", "Grund"),
    "blocked": ("卡住", "卡住", "停滞", "막힘", "blockiert"),
    "stopped": (
        "停住了",
        "停住了",
        "停止中",
        "중지됨",
        "steht",
    ),
    "resting": (
        "休息中",
        "休息中",
        "休止中",
        "쉬는 중",
        "ruht",
    ),
    "waits for {what}": (
        "正在等：{what}",
        "正在等：{what}",
        "終了待ち：{what}",
        "기다리는 중: {what}",
        "wartet auf {what}",
    ),
    "the tool {name}": (
        "工具 {name}",
        "工具 {name}",
        "ツール {name}",
        "도구 {name}",
        "das Werkzeug {name}",
    ),
    "a command": (
        "1 個指令",
        "1 个命令",
        "コマンド 1 件",
        "명령 1개",
        "einen Befehl",
    ),
    "{n} commands": (
        "{n} 個指令",
        "{n} 个命令",
        "コマンド {n} 件",
        "명령 {n}개",
        "{n} Befehle",
    ),
    "another machine": (
        "另一台電腦",
        "另一台机器",
        "別のマシン",
        "다른 컴퓨터",
        "eine andere Maschine",
    ),
    "{some}, {one}": (
        "{some}、{one}",
        "{some}、{one}",
        "{some}、{one}",
        "{some}, {one}",
        "{some}, {one}",
    ),
    "{some} and {last}": (
        "{some} 和 {last}",
        "{some} 和 {last}",
        "{some}、{last}",
        "{some}, {last}",
        "{some} und {last}",
    ),
    "{some} and {n} more": (
        "{some}，另外 {n} 個",
        "{some}，另外 {n} 个",
        "{some}、ほか {n}",
        "{some} 외 {n}",
        "{some} und {n} weitere",
    ),
    "stopped: {used} of {limit} runs used": (
        "停住了：{limit} 次已用了 {used} 次",
        "停住了：{limit} 次已用了 {used} 次",
        "停止：{limit} 回のうち {used} 回を使用",
        "중지됨: {limit}번 중 {used}번 사용",
        "steht: {used} von {limit} Läufen verbraucht",
    ),
    "stopped: {used} of {limit} tool calls used": (
        "停住了：工具呼叫 {limit} 次已用了 {used} 次",
        "停住了：工具调用 {limit} 次已用了 {used} 次",
        "停止：ツール呼び出し {limit} 回のうち {used} 回を使用",
        "중지됨: 도구 호출 {limit}번 중 {used}번 사용",
        "steht: {used} von {limit} Werkzeugaufrufen verbraucht",
    ),
    "stopped: {used} of {limit} minutes used": (
        "停住了：{limit} 分鐘已用了 {used} 分鐘",
        "停住了：{limit} 分钟已用了 {used} 分钟",
        "停止：{limit} 分のうち {used} 分を使用",
        "중지됨: {limit}분 중 {used}분 사용",
        "steht: {used} von {limit} Minuten verbraucht",
    ),
    "stopped: the money limit of ${limit} is reached, ${used} used": (
        "停住了：已達 ${limit} 的金額上限，已用了 ${used}",
        "停住了：已达 ${limit} 的金额上限，已用了 ${used}",
        "停止：金額の上限 ${limit} に達しました（${used} を使用）",
        "중지됨: 금액 한도 ${limit}에 도달, ${used} 사용",
        "steht: Die Geldgrenze von ${limit} ist erreicht, ${used} verbraucht",
    ),
    "stopped: the money limit of ${limit} of {name} is reached": (
        "停住了：已達 {name} 的 ${limit} 金額上限",
        "停住了：已达 {name} 的 ${limit} 金额上限",
        "停止：{name} の金額の上限 ${limit} に達しました",
        "중지됨: {name}의 금액 한도 ${limit}에 도달",
        "steht: Die Geldgrenze von ${limit} von {name} ist erreicht",
    ),
    "blocked: {why}": (
        "卡住：{why}",
        "卡住：{why}",
        "停滞：{why}",
        "막힘: {why}",
        "blockiert: {why}",
    ),
    "its turns failed": (
        "它的那幾輪都失敗了",
        "它的那几轮都失败了",
        "ターンが失敗しました",
        "턴이 실패했습니다",
        "seine Runden sind fehlgeschlagen",
    ),
    "it could not be determined whether it goes on": (
        "無法判斷它能不能繼續",
        "无法判断它能不能继续",
        "続けられるか判断できませんでした",
        "계속할 수 있는지 알 수 없었습니다",
        "es ließ sich nicht feststellen, ob er weitergeht",
    ),
    "the user sent it back": (
        "使用者退回了",
        "用户退回了",
        "ユーザーが差し戻しました",
        "사용자가 돌려보냈습니다",
        "vom Nutzer zurückgegeben",
    ),
    "says it is done: approve it or let it go on": (
        "它說做完了：由你確認，或讓它繼續",
        "它说做完了：由你确认，或让它继续",
        "完了と報告：承認するか、続けさせてください",
        "끝났다고 합니다: 확인하거나 계속하게 하세요",
        "meldet sich fertig: bestätigen oder weitermachen lassen",
    ),
    "stopped: no creature has it": (
        "停住了：沒有生物接手",
        "停住了：没有生物接手",
        "停止：担当するクリーチャーがいません",
        "중지됨: 맡은 크리처가 없습니다",
        "steht: keine Kreatur hat ihn",
    ),
    "waits until you let it go on": (
        "等你讓它繼續",
        "等你让它继续",
        "続行の指示を待っています",
        "계속하게 할 때까지 기다립니다",
        "wartet, bis du ihn weitermachen lässt",
    ),
    "does not go on now: {why}": (
        "現在不會繼續：{why}",
        "现在不会继续：{why}",
        "今は続きません：{why}",
        "지금은 계속하지 않음: {why}",
        "geht jetzt nicht weiter: {why}",
    ),
    "The model answered with nothing": (
        "模型什麼都沒有回答",
        "模型什么都没有回答",
        "モデルが何も答えませんでした",
        "모델이 아무 답도 하지 않았습니다",
        "Das Modell hat nichts geantwortet",
    ),
    "this computer has no command {command}": (
        "這台電腦沒有 {command} 這個指令",
        "这台电脑没有 {command} 这个命令",
        "このコンピューターに {command} というコマンドはありません",
        "이 컴퓨터에 {command} 명령이 없습니다",
        "diesen Befehl gibt es auf diesem Computer nicht: {command}",
    ),
    "last result": (
        "上次的結果",
        "上次的结果",
        "前回の結果",
        "마지막 결과",
        "letztes Ergebnis",
    ),
}


def words(nth: int) -> dict[str, str]:
    """The sentences in the ``nth`` language."""
    return {english: translated[nth] for english, translated in WORDS.items()}


__all__ = ["WORDS", "words"]
