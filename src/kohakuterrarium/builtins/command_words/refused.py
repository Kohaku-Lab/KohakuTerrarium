"""How a terminal says what the service of a model refused, and what helps."""

from collections.abc import Callable

from kohakuterrarium.builtins.command_words import refused_tools
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.outside.words import ON_THE_WAY
from kohakuterrarium.utils.refusal import TITLES, Refusal, told_apart

_AGAIN = "Enter it again with {command}."
_SIGN_IN = "Sign in with {command}."
_SIGN_IN_AGAIN = "Sign in again with {command}."
_OUTSIDE = (
    "Sign in with this command, in a terminal on the computer where the creature "
    "works: {command}"
)
_PROGRAM = (
    "Install or update it on the computer where the creature works, or choose "
    "another model with {choose}."
)
_PAY = "Add credit at {page}, or choose another model with {choose}."
_CREDIT = "Add credit there, or choose another model with {choose}."
_LIMIT = "It comes back later, or you raise it in your account. {choose} chooses another model until then."
_MODEL = "Choose another model with {choose}."
_CONTEXT = "Shorten it with /compact, or choose a model with more room with {choose}."
_LESS = "Give it less at once, or choose a model with more room with {choose}."
_CONTENT = "Change your message, or choose another model with {choose}."
_PICTURE = "Send it smaller or as PNG or JPEG, or choose another model with {choose}."
_SIZE = "Send less at once; smaller pictures help most."
_ADDRESS = (
    "Check the address with {command}. It is the one of the API, often ending in /v1."
)
_TOOLS = (
    "Choose another model with {choose}. A server of your own may only have to be "
    "started with tools: llama.cpp with --jinja, vLLM with --enable-auto-tool-choice."
)
_LATER = "Try again a little later, or choose another model with {choose}."
_RUNS = "Check that it runs and that its address is right: {command}."
_KEPT = "Your message is kept: write anything after that, and the creature goes on."
_RESEND = "This message did not get through: send it again once it works."

_HELP = {
    "key": _AGAIN,
    "sign_in": _SIGN_IN,
    "expired": _SIGN_IN_AGAIN,
    "program": _PROGRAM,
    "credit": _CREDIT,
    "limit": _LIMIT,
    "model": _MODEL,
    "region": _MODEL,
    "tools": _TOOLS,
    "context": _CONTEXT,
    "content": _CONTENT,
    "picture": _PICTURE,
    "size": _SIZE,
    "address": _ADDRESS,
    "unreadable": _LATER,
    "busy": _LATER,
    "away": _LATER,
    "refused": _CONTENT,
    **ON_THE_WAY,
}
# Going on as it is would only be refused again.
_CHANGES = ("content", "picture", "size", "refused")


def said_refusal(
    refusal: Refusal, say: Callable[..., str], setup: str, script: bool = False
) -> tuple[str, str]:
    """The heading and the text for ``refusal``.

    ``setup`` is the command that connects a model there; a ``script`` has no
    conversation to go on with and chooses its model with an option.
    """
    kind, provider = refusal.kind, refusal.provider
    if kind not in _HELP:
        title, *lines = refused_tools.said_service(refusal, say)
        return title, "\n".join(lines)
    help_text = _HELP[kind]
    names = {"service": refusal.service, "model": refusal.model}
    command = setup
    if kind in ("key", "sign_in", "expired") and provider and not setup.startswith("/"):
        command = to_run(f"kt login {provider}")
    if refusal.command:
        help_text, command = _OUTSIDE, refusal.command
    if kind == "address" or kind == "away" and refusal.own:
        help_text = _ADDRESS if kind == "address" else _RUNS
        command = to_run(f"kt config provider edit {provider}".rstrip())
    if kind == "credit" and refusal.page:
        help_text = _PAY
    if kind == "context" and script:
        help_text = _LESS
    choose = "--llm" if script else "/model"
    lines = [say(help_text, command=command, choose=choose, page=refusal.page)]
    if not script and kind not in _CHANGES:
        lines.append(say(_RESEND if refusal.again else _KEPT))
    if refusal.note:
        lines.append(refusal.note)
    if refusal.said:
        lines.append(refused_tools.said_reason(refusal, say))
    return say(TITLES[kind], **names), "\n".join(lines)


def said_in_result(text: str, say: Callable[..., str]) -> str:
    """The error of a sub-agent, with a refusal in it said in the language of ``say``."""
    label, mark, line = text.partition(": ")
    if not mark or not label.isupper():
        label, mark, line = "", "", text
    found = told_apart(line)
    if found is None:
        return text
    refusal, rest = found
    title = say(TITLES[refusal.kind], service=refusal.service, model=refusal.model)
    told = [f"{label}{mark}{title}"]
    if refusal.said:
        told.append(refused_tools.said_reason(refusal, say))
    return "\n".join([*told, *filter(None, [rest])])


# In Traditional and Simplified Chinese, Japanese, Korean and German.
_WORDS = {
    TITLES["key"]: (
        "{service} 不接受這把金鑰",
        "{service} 不接受这个密钥",
        "{service} がこのキーを受け付けません",
        "{service}에서 이 키를 받아들이지 않습니다",
        "{service} nimmt den Schlüssel nicht an",
    ),
    TITLES["sign_in"]: (
        "{service} 需要登入",
        "{service} 需要登录",
        "{service} へのログインが必要です",
        "{service}에 로그인해야 합니다",
        "{service} braucht deine Anmeldung",
    ),
    TITLES["expired"]: (
        "你在 {service} 的登入已經過期",
        "你在 {service} 的登录已经过期",
        "{service} へのログインの期限が切れました",
        "{service} 로그인이 만료되었습니다",
        "Deine Anmeldung bei {service} ist abgelaufen",
    ),
    TITLES["credit"]: (
        "{service} 的帳號沒有餘額了",
        "{service} 的账号没有余额了",
        "{service} のアカウントに残高がありません",
        "{service} 계정에 잔액이 없습니다",
        "Das Konto bei {service} hat kein Guthaben mehr",
    ),
    TITLES["limit"]: (
        "{service} 帳號的用量已經用完",
        "{service} 账号的用量已经用完",
        "{service} のアカウントは利用上限に達しました",
        "{service} 계정의 사용 한도를 다 썼습니다",
        "Das Limit des Kontos bei {service} ist aufgebraucht",
    ),
    TITLES["model"]: (
        "{service} 不讓這個帳號使用 {model}",
        "{service} 不让这个账号使用 {model}",
        "{service} ではこのアカウントで {model} を使えません",
        "{service}에서 이 계정으로는 {model}을(를) 쓸 수 없습니다",
        "{service} bietet diesem Konto {model} nicht an",
    ),
    TITLES["tools"]: (
        "{service} 上的 {model} 不能呼叫工具",
        "{service} 上的 {model} 不能调用工具",
        "{service} の {model} はツールを呼び出せません",
        "{service}의 {model}은(는) 도구를 호출할 수 없습니다",
        "{model} bei {service} kann keine Werkzeuge aufrufen",
    ),
    _TOOLS: (
        "用 {choose} 換一個模型。如果是自己的伺服器，可能只要在啟動時開啟工具："
        "llama.cpp 加上 --jinja，vLLM 加上 --enable-auto-tool-choice。",
        "用 {choose} 换一个模型。如果是自己的服务器，可能只要在启动时打开工具："
        "llama.cpp 加上 --jinja，vLLM 加上 --enable-auto-tool-choice。",
        "{choose} で別のモデルを選んでください。自分のサーバーなら、ツールを有効にして起動するだけで"
        "済むことがあります。llama.cpp は --jinja、vLLM は --enable-auto-tool-choice です。",
        "{choose}(으)로 다른 모델을 고르세요. 직접 운영하는 서버라면 도구를 켜고 시작하기만 하면 될 수 있습니다. llama.cpp는 --jinja, vLLM은 --enable-auto-tool-choice입니다.",
        "Wähle mit {choose} ein anderes Modell. Ein eigener Server muss vielleicht nur mit "
        "Werkzeugen gestartet werden: llama.cpp mit --jinja, vLLM mit "
        "--enable-auto-tool-choice.",
    ),
    TITLES["region"]: (
        "{service} 不在這個國家或地區提供服務",
        "{service} 不在这个国家或地区提供服务",
        "{service} はこの国ではサービスを提供していません",
        "{service}은(는) 이 국가에서 서비스를 제공하지 않습니다",
        "{service} bedient dieses Land nicht",
    ),
    TITLES["context"]: (
        "對話對 {model} 來說太長了",
        "上下文超出了 {model} 的长度上限",
        "会話が {model} には長すぎます",
        "대화가 너무 길어 {model}이(가) 처리할 수 없습니다",
        "Das Gespräch ist zu lang für {model}",
    ),
    TITLES["content"]: (
        "{service} 拒絕回答這個內容",
        "{service} 拒绝回答这个内容",
        "{service} がこの内容への回答を拒否しました",
        "{service}에서 이 내용에 답하기를 거부했습니다",
        "{service} lehnt eine Antwort darauf ab",
    ),
    TITLES["picture"]: (
        "{service} 無法使用對話裡的某張圖片",
        "{service} 无法使用上下文里的某张图片",
        "{service} が会話の中の画像を使えません",
        "{service}에서 대화에 있는 이미지를 쓸 수 없습니다",
        "{service} kann ein Bild in diesem Gespräch nicht verwenden",
    ),
    TITLES["size"]: (
        "這次的請求對 {service} 來說太大了",
        "本次请求超出了 {service} 的大小上限",
        "リクエストが {service} には大きすぎます",
        "요청이 너무 커서 {service}에서 받을 수 없습니다",
        "Die Anfrage ist zu groß für {service}",
    ),
    TITLES["address"]: (
        "{service} 的網址上回應的不是模型服務",
        "{service} 的地址返回的不是模型服务",
        "{service} のアドレスで応答したのはモデルのサービスではありません",
        "{service} 주소에서 응답한 것은 모델 서비스가 아닙니다",
        "Unter der Adresse von {service} antwortet kein Modelldienst",
    ),
    TITLES["unreadable"]: (
        "{service} 的回答，KT 讀不懂",
        "{service} 的回答，KT 读不懂",
        "{service} の回答を KT が読み取れません",
        "{service}의 응답을 KT가 읽을 수 없습니다",
        "KT kann die Antwort von {service} nicht lesen",
    ),
    TITLES["busy"]: (
        "{service} 收到太多請求",
        "向 {service} 发送的请求过于频繁",
        "{service} へのリクエストが多すぎます",
        "{service}에 요청이 너무 많습니다",
        "{service} bekommt zu viele Anfragen",
    ),
    TITLES["away"]: (
        "{service} 沒有回應",
        "{service} 没有响应",
        "{service} が応答しません",
        "{service}이(가) 응답하지 않습니다",
        "{service} antwortet nicht",
    ),
    TITLES["refused"]: (
        "{service} 拒絕了這次請求",
        "{service} 拒绝了这次请求",
        "{service} がリクエストを拒否しました",
        "{service}에서 요청을 거부했습니다",
        "{service} lehnt die Anfrage ab",
    ),
    _AGAIN: (
        "用 {command} 重新輸入。",
        "用 {command} 重新输入。",
        "{command} でもう一度入力してください。",
        "{command}(으)로 다시 입력하세요.",
        "Gib ihn mit {command} noch einmal ein.",
    ),
    _SIGN_IN: (
        "用 {command} 登入。",
        "用 {command} 登录。",
        "{command} でログインしてください。",
        "{command}(으)로 로그인하세요.",
        "Melde dich mit {command} an.",
    ),
    _SIGN_IN_AGAIN: (
        "用 {command} 重新登入。",
        "用 {command} 重新登录。",
        "{command} でもう一度ログインしてください。",
        "{command}(으)로 다시 로그인하세요.",
        "Melde dich mit {command} neu an.",
    ),
    _OUTSIDE: (
        "在生物所在的電腦上打開終端機，用這個指令登入：{command}",
        "在生物所在的电脑上打开终端，用这个命令登录：{command}",
        "クリーチャーが動いているコンピューターのターミナルで、このコマンドを使ってログインしてください：{command}",
        "크리처가 일하는 컴퓨터의 터미널에서 이 명령으로 로그인하세요: {command}",
        "Melde dich mit diesem Befehl an, in einem Terminal auf dem Computer, auf dem die Kreatur arbeitet: {command}",
    ),
    _PROGRAM: (
        "在生物所在的電腦上安裝或更新它，或用 {choose} 換一個模型。",
        "在生物所在的电脑上安装或更新它，或用 {choose} 换一个模型。",
        "クリーチャーが動いているコンピューターにインストールするか更新するか、{choose} で別のモデルを選んでください。",
        "크리처가 일하는 컴퓨터에 설치하거나 업데이트하거나, {choose}(으)로 다른 모델을 고르세요.",
        "Installiere oder aktualisiere es auf dem Computer, auf dem die Kreatur arbeitet, oder wähle mit {choose} ein anderes Modell.",
    ),
    _PAY: (
        "到 {page} 儲值，或用 {choose} 換一個模型。",
        "到 {page} 充值，或用 {choose} 换一个模型。",
        "{page} で支払うか、{choose} で別のモデルを選んでください。",
        "{page}에서 결제하거나 {choose}(으)로 다른 모델을 고르세요.",
        "Lade es unter {page} auf, oder wähle mit {choose} ein anderes Modell.",
    ),
    _CREDIT: (
        "到那裡儲值，或用 {choose} 換一個模型。",
        "到那里充值，或用 {choose} 换一个模型。",
        "そこで支払うか、{choose} で別のモデルを選んでください。",
        "그곳에서 결제하거나 {choose}(으)로 다른 모델을 고르세요.",
        "Lade es dort auf, oder wähle mit {choose} ein anderes Modell.",
    ),
    _LIMIT: (
        "之後會恢復，你也可以在帳號裡提高上限。在那之前用 {choose} 換一個模型。",
        "之后会恢复，你也可以在账号里提高上限。在那之前用 {choose} 换一个模型。",
        "時間がたつとまた使えます。アカウントで上限を上げることもできます。それまでは {choose} で別のモデルを選べます。",
        "나중에 회복되며, 계정에서 한도를 올릴 수도 있습니다. 그때까지는 {choose}(으)로 다른 모델을 고를 수 있습니다.",
        "Es kommt später wieder, oder du erhöhst es in deinem Konto. Bis dahin wählt {choose} ein anderes Modell.",
    ),
    _MODEL: (
        "用 {choose} 換一個模型。",
        "用 {choose} 换一个模型。",
        "{choose} で別のモデルを選んでください。",
        "{choose}(으)로 다른 모델을 고르세요.",
        "Wähle mit {choose} ein anderes Modell.",
    ),
    _CONTEXT: (
        "用 /compact 縮短，或用 {choose} 換一個容量更大的模型。",
        "用 /compact 缩短，或用 {choose} 换一个容量更大的模型。",
        "/compact で短くするか、{choose} でもっと長い会話を扱えるモデルを選んでください。",
        "/compact로 줄이거나 {choose}(으)로 더 긴 대화를 다루는 모델을 고르세요.",
        "Kürze es mit /compact, oder wähle mit {choose} ein Modell mit mehr Platz.",
    ),
    _LESS: (
        "一次少給一點，或用 {choose} 換一個容量更大的模型。",
        "一次少给一点，或用 {choose} 换一个容量更大的模型。",
        "一度に渡す量を減らすか、{choose} でもっと長い会話を扱えるモデルを選んでください。",
        "한 번에 주는 양을 줄이거나 {choose}(으)로 더 긴 대화를 다루는 모델을 고르세요.",
        "Gib ihm weniger auf einmal, oder wähle mit {choose} ein Modell mit mehr Platz.",
    ),
    _CONTENT: (
        "修改你的訊息，或用 {choose} 換一個模型。",
        "修改你的消息，或用 {choose} 换一个模型。",
        "メッセージを変えるか、{choose} で別のモデルを選んでください。",
        "메시지를 바꾸거나 {choose}(으)로 다른 모델을 고르세요.",
        "Ändere deine Nachricht, oder wähle mit {choose} ein anderes Modell.",
    ),
    _PICTURE: (
        "把圖片縮小或改成 PNG、JPEG 再送，或用 {choose} 換一個模型。",
        "把图片缩小或改成 PNG、JPEG 再发，或用 {choose} 换一个模型。",
        "小さくするか PNG か JPEG にして送るか、{choose} で別のモデルを選んでください。",
        "더 작게 하거나 PNG 또는 JPEG로 보내거나, {choose}(으)로 다른 모델을 고르세요.",
        "Schick es kleiner oder als PNG oder JPEG, oder wähle mit {choose} ein anderes Modell.",
    ),
    _SIZE: (
        "一次少送一點，縮小圖片最有用。",
        "一次少发一点，缩小图片最有用。",
        "一度に送る量を減らしてください。画像を小さくするのがいちばん効きます。",
        "한 번에 보내는 양을 줄이세요. 이미지를 줄이는 것이 가장 도움이 됩니다.",
        "Schick weniger auf einmal; kleinere Bilder helfen am meisten.",
    ),
    _ADDRESS: (
        "用 {command} 檢查網址。要填的是 API 的網址，結尾常常是 /v1。",
        "请用 {command} 检查地址。此处应填 API 接口地址，通常以 /v1 结尾。",
        "{command} でアドレスを確かめてください。API のアドレスで、多くは /v1 で終わります。",
        "{command}(으)로 주소를 확인하세요. API의 주소이며 보통 /v1로 끝납니다.",
        "Prüfe die Adresse mit {command}. Es ist die der API und endet oft auf /v1.",
    ),
    _LATER: (
        "過一會兒再試，或用 {choose} 換一個模型。",
        "过一会儿再试，或用 {choose} 换一个模型。",
        "少し待ってからもう一度試すか、{choose} で別のモデルを選んでください。",
        "잠시 뒤 다시 시도하거나 {choose}(으)로 다른 모델을 고르세요.",
        "Versuche es etwas später noch einmal, oder wähle mit {choose} ein anderes Modell.",
    ),
    _RUNS: (
        "確認它正在執行，網址也沒有錯：{command}。",
        "确认它正在运行，地址也没有错：{command}。",
        "動いていることと、アドレスが正しいことを確かめてください：{command}",
        "실행 중인지, 주소가 맞는지 확인하세요: {command}",
        "Prüfe, ob er läuft und ob die Adresse stimmt: {command}.",
    ),
    _KEPT: (
        "你的訊息還在：處理好之後隨便寫一句，生物就會接著做。",
        "你的消息还在：处理好之后随便写一句，生物就会接着做。",
        "メッセージは残っています。そのあと何か書けば、クリーチャーが続けます。",
        "메시지는 보관되어 있습니다. 그다음 아무 말이나 쓰면 크리처가 이어서 진행합니다.",
        "Deine Nachricht bleibt erhalten: Schreib danach irgendetwas, dann macht die Kreatur weiter.",
    ),
    _RESEND: (
        "這則訊息沒有送到：能用之後請再送一次。",
        "这条消息没有送到：能用之后请再发一次。",
        "このメッセージは届いていません。使えるようになったら、もう一度送ってください。",
        "이 메시지는 전달되지 않았습니다. 다시 쓸 수 있게 되면 한 번 더 보내세요.",
        "Diese Nachricht kam nicht an: Schick sie noch einmal, sobald es geht.",
    ),
}


def words(place: int) -> dict[str, str]:
    """The sentences of the language at ``place`` in ``_WORDS``."""
    ours = {sentence: said[place] for sentence, said in _WORDS.items()}
    return ours | refused_tools.words(place)


__all__ = ["said_in_result", "said_refusal", "words"]
