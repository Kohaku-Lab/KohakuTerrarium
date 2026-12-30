"""Why the model list of a provider was not read and what helps, in the six languages.

An English sentence is its own key; its translations are in the order of
``utils.sentences.LANGUAGES``. What the provider answered stands on a line of its own.
"""

from kohakuterrarium.utils.wording.language import system_language
from kohakuterrarium.utils.wording.sentences import LANGUAGES, Table
from kohakuterrarium.utils.wording.template import values_of

NOTHING_ANSWERS = "Nothing answers at the address of this provider. Start its model server, then try again."
NO_LIST = "There is no model list at the address of this provider. Check the address, or add the model by its name."
NO_ACCESS = "The provider does not give its model list to this key or sign-in. Check it, and what it may be used for."
LATER = "The provider does not give its model list right now. Try again a little later."
REFUSED = (
    "The provider refused to give its model list. Check its address and its settings."
)
UNREADABLE = "The provider sent something that is not a model list. Check its address; it often ends in /v1."
INCOMPLETE = "The provider sent only a part of its model list. Read it again."
QWEN_ADDRESS = (
    "The address of Qwen has to end in /compatible-mode/v1. Correct it in its settings."
)
NO_KEY = "There is no key for {name} yet. Enter it in the settings of the provider."
NO_GROK = "Nobody is signed in to Grok. Sign in, then read the list again."
UNKNOWN = "There is no provider {name}. Choose another one."
NOT_OFFERED = "KT cannot read which models {name} has. Check its address, or add the model by its name."
PACKAGE_FAILED = "The package of this provider could not read its model list. Update the package, or add the model by its name."
CODEX_LATER = (
    "The Codex sign-in has to be renewed, but its server does not answer: {why}"
)
CODEX_EXPIRED = "The Codex sign-in has expired and could not be renewed ({why}). Sign in with {command} or in the web UI's settings."
CODEX_AGAIN = (
    "The Codex sign-in has expired. Sign in again: Settings > Models, or {command}."
)
ANSWERED = "It answered: {said}"

WORDS: Table = {
    NOTHING_ANSWERS: (
        "這個供應商的位址沒有回應。請先啟動它的模型伺服器，再試一次。",
        "这个供应商的地址没有响应。请先启动它的模型服务器，再试一次。",
        "このプロバイダーのアドレスから応答がありません。モデルサーバーを起動してから、もう一度試してください。",
        "이 제공자의 주소에서 응답이 없습니다. 모델 서버를 시작한 뒤 다시 시도하세요.",
        "Unter der Adresse dieses Anbieters antwortet nichts. Starte seinen Modellserver und versuch es noch einmal.",
    ),
    NO_LIST: (
        "這個供應商的位址上沒有模型清單。檢查位址，或直接用名稱新增模型。",
        "这个供应商的地址上没有模型列表。检查地址，或直接用名称添加模型。",
        "このプロバイダーのアドレスにはモデル一覧がありません。アドレスを確かめるか、名前でモデルを追加してください。",
        "이 제공자의 주소에는 모델 목록이 없습니다. 주소를 확인하거나 이름으로 모델을 추가하세요.",
        "Unter der Adresse dieses Anbieters gibt es keine Modellliste. Prüfe die Adresse oder füge das Modell mit seinem Namen hinzu.",
    ),
    NO_ACCESS: (
        "供應商不讓這把金鑰或這個登入讀取模型清單。檢查它是否正確，以及它有哪些權限。",
        "供应商不允许当前密钥或登录账号读取模型列表。请检查凭据是否正确，以及权限是否足够。",
        "プロバイダーは、このキーまたはログインにモデル一覧を渡しません。正しいか、何に使えるものかを確かめてください。",
        "제공자가 이 키나 로그인에는 모델 목록을 주지 않습니다. 올바른지, 무엇에 쓸 수 있는지 확인하세요.",
        "Der Anbieter gibt diesem Schlüssel oder dieser Anmeldung seine Modellliste nicht. Prüfe, ob sie stimmen und wofür sie gelten.",
    ),
    LATER: (
        "供應商現在沒有給出模型清單。過一會兒再試一次。",
        "供应商现在没有给出模型列表。过一会儿再试一次。",
        "プロバイダーは今、モデル一覧を返しません。少し待ってから、もう一度試してください。",
        "제공자가 지금은 모델 목록을 주지 않습니다. 잠시 뒤에 다시 시도하세요.",
        "Der Anbieter gibt seine Modellliste gerade nicht heraus. Versuch es etwas später noch einmal.",
    ),
    REFUSED: (
        "供應商拒絕給出模型清單。檢查它的位址和設定。",
        "供应商拒绝给出模型列表。检查它的地址和设置。",
        "プロバイダーがモデル一覧の提供を拒否しました。アドレスと設定を確かめてください。",
        "제공자가 모델 목록 제공을 거부했습니다. 주소와 설정을 확인하세요.",
        "Der Anbieter hat seine Modellliste verweigert. Prüfe seine Adresse und seine Einstellungen.",
    ),
    UNREADABLE: (
        "供應商傳回的不是模型清單。檢查它的位址，通常以 /v1 結尾。",
        "供应商返回的不是模型列表。检查它的地址，通常以 /v1 结尾。",
        "プロバイダーが返したものはモデル一覧ではありません。アドレスを確かめてください。多くは /v1 で終わります。",
        "제공자가 보낸 것은 모델 목록이 아닙니다. 주소를 확인하세요. 보통 /v1로 끝납니다.",
        "Der Anbieter hat etwas geschickt, das keine Modellliste ist. Prüfe seine Adresse; oft endet sie auf /v1.",
    ),
    INCOMPLETE: (
        "供應商只傳回一部分的模型清單。請重新讀取一次。",
        "供应商只返回了一部分模型列表。请重新读取一次。",
        "プロバイダーはモデル一覧の一部しか返しませんでした。もう一度読み込んでください。",
        "제공자가 모델 목록의 일부만 보냈습니다. 다시 읽어 주세요.",
        "Der Anbieter hat nur einen Teil seiner Modellliste geschickt. Lies sie noch einmal ein.",
    ),
    QWEN_ADDRESS: (
        "Qwen 的位址要以 /compatible-mode/v1 結尾。請在它的設定裡更正。",
        "Qwen 的地址要以 /compatible-mode/v1 结尾。请在它的设置里更正。",
        "Qwen のアドレスは /compatible-mode/v1 で終わる必要があります。設定で直してください。",
        "Qwen의 주소는 /compatible-mode/v1로 끝나야 합니다. 설정에서 고치세요.",
        "Die Adresse von Qwen muss auf /compatible-mode/v1 enden. Berichtige sie in seinen Einstellungen.",
    ),
    NO_KEY: (
        "還沒有 {name} 的金鑰。請在這個供應商的設定裡輸入。",
        "还没有 {name} 的密钥。请在这个供应商的设置里输入。",
        "{name} のキーがまだありません。プロバイダーの設定で入力してください。",
        "{name}의 키가 아직 없습니다. 제공자 설정에서 입력하세요.",
        "Für {name} gibt es noch keinen Schlüssel. Gib ihn in den Einstellungen des Anbieters ein.",
    ),
    NO_GROK: (
        "還沒有登入 Grok。請先登入，再重新讀取清單。",
        "还没有登录 Grok。请先登录，再重新读取列表。",
        "Grok にログインしていません。ログインしてから、一覧をもう一度読み込んでください。",
        "Grok에 로그인되어 있지 않습니다. 로그인한 뒤 목록을 다시 읽으세요.",
        "Bei Grok ist niemand angemeldet. Melde dich an und lies die Liste noch einmal ein.",
    ),
    UNKNOWN: (
        "沒有供應商 {name}。請選擇另一個。",
        "没有供应商 {name}。请选择另一个。",
        "プロバイダー {name} はありません。別のものを選んでください。",
        "제공자 {name}이(가) 없습니다. 다른 제공자를 선택하세요.",
        "Den Anbieter {name} gibt es nicht. Wähle einen anderen.",
    ),
    NOT_OFFERED: (
        "KT 讀不到 {name} 有哪些模型。檢查它的位址，或直接用名稱新增模型。",
        "KT 读不到 {name} 有哪些模型。检查它的地址，或直接用名称添加模型。",
        "KT は {name} にどのモデルがあるかを読めません。アドレスを確かめるか、名前でモデルを追加してください。",
        "KT는 {name}에 어떤 모델이 있는지 읽을 수 없습니다. 주소를 확인하거나 이름으로 모델을 추가하세요.",
        "KT kann nicht lesen, welche Modelle {name} hat. Prüfe die Adresse oder füge das Modell mit seinem Namen hinzu.",
    ),
    PACKAGE_FAILED: (
        "這個供應商的套件讀不到模型清單。更新這個套件，或直接用名稱新增模型。",
        "该供应商的扩展包无法读取模型列表。请更新扩展包，或直接按名称添加模型。",
        "このプロバイダーのパッケージはモデル一覧を読めませんでした。パッケージを更新するか、名前でモデルを追加してください。",
        "이 제공자의 패키지가 모델 목록을 읽지 못했습니다. 패키지를 업데이트하거나 이름으로 모델을 추가하세요.",
        "Das Paket dieses Anbieters konnte seine Modellliste nicht lesen. Aktualisiere es oder füge das Modell mit seinem Namen hinzu.",
    ),
    CODEX_LATER: (
        "ChatGPT 的登入需要更新，但它的伺服器沒有回應：{why}",
        "ChatGPT 的登录需要更新，但它的服务器没有响应：{why}",
        "ChatGPT のログインを更新する必要がありますが、サーバーが応答しません：{why}",
        "ChatGPT 로그인을 갱신해야 하지만 서버가 응답하지 않습니다: {why}",
        "Die Anmeldung bei ChatGPT muss erneuert werden, aber der Server antwortet nicht: {why}",
    ),
    CODEX_EXPIRED: (
        "ChatGPT 的登入已經過期，無法更新（{why}）。用 {command} 或在網頁的設定裡重新登入。",
        "ChatGPT 的登录已经过期，无法更新（{why}）。用 {command} 或在网页的设置里重新登录。",
        "ChatGPT のログインは期限切れで、更新できませんでした（{why}）。{command} か Web 画面の設定でログインし直してください。",
        "ChatGPT 로그인이 만료되었고 갱신하지 못했습니다({why}). {command} 또는 웹 화면의 설정에서 다시 로그인하세요.",
        "Die Anmeldung bei ChatGPT ist abgelaufen und ließ sich nicht erneuern ({why}). Melde dich mit {command} oder in den Einstellungen der Webseite an.",
    ),
    CODEX_AGAIN: (
        "ChatGPT 的登入已經過期。在「設定 → 模型」或用 {command} 重新登入。",
        "ChatGPT 的登录已经过期。在“设置 → 模型”或用 {command} 重新登录。",
        "ChatGPT のログインは期限切れです。「設定 → モデル」か {command} でログインし直してください。",
        "ChatGPT 로그인이 만료되었습니다. ‘설정 → 모델’ 또는 {command}(으)로 다시 로그인하세요.",
        "Die Anmeldung bei ChatGPT ist abgelaufen. Melde dich unter „Einstellungen → Modelle“ oder mit {command} neu an.",
    ),
    ANSWERED: (
        "它的回應：{said}",
        "返回内容：{said}",
        "応答：{said}",
        "응답: {said}",
        "Seine Antwort: {said}",
    ),
}


def translated(text: str, language: str | None = None) -> str:
    """``text`` in ``language``, or in that of the terminal; "" when it is no reason of here."""
    language = language or system_language()
    first, *more = text.split("\n")
    said = _said(first, language)
    if not said:
        return ""
    return "\n".join([said, *(_said(line, language) or line for line in more)])


def _said(line: str, language: str) -> str:
    for sentence, words in WORDS.items():
        if (values := values_of(sentence, line)) is not None:
            place = LANGUAGES.index(language) if language in LANGUAGES else None
            return line if place is None else words[place].format(**values)
    return ""


__all__ = ["WORDS", "translated"]
