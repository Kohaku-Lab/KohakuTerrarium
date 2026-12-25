"""How a terminal says what a tool, a search or an install was refused, and what helps."""

from collections.abc import Callable

from kohakuterrarium.core.jobs.job import FINAL_STATE_LABELS
from kohakuterrarium.llm.profiles.companies import PROVIDERS
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.refusal import NOTICED_HERE, TITLES, Refusal, told_apart

# The end of the name of an MCP server.
MCP = " (MCP)"
_ASK_A_SITE = "web_fetch"
_CHOICE = ("web_search", _ASK_A_SITE)
_IDS = {known.name: known.id for known in PROVIDERS.values()}

_ENTER = "Enter one with {command}."
_AGAIN = "Enter it again with {command}."
_SIGN_IN = "Sign in with {command}."
_PAY = "Add credit at {page}."
_PAY_THERE = "Add credit there."
_COMES_BACK = "It comes back later, or you raise it in your account."
_WAIT = "Try again a little later."
_CONNECTION = "Check the connection of this computer."
_OTHER_MODEL = "Choose another model."
_ASK_ELSE = "Ask for something else."
_LESS = "Give it less at once."
_CHOOSE = "Another service can be chosen in the options of {tool}."
_CHECK_URL = "Check the address."
_OPEN = "Open the page yourself and paste here what matters."
_MCP_COMMAND = "Check its command in the MCP settings."
_MCP_STARTING = (
    "Its first start may still be downloading it. Try again in a moment, or give it "
    "more seconds in the MCP settings."
)
_MCP_ADDRESS = "Check that it runs, and its address in the MCP settings."
_MCP_SIGN_IN = "Give it a valid token in the MCP settings."
_GIT = (
    "Check the address. For a private one, sign in to Git on this computer first, "
    "for example with gh auth login."
)
_SAID = "{service} said: {said}"
_REASON = "The reason: {said}"

_HELP = {
    "no_key": _ENTER,
    "key": _AGAIN,
    "no_sign_in": _SIGN_IN,
    "sign_in": _SIGN_IN,
    "expired": _SIGN_IN,
    "credit": _PAY_THERE,
    "limit": _COMES_BACK,
    "busy": _WAIT,
    "away": _WAIT,
    "unreached": _CONNECTION,
    "model": _OTHER_MODEL,
    "content": _ASK_ELSE,
    "size": _LESS,
    "gone": _CHECK_URL,
    "blocked": _OPEN,
    "empty": _OPEN,
    "repository": _GIT,
}
_MCP_HELP = {
    "program": _MCP_COMMAND,
    "ended": _MCP_COMMAND,
    "starting": _MCP_STARTING,
    "no_server": _MCP_ADDRESS,
    "unreached": _MCP_ADDRESS,
    "away": _MCP_ADDRESS,
    "denied": _MCP_SIGN_IN,
    "busy": _WAIT,
}
_SIGNS_IN = {"grok-subscription": "grok login"}
# httpx for an address that is not reached: the title says it already
_NO_WAY_THROUGH = "All connection attempts failed"
_NOT_FOUND = "command not found: "
_NO_COMMAND = "this computer has no command {command}"


def said_title(refusal: Refusal, say: Callable[..., str]) -> str:
    """What was refused, without a full stop."""
    names = {"service": refusal.service, "model": refusal.model}
    return say(TITLES[refusal.kind], **names)


def said_service(
    refusal: Refusal, say: Callable[..., str], tool: str = ""
) -> list[str]:
    """The title, what helps and the reason, a line each."""
    lines = [said_title(refusal, say)]
    lines += _help(refusal, say, tool)
    if refusal.said and refusal.said != _NO_WAY_THROUGH:
        lines.append(said_reason(refusal, say))
    return lines


def said_reason(refusal: Refusal, say: Callable[..., str]) -> str:
    """The service's own words, or the reason that KT found."""
    if refusal.kind in NOTICED_HERE:
        command = refusal.said.removeprefix(_NOT_FOUND)
        known = command != refusal.said
        said = say(_NO_COMMAND, command=command) if known else refusal.said
        return say(_REASON, said=said)
    if not refusal.service:
        return refusal.said
    return say(_SAID, service=refusal.service, said=refusal.said)


def said_tool_error(text: str, say: Callable[..., str], tool: str = "") -> str:
    """The error of ``tool``, with a refusal in it said in the language of ``say``.

    Of what else the text holds, the user reads how to enter an unknown key and what
    an MCP server answered; the rest is advice for the model.
    """
    found = told_apart(text.lstrip().removeprefix(FINAL_STATE_LABELS["error"]))
    if found is None:
        return text
    refusal, rest = found
    lines = said_service(refusal, say, tool)
    unknown_key = refusal.kind == "no_key" and refusal.service not in _IDS
    of_server = refusal.service.endswith(MCP) and refusal.said not in rest
    if unknown_key or of_server or refusal.service.endswith(MCP) and not refusal.said:
        lines.append(rest)
    return "\n".join(filter(None, lines))


def _help(refusal: Refusal, say: Callable[..., str], tool: str) -> list[str]:
    kind, service = refusal.kind, refusal.service
    if service.endswith(MCP):
        return [say(_MCP_HELP[kind])] if kind in _MCP_HELP else []
    provider = _IDS.get(service, "")
    if kind == "no_key" and not provider or kind not in _HELP:
        return []
    company = PROVIDERS.get(provider)
    page = (company.billing_page or company.key_page) if company else ""
    sentence = _PAY if kind == "credit" and page else _HELP[kind]
    command = _SIGNS_IN.get(provider) or to_run(f"kt login {provider}".rstrip())
    lines = [say(sentence, command=command, page=page)]
    if tool in _CHOICE and _chosen(service):
        lines.append(say(_CHOOSE, tool=tool))
    return lines


def _chosen(service: str) -> bool:
    """Whether ``service`` was chosen in the options of a tool, and is not a site."""
    return service in _IDS or service == "DuckDuckGo"


# In Traditional and Simplified Chinese, Japanese, Korean and German.
_WORDS = {
    TITLES["no_key"]: (
        "還沒有 {service} 的金鑰",
        "还没有 {service} 的密钥",
        "{service} のキーが保存されていません",
        "저장된 {service} 키가 없습니다",
        "Für {service} ist kein Schlüssel gespeichert",
    ),
    TITLES["no_sign_in"]: (
        "還沒有登入 {service}",
        "还没有登录 {service}",
        "{service} にログインしていません",
        "{service}에 로그인되어 있지 않습니다",
        "Bei {service} ist niemand angemeldet",
    ),
    TITLES["unreached"]: (
        "連不上 {service}",
        "连不上 {service}",
        "{service} に接続できません",
        "{service}에 연결할 수 없습니다",
        "{service} ist nicht erreichbar",
    ),
    TITLES["gone"]: (
        "{service} 沒有這個頁面",
        "{service} 没有这个页面",
        "{service} にそのページはありません",
        "{service}에 그런 페이지가 없습니다",
        "Diese Seite gibt es bei {service} nicht",
    ),
    TITLES["blocked"]: (
        "{service} 不讓 KT 讀這個頁面",
        "{service} 不让 KT 读这个页面",
        "{service} は KT にこのページを読ませません",
        "{service}에서 KT가 이 페이지를 읽지 못하게 합니다",
        "{service} lässt KT diese Seite nicht lesen",
    ),
    TITLES["empty"]: (
        "{service} 的這個頁面沒有 KT 讀得到的內容",
        "{service} 的这个页面没有 KT 读得到的内容",
        "{service} のページに KT が読める内容がありません",
        "{service} 페이지에 KT가 읽을 수 있는 내용이 없습니다",
        "Auf der Seite von {service} ist nichts, was KT lesen kann",
    ),
    TITLES["denied"]: (
        "{service} 需要有效的登入，不讓 KT 進去",
        "{service} 需要有效的登录，不让 KT 进去",
        "{service} は有効なログインがないと KT を受け付けません",
        "{service}에 들어가려면 올바른 로그인이 필요합니다",
        "{service} lässt KT ohne gültige Anmeldung nicht hinein",
    ),
    TITLES["program"]: (
        "{service} 的程式無法啟動",
        "{service} 的程序无法启动",
        "{service} のプログラムを起動できません",
        "{service} 프로그램을 시작할 수 없습니다",
        "Das Programm von {service} lässt sich nicht starten",
    ),
    TITLES["ended"]: (
        "{service} 的程式一啟動就結束了",
        "{service} 的程序一启动就结束了",
        "{service} のプログラムはすぐに終了しました",
        "{service} 프로그램이 시작하자마자 끝났습니다",
        "Das Programm von {service} hat sich gleich wieder beendet",
    ),
    TITLES["starting"]: (
        "{service} 還沒有回應",
        "{service} 还没有回应",
        "{service} はまだ応答していません",
        "{service}이(가) 아직 응답하지 않았습니다",
        "{service} hat noch nicht geantwortet",
    ),
    _MCP_STARTING: (
        "第一次啟動時可能還在下載。過一會兒再試，或到 MCP 設定給它更多秒數。",
        "第一次启动时可能还在下载。过一会儿再试，或到 MCP 设置给它更多秒数。",
        "初回の起動ではまだダウンロード中かもしれません。少し待ってもう一度試すか、MCP 設定で秒数を増やしてください。",
        "처음 시작할 때는 아직 내려받는 중일 수 있습니다. 잠시 뒤 다시 시도하거나 MCP 설정에서 시간을 늘리세요.",
        "Beim ersten Start wird es vielleicht noch heruntergeladen. Versuche es gleich noch einmal, oder gib ihm in den MCP-Einstellungen mehr Sekunden.",
    ),
    TITLES["no_server"]: (
        "{service} 的網址上回應的不是 MCP 伺服器",
        "{service} 的地址上回应的不是 MCP 服务器",
        "{service} のアドレスで応答したのは MCP サーバーではありません",
        "{service} 주소에서 응답한 것은 MCP 서버가 아닙니다",
        "Unter der Adresse von {service} antwortet kein MCP-Server",
    ),
    TITLES["repository"]: (
        "{service} 沒有這個儲存庫，或它是私人的",
        "{service} 没有这个仓库，或它是私有的",
        "{service} にそのリポジトリはないか、非公開です",
        "{service}에 그런 저장소가 없거나 비공개입니다",
        "Dieses Repository gibt es bei {service} nicht, oder es ist privat",
    ),
    _ENTER: (
        "用 {command} 輸入。",
        "用 {command} 输入。",
        "{command} で入力してください。",
        "{command}(으)로 입력하세요.",
        "Gib einen mit {command} ein.",
    ),
    _SIGN_IN: (
        "用 {command} 登入。",
        "用 {command} 登录。",
        "{command} でログインしてください。",
        "{command}(으)로 로그인하세요.",
        "Melde dich mit {command} an.",
    ),
    _PAY: (
        "到 {page} 儲值。",
        "到 {page} 充值。",
        "{page} で支払ってください。",
        "{page}에서 결제하세요.",
        "Lade es unter {page} auf.",
    ),
    _PAY_THERE: (
        "到那裡儲值。",
        "到那里充值。",
        "そこで支払ってください。",
        "그곳에서 결제하세요.",
        "Lade es dort auf.",
    ),
    _COMES_BACK: (
        "之後會恢復，你也可以在帳號裡提高上限。",
        "之后会恢复，你也可以在账号里提高上限。",
        "時間がたつとまた使えます。アカウントで上限を上げることもできます。",
        "나중에 회복되며, 계정에서 한도를 올릴 수도 있습니다.",
        "Es kommt später wieder, oder du erhöhst es in deinem Konto.",
    ),
    _WAIT: (
        "過一會兒再試。",
        "过一会儿再试。",
        "少し待ってからもう一度試してください。",
        "잠시 뒤 다시 시도하세요.",
        "Versuche es etwas später noch einmal.",
    ),
    _CONNECTION: (
        "檢查這台電腦的網路連線。",
        "检查这台电脑的网络连接。",
        "このコンピューターの接続を確かめてください。",
        "이 컴퓨터의 인터넷 연결을 확인하세요.",
        "Prüfe die Verbindung dieses Computers.",
    ),
    _OTHER_MODEL: (
        "換一個模型。",
        "换一个模型。",
        "別のモデルを選んでください。",
        "다른 모델을 고르세요.",
        "Wähle ein anderes Modell.",
    ),
    _ASK_ELSE: (
        "換一個要求。",
        "换一个要求。",
        "別の内容を頼んでください。",
        "다른 내용으로 요청하세요.",
        "Bitte um etwas anderes.",
    ),
    _LESS: (
        "一次少給一點。",
        "一次少给一点。",
        "一度に渡す量を減らしてください。",
        "한 번에 주는 양을 줄이세요.",
        "Gib ihm weniger auf einmal.",
    ),
    _CHOOSE: (
        "也可以在 {tool} 的選項裡換一個服務。",
        "也可以在 {tool} 的选项里换一个服务。",
        "{tool} のオプションで別のサービスも選べます。",
        "{tool}의 옵션에서 다른 서비스를 고를 수도 있습니다.",
        "In den Optionen von {tool} lässt sich ein anderer Dienst wählen.",
    ),
    _CHECK_URL: (
        "檢查網址。",
        "检查网址。",
        "アドレスを確かめてください。",
        "주소를 확인하세요.",
        "Prüfe die Adresse.",
    ),
    _OPEN: (
        "自己打開頁面，把重要的部分貼到這裡。",
        "自己打开页面，把重要的部分贴到这里。",
        "ページを自分で開いて、必要な部分をここに貼ってください。",
        "페이지를 직접 열어 필요한 부분을 여기에 붙여 넣으세요.",
        "Öffne die Seite selbst und füge hier ein, was wichtig ist.",
    ),
    _MCP_COMMAND: (
        "到 MCP 設定檢查它的指令。",
        "到 MCP 设置检查它的命令。",
        "MCP の設定でコマンドを確かめてください。",
        "MCP 설정에서 명령을 확인하세요.",
        "Prüfe den Befehl in den MCP-Einstellungen.",
    ),
    _MCP_ADDRESS: (
        "確認它正在執行，並到 MCP 設定檢查它的網址。",
        "确认它正在运行，并到 MCP 设置检查它的地址。",
        "動いていることと、MCP の設定にあるアドレスを確かめてください。",
        "실행 중인지, MCP 설정의 주소가 맞는지 확인하세요.",
        "Prüfe, ob er läuft, und seine Adresse in den MCP-Einstellungen.",
    ),
    _MCP_SIGN_IN: (
        "到 MCP 設定填入有效的權杖。",
        "到 MCP 设置填入有效的令牌。",
        "MCP の設定で有効なトークンを入れてください。",
        "MCP 설정에 올바른 토큰을 넣으세요.",
        "Gib ihm in den MCP-Einstellungen ein gültiges Token.",
    ),
    _GIT: (
        "檢查網址。私人的要先在這台電腦上登入 Git，例如用 gh auth login。",
        "检查地址。私有的要先在这台电脑上登录 Git，例如用 gh auth login。",
        "アドレスを確かめてください。非公開のものは、先にこのコンピューターで Git にログインします。たとえば gh auth login です。",
        "주소를 확인하세요. 비공개라면 먼저 이 컴퓨터에서 Git에 로그인하세요. 예: gh auth login",
        "Prüfe die Adresse. Für ein privates melde dich zuerst auf diesem Computer bei Git an, zum Beispiel mit gh auth login.",
    ),
    _SAID: (
        "{service} 的原話：{said}",
        "{service} 的原话：{said}",
        "{service} からの返事：{said}",
        "{service}의 답: {said}",
        "{service} sagt: {said}",
    ),
    _REASON: (
        "原因：{said}",
        "原因：{said}",
        "原因：{said}",
        "이유: {said}",
        "Der Grund: {said}",
    ),
}


def words(place: int) -> dict[str, str]:
    """The sentences of the language at ``place`` in ``_WORDS``."""
    return {sentence: said[place] for sentence, said in _WORDS.items()}


__all__ = ["MCP", "said_service", "said_tool_error", "words"]
