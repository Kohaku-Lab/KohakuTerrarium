"""What the result page of a sign-in says, in every language of the web interface."""

WORDS: dict[str, dict[str, str]] = {
    "en": {
        "close": "You can close this tab.",
        "done.title": "You are signed in",
        "done.hint": "KohakuTerrarium can use {service} now.",
        "failed.title": "The sign-in did not work",
        "failed.hint": "Go back to KohakuTerrarium to try again.",
        "stale.title": "This page is from an earlier sign-in",
        "stale.hint": "Use the newest page that KohakuTerrarium opened.",
        "cause.other": "KohakuTerrarium shows what went wrong.",
        "cause.denied": "{service} did not allow it.",
        "cause.no_access": "This account may not use {service} here. Ask the administrator of its workspace.",
        "cause.no_code": "The answer of {service} was incomplete.",
        "cause.refused": "{service} did not accept the sign-in.",
        "cause.unreachable": "KohakuTerrarium could not reach {service}.",
        "cause.not_saved": "The login could not be saved on this computer.",
        "cause.code_off": "{service} does not offer the sign-in with a code here. Use the browser.",
        "cause.replaced": "Another sign-in took the place of this one.",
    },
    "zh-TW": {
        "close": "可以關閉這個分頁了。",
        "done.title": "已登入",
        "done.hint": "KohakuTerrarium 現在可以使用 {service}。",
        "failed.title": "登入沒有成功",
        "failed.hint": "請回到 KohakuTerrarium 再試一次。",
        "stale.title": "這一頁屬於先前的登入",
        "stale.hint": "請使用 KohakuTerrarium 最新打開的那一頁。",
        "cause.other": "原因會顯示在 KohakuTerrarium 裡。",
        "cause.denied": "{service} 沒有允許這次登入。",
        "cause.no_access": "這個帳號在這裡不能使用 {service}。請洽它所屬工作區的管理員。",
        "cause.no_code": "{service} 的回覆不完整。",
        "cause.refused": "{service} 沒有接受這次登入。",
        "cause.unreachable": "KohakuTerrarium 連不到 {service}。",
        "cause.not_saved": "登入資訊無法存到這台電腦。",
        "cause.code_off": "{service} 在這裡不提供用代碼登入。請改用瀏覽器。",
        "cause.replaced": "另一次登入取代了這一次。",
    },
    "zh-CN": {
        "close": "可以关闭这个标签页了。",
        "done.title": "已登录",
        "done.hint": "KohakuTerrarium 现在可以使用 {service}。",
        "failed.title": "登录失败",
        "failed.hint": "请回到 KohakuTerrarium 再试一次。",
        "stale.title": "此页面来自之前的登录请求",
        "stale.hint": "请使用 KohakuTerrarium 最新打开的那一页。",
        "cause.other": "原因会显示在 KohakuTerrarium 里。",
        "cause.denied": "{service} 没有允许这次登录。",
        "cause.no_access": "这个账号在这里不能使用 {service}。请联系它所属工作区的管理员。",
        "cause.no_code": "{service} 的回复不完整。",
        "cause.refused": "{service} 没有接受这次登录。",
        "cause.unreachable": "KohakuTerrarium 连不上 {service}。",
        "cause.not_saved": "登录信息无法存到这台电脑。",
        "cause.code_off": "{service} 在此处不支持使用验证码登录，请改用浏览器。",
        "cause.replaced": "另一次登录取代了这一次。",
    },
    "ja": {
        "close": "このタブは閉じてかまいません。",
        "done.title": "ログインしました",
        "done.hint": "KohakuTerrarium で {service} を使えます。",
        "failed.title": "ログインできませんでした",
        "failed.hint": "KohakuTerrarium に戻って、もう一度試してください。",
        "stale.title": "このページは前のログインのものです",
        "stale.hint": "KohakuTerrarium が最後に開いたページを使ってください。",
        "cause.other": "原因は KohakuTerrarium に表示されます。",
        "cause.denied": "{service} で許可されませんでした。",
        "cause.no_access": "このアカウントでは、ここで {service} を使えません。ワークスペースの管理者に相談してください。",
        "cause.no_code": "{service} からの返事が不完全でした。",
        "cause.refused": "{service} がログインを受け付けませんでした。",
        "cause.unreachable": "KohakuTerrarium から {service} に接続できませんでした。",
        "cause.not_saved": "ログイン情報をこのコンピューターに保存できませんでした。",
        "cause.code_off": "ここでは {service} のコードによるログインを使えません。ブラウザーを使ってください。",
        "cause.replaced": "別のログインが始まったため、終了しました。",
    },
    "ko": {
        "close": "이 탭은 닫아도 됩니다.",
        "done.title": "로그인했습니다",
        "done.hint": "이제 KohakuTerrarium에서 {service} 계정을 쓸 수 있습니다.",
        "failed.title": "로그인하지 못했습니다",
        "failed.hint": "KohakuTerrarium으로 돌아가 다시 시도하세요.",
        "stale.title": "이전 로그인의 페이지입니다",
        "stale.hint": "KohakuTerrarium이 가장 최근에 연 페이지를 사용하세요.",
        "cause.other": "원인은 KohakuTerrarium에 표시됩니다.",
        "cause.denied": "{service}에서 허용하지 않았습니다.",
        "cause.no_access": "이 계정으로는 여기서 {service} 서비스를 쓸 수 없습니다. 워크스페이스 관리자에게 문의하세요.",
        "cause.no_code": "{service}의 응답이 완전하지 않습니다.",
        "cause.refused": "{service}에서 로그인을 받아들이지 않았습니다.",
        "cause.unreachable": "KohakuTerrarium이 {service}에 연결하지 못했습니다.",
        "cause.not_saved": "로그인 정보를 이 컴퓨터에 저장하지 못했습니다.",
        "cause.code_off": "여기서는 {service}의 코드 로그인을 쓸 수 없습니다. 브라우저를 사용하세요.",
        "cause.replaced": "다른 로그인이 시작되어 끝났습니다.",
    },
    "de": {
        "close": "Du kannst diesen Tab schließen.",
        "done.title": "Du bist angemeldet",
        "done.hint": "KohakuTerrarium kann jetzt {service} nutzen.",
        "failed.title": "Die Anmeldung hat nicht geklappt",
        "failed.hint": "Versuche es in KohakuTerrarium noch einmal.",
        "stale.title": "Diese Seite gehört zu einer früheren Anmeldung",
        "stale.hint": "Nimm die neueste Seite, die KohakuTerrarium geöffnet hat.",
        "cause.other": "KohakuTerrarium zeigt, woran es lag.",
        "cause.denied": "{service} hat es nicht erlaubt.",
        "cause.no_access": "Dieses Konto darf {service} hier nicht nutzen. Frag die Verwaltung seines Arbeitsbereichs.",
        "cause.no_code": "Die Antwort von {service} war unvollständig.",
        "cause.refused": "{service} hat die Anmeldung nicht angenommen.",
        "cause.unreachable": "KohakuTerrarium konnte {service} nicht erreichen.",
        "cause.not_saved": "Die Anmeldung konnte auf diesem Computer nicht gespeichert werden.",
        "cause.code_off": "{service} bietet hier keine Anmeldung mit Code an. Nimm den Browser.",
        "cause.replaced": "Eine andere Anmeldung hat diese abgelöst.",
    },
}

_TRADITIONAL = {"hant", "tw", "hk", "mo"}


def language(accepted: str) -> str:
    """The first language of an ``Accept-Language`` header that the page has."""
    for entry in accepted.split(","):
        parts = entry.split(";")[0].strip().lower().split("-")
        if parts[0] == "zh":
            return "zh-TW" if _TRADITIONAL & set(parts) else "zh-CN"
        if parts[0] in WORDS:
            return parts[0]
    return "en"


def text(key: str, lang: str = "en", *, service: str = "") -> str:
    """The text of ``key``, filled in."""
    return WORDS[lang][key].format(service=service)


__all__ = ["WORDS", "language", "text"]
