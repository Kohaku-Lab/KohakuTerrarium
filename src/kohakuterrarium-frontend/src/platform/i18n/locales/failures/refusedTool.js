// What helps when a tool, an MCP server, a search or an install was refused.
export default {
  en: {
    "chat.refusedTool.no_key": "Enter one in the settings.",
    "chat.refusedTool.key": "Enter it again in the settings.",
    "chat.refusedTool.no_sign_in": "Sign in there in the settings.",
    "chat.refusedTool.sign_in": "Sign in again in the settings.",
    "chat.refusedTool.credit": "Add credit there.",
    "chat.refusedTool.limit": "It resets later, or you can raise it in your account.",
    "chat.refusedTool.wait": "Try again a little later.",
    "chat.refusedTool.unreached":
      "Check the connection of this computer. If its network needs a proxy, set HTTPS_PROXY to the address of the proxy and start KT again.",
    "chat.refusedTool.untrusted":
      "The network may put its own certificate in place of the real one. Ask whoever runs it for the certificate file, add it to the certificates of the system or set SSL_CERT_FILE to its path, and start KT again.",
    "chat.refusedTool.proxy":
      "Check the address of the proxy, or ask whoever runs the network to allow the connection.",
    "chat.refusedTool.proxy_sign_in":
      "Put them into its address, HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT, and start KT again.",
    "chat.refusedTool.not_allowed":
      "It shows a page of its own instead. Ask whoever runs the network to allow the address.",
    "chat.refusedTool.model": "Choose another model.",
    "chat.refusedTool.content": "Ask for something else.",
    "chat.refusedTool.size": "Give it less at once.",
    "chat.refusedTool.gone": "Check the address.",
    "chat.refusedTool.blocked": "Open the page yourself and paste here what matters.",
    "chat.refusedTool.repository":
      "Check the address. For a private one, sign in to Git on this computer first, for example with gh auth login.",
    "chat.refusedTool.choose": "Another service can be chosen in the options of {tool}.",
    "chat.refusedTool.mcpCommand": "Check its command in the MCP settings.",
    "chat.refusedTool.mcpStarting":
      "Its first start may still be downloading it. Try again in a moment, or give it more seconds in the MCP settings.",
    "chat.refusedTool.mcpAddress": "Check that it runs, and its address in the MCP settings.",
    "chat.refusedTool.mcpSignIn": "Give it a valid token in the MCP settings.",
    "chat.refusedTool.reason": "The reason: {said}",
    "chat.refusedTool.askHost": "Only whoever runs this KT can change that.",
    "chat.refusedTool.openMcp": "Open the MCP settings",
  },
  "zh-TW": {
    "chat.refusedTool.no_key": "到設定裡輸入。",
    "chat.refusedTool.key": "到設定裡重新輸入。",
    "chat.refusedTool.no_sign_in": "到設定裡登入。",
    "chat.refusedTool.sign_in": "到設定裡重新登入。",
    "chat.refusedTool.credit": "到那裡儲值。",
    "chat.refusedTool.limit": "之後會恢復，你也可以在帳號裡提高上限。",
    "chat.refusedTool.wait": "過一會兒再試。",
    "chat.refusedTool.unreached":
      "檢查這台電腦的網路。如果這裡的網路要經過 proxy，把 HTTPS_PROXY 設成 proxy 的位址，再重新啟動 KT。",
    "chat.refusedTool.untrusted":
      "這個網路可能把憑證換成了自己的。向管理網路的人要憑證檔案，加到系統的憑證裡，或把 SSL_CERT_FILE 設成它的路徑，再重新啟動 KT。",
    "chat.refusedTool.proxy": "檢查 proxy 的位址，或請管網路的人放行這個連線。",
    "chat.refusedTool.proxy_sign_in":
      "把它們寫進 proxy 的位址：HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT，再重新啟動 KT。",
    "chat.refusedTool.not_allowed": "它改為顯示自己的頁面。請管理網路的人放行這個位址。",
    "chat.refusedTool.model": "換一個模型。",
    "chat.refusedTool.content": "換一個要求。",
    "chat.refusedTool.size": "一次少給一點。",
    "chat.refusedTool.gone": "檢查網址。",
    "chat.refusedTool.blocked": "自己打開頁面，把重要的部分貼到這裡。",
    "chat.refusedTool.repository":
      "檢查網址。私人的要先在這台電腦上登入 Git，例如用 gh auth login。",
    "chat.refusedTool.choose": "也可以在 {tool} 的選項裡換一個服務。",
    "chat.refusedTool.mcpCommand": "到 MCP 設定檢查它的指令。",
    "chat.refusedTool.mcpStarting":
      "第一次啟動時可能還在下載。過一會兒再試，或到 MCP 設定給它更多秒數。",
    "chat.refusedTool.mcpAddress": "確認它正在執行，並到 MCP 設定檢查它的網址。",
    "chat.refusedTool.mcpSignIn": "到 MCP 設定填一個有效的 token。",
    "chat.refusedTool.reason": "原因：{said}",
    "chat.refusedTool.askHost": "這只有管理這個 KT 的人能改。",
    "chat.refusedTool.openMcp": "開啟 MCP 設定",
  },
  "zh-CN": {
    "chat.refusedTool.no_key": "到设置里输入。",
    "chat.refusedTool.key": "到设置里重新输入。",
    "chat.refusedTool.no_sign_in": "到设置里登录。",
    "chat.refusedTool.sign_in": "到设置里重新登录。",
    "chat.refusedTool.credit": "到那里充值。",
    "chat.refusedTool.limit": "之后会恢复，你也可以在账号里提高上限。",
    "chat.refusedTool.wait": "过一会儿再试。",
    "chat.refusedTool.unreached":
      "请检查这台电脑的网络连接。如果当前网络需要走网络代理，请将 HTTPS_PROXY 设为代理地址后重启 KT。",
    "chat.refusedTool.untrusted":
      "这个网络可能把证书换成了自己的。向管理网络的人要证书文件，加到系统的证书里，或把 SSL_CERT_FILE 设成它的路径，再重新启动 KT。",
    "chat.refusedTool.proxy": "请检查代理地址与端口是否正确，或联系网络管理员放行该连接。",
    "chat.refusedTool.proxy_sign_in":
      "请将账号密码直接写进代理地址：HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT，然后重启 KT。",
    "chat.refusedTool.not_allowed": "它改为显示自己的页面。请管理网络的人放行这个地址。",
    "chat.refusedTool.model": "换一个模型。",
    "chat.refusedTool.content": "换一个要求。",
    "chat.refusedTool.size": "一次少给一点。",
    "chat.refusedTool.gone": "检查网址。",
    "chat.refusedTool.blocked": "请自行打开该网页，将需要的内容粘贴到这里。",
    "chat.refusedTool.repository":
      "检查地址。私有的要先在这台电脑上登录 Git，例如用 gh auth login。",
    "chat.refusedTool.choose": "也可以在 {tool} 的选项里换一个服务。",
    "chat.refusedTool.mcpCommand": "到 MCP 设置检查它的命令。",
    "chat.refusedTool.mcpStarting":
      "首次启动可能还在下载依赖。请稍后再试，或在 MCP 设置里调大连接超时时间。",
    "chat.refusedTool.mcpAddress": "确认它正在运行，并到 MCP 设置检查它的地址。",
    "chat.refusedTool.mcpSignIn": "到 MCP 设置填入有效的 Token。",
    "chat.refusedTool.reason": "原因：{said}",
    "chat.refusedTool.askHost": "这只有管理这个 KT 的人能改。",
    "chat.refusedTool.openMcp": "打开 MCP 设置",
  },
  ja: {
    "chat.refusedTool.no_key": "設定で入力してください。",
    "chat.refusedTool.key": "設定でもう一度入力してください。",
    "chat.refusedTool.no_sign_in": "設定でログインしてください。",
    "chat.refusedTool.sign_in": "設定でもう一度ログインしてください。",
    "chat.refusedTool.credit": "そこで支払ってください。",
    "chat.refusedTool.limit": "時間がたつとまた使えます。アカウントで上限を上げることもできます。",
    "chat.refusedTool.wait": "少し待ってからもう一度試してください。",
    "chat.refusedTool.unreached":
      "このコンピューターの接続を確かめてください。プロキシが必要なネットワークなら、HTTPS_PROXY にそのアドレスを設定し、KT を起動し直してください。",
    "chat.refusedTool.untrusted":
      "ネットワークが証明書を独自のものに置き換えているのかもしれません。管理者に証明書ファイルをもらい、システムの証明書に加えるか SSL_CERT_FILE にそのパスを設定して、KT を起動し直してください。",
    "chat.refusedTool.proxy":
      "プロキシのアドレスを確かめるか、ネットワークの管理者に接続の許可を頼んでください。",
    "chat.refusedTool.proxy_sign_in":
      "プロキシのアドレスに入れて (HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT)、KT を起動し直してください。",
    "chat.refusedTool.not_allowed":
      "代わりに独自のページを返しています。ネットワークの管理者に、このアドレスの許可を頼んでください。",
    "chat.refusedTool.model": "別のモデルを選んでください。",
    "chat.refusedTool.content": "別の内容を頼んでください。",
    "chat.refusedTool.size": "一度に渡す量を減らしてください。",
    "chat.refusedTool.gone": "アドレスを確かめてください。",
    "chat.refusedTool.blocked": "ページを自分で開いて、必要な部分をここに貼ってください。",
    "chat.refusedTool.repository":
      "アドレスを確かめてください。非公開のリポジトリなら、先にこのコンピューターで Git へのログインが必要です（例：gh auth login）。",
    "chat.refusedTool.choose": "{tool} のオプションで別のサービスも選べます。",
    "chat.refusedTool.mcpCommand": "MCP の設定でコマンドを確かめてください。",
    "chat.refusedTool.mcpStarting":
      "初回の起動ではまだダウンロード中かもしれません。少し待ってもう一度試すか、MCP 設定で秒数を増やしてください。",
    "chat.refusedTool.mcpAddress": "動いていることと、MCP の設定にあるアドレスを確かめてください。",
    "chat.refusedTool.mcpSignIn": "MCP の設定で有効なトークンを入力してください。",
    "chat.refusedTool.reason": "原因：{said}",
    "chat.refusedTool.askHost": "これを変えられるのは、この KT の管理者だけです。",
    "chat.refusedTool.openMcp": "MCP の設定を開く",
  },
  ko: {
    "chat.refusedTool.no_key": "설정에서 입력하세요.",
    "chat.refusedTool.key": "설정에서 다시 입력하세요.",
    "chat.refusedTool.no_sign_in": "설정에서 로그인하세요.",
    "chat.refusedTool.sign_in": "설정에서 다시 로그인하세요.",
    "chat.refusedTool.credit": "그곳에서 결제하세요.",
    "chat.refusedTool.limit": "시간이 지나면 다시 쓸 수 있고, 계정에서 한도를 올릴 수도 있습니다.",
    "chat.refusedTool.wait": "잠시 뒤에 다시 해 보세요.",
    "chat.refusedTool.unreached":
      "이 컴퓨터의 인터넷 연결을 확인하세요. 프록시가 필요한 네트워크라면 HTTPS_PROXY에 프록시 주소를 설정하고 KT를 다시 시작하세요.",
    "chat.refusedTool.untrusted":
      "네트워크가 인증서를 자체 인증서로 바꾸었을 수 있습니다. 관리자에게 인증서 파일을 받아 시스템 인증서에 추가하거나 SSL_CERT_FILE에 그 경로를 설정하고 KT를 다시 시작하세요.",
    "chat.refusedTool.proxy":
      "프록시 주소를 확인하거나 네트워크 관리자에게 연결을 허용해 달라고 하세요.",
    "chat.refusedTool.proxy_sign_in":
      "프록시 주소에 넣고(HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT) KT를 다시 시작하세요.",
    "chat.refusedTool.not_allowed":
      "대신 자체 페이지를 보여 줍니다. 네트워크 관리자에게 이 주소를 허용해 달라고 하세요.",
    "chat.refusedTool.model": "다른 모델을 고르세요.",
    "chat.refusedTool.content": "다른 내용을 부탁하세요.",
    "chat.refusedTool.size": "한 번에 주는 양을 줄이세요.",
    "chat.refusedTool.gone": "주소를 확인하세요.",
    "chat.refusedTool.blocked": "페이지를 직접 열어 필요한 부분을 여기에 붙여 넣으세요.",
    "chat.refusedTool.repository":
      "주소를 확인하세요. 비공개라면 먼저 이 컴퓨터에서 Git에 로그인하세요. 예: gh auth login",
    "chat.refusedTool.choose": "{tool}의 옵션에서 다른 서비스를 고를 수도 있습니다.",
    "chat.refusedTool.mcpCommand": "MCP 설정에서 명령을 확인하세요.",
    "chat.refusedTool.mcpStarting":
      "처음 시작할 때는 아직 내려받는 중일 수 있습니다. 잠시 뒤 다시 시도하거나 MCP 설정에서 시간을 늘리세요.",
    "chat.refusedTool.mcpAddress": "실행 중인지, MCP 설정의 주소가 맞는지 확인하세요.",
    "chat.refusedTool.mcpSignIn": "MCP 설정에 올바른 토큰을 넣으세요.",
    "chat.refusedTool.reason": "이유: {said}",
    "chat.refusedTool.askHost": "이것은 이 KT를 운영하는 사람만 바꿀 수 있습니다.",
    "chat.refusedTool.openMcp": "MCP 설정 열기",
  },
  de: {
    "chat.refusedTool.no_key": "Gib einen in den Einstellungen ein.",
    "chat.refusedTool.key": "Gib ihn in den Einstellungen neu ein.",
    "chat.refusedTool.no_sign_in": "Melde dich in den Einstellungen an.",
    "chat.refusedTool.sign_in": "Melde dich in den Einstellungen neu an.",
    "chat.refusedTool.credit": "Lade es dort auf.",
    "chat.refusedTool.limit": "Es kommt später wieder, oder du erhöhst es in deinem Konto.",
    "chat.refusedTool.wait": "Versuche es etwas später noch einmal.",
    "chat.refusedTool.unreached":
      "Prüfe die Verbindung dieses Computers. Braucht sein Netz einen Proxy, setze HTTPS_PROXY auf dessen Adresse und starte KT neu.",
    "chat.refusedTool.untrusted":
      "Vielleicht ersetzt das Netz das Zertifikat durch ein eigenes. Lass dir von der Verwaltung die Zertifikatsdatei geben, füge sie den Zertifikaten des Systems hinzu oder setze SSL_CERT_FILE auf ihren Pfad, und starte KT neu.",
    "chat.refusedTool.proxy":
      "Prüfe die Adresse des Proxys, oder bitte die Verwaltung des Netzes, die Verbindung zu erlauben.",
    "chat.refusedTool.proxy_sign_in":
      "Schreibe sie in seine Adresse, HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT, und starte KT neu.",
    "chat.refusedTool.not_allowed":
      "Es zeigt stattdessen eine eigene Seite. Bitte die Verwaltung des Netzes, die Adresse zu erlauben.",
    "chat.refusedTool.model": "Wähle ein anderes Modell.",
    "chat.refusedTool.content": "Bitte um etwas anderes.",
    "chat.refusedTool.size": "Gib ihm weniger auf einmal.",
    "chat.refusedTool.gone": "Prüfe die Adresse.",
    "chat.refusedTool.blocked": "Öffne die Seite selbst und füge hier ein, was wichtig ist.",
    "chat.refusedTool.repository":
      "Prüfe die Adresse. Bei einem privaten Repository melde dich zuerst auf diesem Computer bei Git an, zum Beispiel mit gh auth login.",
    "chat.refusedTool.choose": "In den Optionen von {tool} lässt sich ein anderer Dienst wählen.",
    "chat.refusedTool.mcpCommand": "Prüfe den Befehl in den MCP-Einstellungen.",
    "chat.refusedTool.mcpStarting":
      "Beim ersten Start wird er vielleicht noch heruntergeladen. Versuche es gleich noch einmal oder gib ihm in den MCP-Einstellungen mehr Sekunden.",
    "chat.refusedTool.mcpAddress":
      "Prüfe, ob er läuft, und seine Adresse in den MCP-Einstellungen.",
    "chat.refusedTool.mcpSignIn": "Gib ihm in den MCP-Einstellungen ein gültiges Token.",
    "chat.refusedTool.reason": "Der Grund: {said}",
    "chat.refusedTool.askHost": "Das kann nur ändern, wer dieses KT betreibt.",
    "chat.refusedTool.openMcp": "MCP-Einstellungen öffnen",
  },
}
