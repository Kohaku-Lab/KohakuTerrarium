"""What helps when an address was not reached, in the languages of the user."""

from kohakuterrarium.utils.refusal import MCP, TITLES, told_apart

_CONNECTION = "Check the connection of this computer. If its network needs a proxy, set HTTPS_PROXY to the address of the proxy and start KT again."
_CERTIFICATE = "The network may put its own certificate in place of the real one. Ask whoever runs it for the certificate file, add it to the certificates of the system or set SSL_CERT_FILE to its path, and start KT again."
_PROXY = "Check the address of the proxy, or ask whoever runs the network to allow the connection."
_PROXY_SIGN_IN = "Put them into its address, HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT, and start KT again."
_NOT_ALLOWED = "It shows a page of its own instead. Ask whoever runs the network to allow the address."
REASON = "The reason: {said}"

# What helps when an address was not reached, whoever is there.
ON_THE_WAY = {
    "unreached": _CONNECTION,
    "untrusted": _CERTIFICATE,
    "proxy": _PROXY,
    "proxy_sign_in": _PROXY_SIGN_IN,
    "not_allowed": _NOT_ALLOWED,
}

# In Traditional and Simplified Chinese, Japanese, Korean and German.
WORDS: dict[str, tuple[str, ...]] = {
    TITLES["unreached"]: (
        "連不上 {service}",
        "连不上 {service}",
        "{service} に接続できません",
        "{service}에 연결할 수 없습니다",
        "{service} ist nicht erreichbar",
    ),
    TITLES["untrusted"]: (
        "這台電腦不信任 {service} 的憑證",
        "这台电脑不信任 {service} 的证书",
        "このコンピューターは {service} の証明書を信頼していません",
        "이 컴퓨터는 {service}의 인증서를 신뢰하지 않습니다",
        "Dieser Computer vertraut dem Zertifikat von {service} nicht",
    ),
    TITLES["proxy"]: (
        "proxy {service} 不讓 KT 通過",
        "网络代理 {service} 不让 KT 通过",
        "プロキシ {service} が KT を通しません",
        "프록시 {service}에서 KT를 통과시키지 않습니다",
        "Der Proxy {service} lässt KT nicht durch",
    ),
    TITLES["proxy_sign_in"]: (
        "proxy {service} 需要帳號和密碼",
        "网络代理 {service} 需要用户名和密码",
        "プロキシ {service} が名前とパスワードを求めています",
        "프록시 {service}에 이름과 비밀번호가 필요합니다",
        "Der Proxy {service} verlangt Name und Passwort",
    ),
    TITLES["not_allowed"]: (
        "這個網路不讓 KT 連到 {service}",
        "这个网络不让 KT 连到 {service}",
        "このネットワークは KT を {service} に接続させません",
        "이 네트워크에서 KT가 {service}에 연결하지 못하게 합니다",
        "Dieses Netz lässt KT nicht zu {service}",
    ),
    _CONNECTION: (
        "檢查這台電腦的網路連線。如果這個網路要經過 proxy，把 HTTPS_PROXY 設成 proxy 的位址，再重新啟動 KT。",
        "检查这台电脑的网络连接。如果这个网络要经过网络代理，把 HTTPS_PROXY 设成网络代理的地址，再重新启动 KT。",
        "このコンピューターの接続を確かめてください。プロキシが必要なネットワークなら、HTTPS_PROXY にそのアドレスを設定し、KT を起動し直してください。",
        "이 컴퓨터의 인터넷 연결을 확인하세요. 프록시가 필요한 네트워크라면 HTTPS_PROXY에 프록시 주소를 설정하고 KT를 다시 시작하세요.",
        "Prüfe die Verbindung dieses Computers. Braucht sein Netz einen Proxy, setze HTTPS_PROXY auf dessen Adresse und starte KT neu.",
    ),
    _CERTIFICATE: (
        "這個網路可能把憑證換成了自己的。向管理網路的人要憑證檔案，加到系統的憑證裡，或把 SSL_CERT_FILE 設成它的路徑，再重新啟動 KT。",
        "这个网络可能把证书换成了自己的。向管理网络的人要证书文件，加到系统的证书里，或把 SSL_CERT_FILE 设成它的路径，再重新启动 KT。",
        "ネットワークが証明書を独自のものに置き換えているのかもしれません。管理者に証明書ファイルをもらい、システムの証明書に加えるか SSL_CERT_FILE にそのパスを設定して、KT を起動し直してください。",
        "네트워크가 인증서를 자체 인증서로 바꾸었을 수 있습니다. 관리자에게 인증서 파일을 받아 시스템 인증서에 추가하거나 SSL_CERT_FILE에 그 경로를 설정하고 KT를 다시 시작하세요.",
        "Vielleicht ersetzt das Netz das Zertifikat durch ein eigenes. Lass dir von der Verwaltung die Zertifikatsdatei geben, füge sie den Zertifikaten des Systems hinzu oder setze SSL_CERT_FILE auf ihren Pfad, und starte KT neu.",
    ),
    _PROXY: (
        "檢查 proxy 的位址，或請管理網路的人放行這個連線。",
        "检查网络代理的地址，或请管理网络的人放行这个连接。",
        "プロキシのアドレスを確かめるか、ネットワークの管理者に接続の許可を頼んでください。",
        "프록시 주소를 확인하거나 네트워크 관리자에게 연결을 허용해 달라고 하세요.",
        "Prüfe die Adresse des Proxys, oder bitte die Verwaltung des Netzes, die Verbindung zu erlauben.",
    ),
    _PROXY_SIGN_IN: (
        "把它們寫進 proxy 的位址，HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT，再重新啟動 KT。",
        "把它们写进网络代理的地址，HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT，再重新启动 KT。",
        "プロキシのアドレスに入れて (HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT)、KT を起動し直してください。",
        "프록시 주소에 넣고(HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT) KT를 다시 시작하세요.",
        "Schreibe sie in seine Adresse, HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT, und starte KT neu.",
    ),
    _NOT_ALLOWED: (
        "它改為顯示自己的頁面。請管理網路的人放行這個位址。",
        "它改为显示自己的页面。请管理网络的人放行这个地址。",
        "代わりに独自のページを返しています。ネットワークの管理者に、このアドレスの許可を頼んでください。",
        "대신 자체 페이지를 보여 줍니다. 네트워크 관리자에게 이 주소를 허용해 달라고 하세요.",
        "Es zeigt stattdessen eine eigene Seite. Bitte die Verwaltung des Netzes, die Adresse zu erlauben.",
    ),
    REASON: (
        "原因：{said}",
        "原因：{said}",
        "原因：{said}",
        "이유: {said}",
        "Der Grund: {said}",
    ),
}


def of_the_way(text: str, place: int | None) -> tuple[str, str] | None:
    """The refusal that ``text`` begins with, what helps and the reason; and the rest.

    ``place`` is that of the language in :data:`WORDS`, None for English. None for a
    text without such a refusal, or about an MCP server, which is helped otherwise.
    """
    found = told_apart(text)
    if found is None or found[0].kind not in ON_THE_WAY:
        return None
    refusal, rest = found
    if refusal.service.endswith(MCP):
        return None

    def say(sentence: str, **values: str) -> str:
        words = sentence if place is None else WORDS[sentence][place]
        return words.format(**values)

    lines = [say(TITLES[refusal.kind], service=refusal.service)]
    lines.append(say(ON_THE_WAY[refusal.kind]))
    if refusal.said:
        lines.append(say(REASON, said=refusal.said))
    return "\n".join(lines), rest


__all__ = ["ON_THE_WAY", "REASON", "WORDS", "of_the_way"]
