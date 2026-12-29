"""The sentences of the launcher, in the language of the system.

The English sentence is the key; its translations follow the order of ``TRANSLATED``.
"""

from kohakuterrarium.launcher.trouble.language import TRANSLATED, system_language

NO_RELEASE = (
    "KohakuTerrarium cannot run as it is installed here. Install it again from {site}. "
    "Sessions, settings and packages stay."
)
PACKAGE_BROKEN = (
    "KohakuTerrarium cannot start as it is installed. Repair it with: {command}"
)
PACKAGE_BROKEN_THERE = "KohakuTerrarium cannot start as it is installed. {how}"
# Of a package manager whose command KT does not know: with its name, and without.
UPDATE_THERE = "KT is managed by {manager}, which also updates it."
UPDATE_ELSEWHERE = (
    "KT is managed by an external package manager, which also updates it."
)
REPAIR_THERE = (
    "KT is managed by {manager}. To repair it, install the package {package} again "
    "there."
)
REPAIR_ELSEWHERE = (
    "KT is managed by an external package manager. To repair it, install the package "
    "{package} again there."
)
REMOVE_THERE = "KT is managed by {manager}. Remove the package {package} there."
REMOVE_ELSEWHERE = (
    "KT is managed by an external package manager. Remove the package {package} "
    "there."
)
NO_DOWNLOAD = (
    "KohakuTerrarium could not be downloaded. Check the internet connection, then try "
    "again."
)
PROXY_SIGN_IN = (
    "KohakuTerrarium could not be downloaded: the proxy of this network wants a name "
    "and a password. Put them into its address, "
    "HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT, then try again."
)
PROXY_REFUSED = (
    "KohakuTerrarium could not be downloaded: the proxy of this network does not let "
    "it through. Check HTTPS_PROXY, or ask whoever runs the network to allow "
    "github.com."
)
NOT_ALLOWED = (
    "KohakuTerrarium could not be downloaded: this network shows a page of its own "
    "instead. Ask whoever runs it to allow github.com and githubusercontent.com."
)
NOT_TRUSTED = (
    "KohakuTerrarium could not be downloaded: this network uses a certificate of its "
    "own that this computer does not know. Ask for its file and add it to the "
    "certificates of the system, or set SSL_CERT_FILE to it, then try again."
)
NO_LIST = (
    "The list of versions of KohakuTerrarium cannot be read. Nothing was changed. Try "
    "again later."
)
NOT_OFFERED = (
    "The list of versions of KohakuTerrarium has none that fits this computer and its "
    "settings. Nothing was changed. Try again later."
)
DISK_FULL = (
    "The disk is full. KohakuTerrarium needs more room in {folder}. Free some space, "
    "then try again."
)
NOT_WRITABLE = (
    "KohakuTerrarium may not write to {folder}. Give your account the right to write "
    "there, then try again."
)
HELD = (
    "Another program has files of KohakuTerrarium open: a KT that still runs, or a virus "
    "scanner. Close KT, end its server with kt serve stop, then try again."
)
BUSY = (
    "KohakuTerrarium is already being started or updated. Wait until that is done, then "
    "try again."
)
ONLY_MANAGER = "KohakuTerrarium was installed by {manager}. Use: {command}"
CHECKING = "Looking for a newer KohakuTerrarium"
DOWNLOADING = "Downloading KohakuTerrarium {version}: {size}"
UNPACKING = "Unpacking version {version}, only this once; the next start takes seconds."
TRYING = "Trying it out"
INSTALLED = "KohakuTerrarium {version} is installed"
FIRST_START = "Starting. The first time takes a little longer."
START_WITH = "Start KT with {kt} in the terminal, or with {serve} for the browser."
OPEN_ANOTHER = "If kt is not found, open a new terminal."
PATH_ADDED = (
    "{file} now puts {folder} on your PATH (KT_NO_MODIFY_PATH=1 leaves it alone)."
)
THIS_TERMINAL = "New terminals find the command kt. For this one, type:"
PATH_LINE = "To type just kt, add this line to {file}:"
PATH_FOLDER = "To type just kt, add {folder} to your PATH."
KEEP_SETTINGS = "KT needs these settings of this terminal in new ones too: {names}"
KEEP_LINES = "Put their export lines into {file}."

WORDS: dict[str, tuple[str, ...]] = {
    NO_RELEASE: (
        "這裡安裝的 KohakuTerrarium 無法執行。請從 {site} 重新安裝；紀錄、設定和套件都會保留。",
        "当前安装的 KohakuTerrarium 无法运行。请从 {site} 重新安装；对话记录、设置和扩展包都会保留。",
        "ここに入っている KohakuTerrarium は起動できません。{site} から"
        "入れ直してください。セッション、設定、パッケージは残ります。",
        "여기에 설치된 KohakuTerrarium을 실행할 수 없습니다. {site}에서 다시 "
        "설치하세요. 세션, 설정, 패키지는 그대로 남습니다.",
        "KohakuTerrarium läuft so, wie es hier installiert ist, nicht. Installiere es "
        "neu von {site}. Sitzungen, Einstellungen und Pakete bleiben erhalten.",
    ),
    PACKAGE_BROKEN: (
        "安裝的 KohakuTerrarium 無法啟動。請用這個指令修復：{command}",
        "安装的 KohakuTerrarium 无法启动。请用这个命令修复：{command}",
        "インストールされている KohakuTerrarium を起動できません。次のコマンドで修復して"
        "ください: {command}",
        "설치된 KohakuTerrarium을 시작할 수 없습니다. 다음 명령으로 복구하세요: {command}",
        "KohakuTerrarium startet so, wie es installiert ist, nicht. Repariere es mit: "
        "{command}",
    ),
    PACKAGE_BROKEN_THERE: (
        "安裝的 KohakuTerrarium 無法啟動。{how}",
        "这里安装的 KohakuTerrarium 无法启动。{how}",
        "インストールされている KohakuTerrarium を起動できません。{how}",
        "설치된 KohakuTerrarium을 시작할 수 없습니다. {how}",
        "KohakuTerrarium startet so, wie es installiert ist, nicht. {how}",
    ),
    UPDATE_THERE: (
        "KT 是用 {manager} 安裝的，請用它更新。",
        "KT 由 {manager} 管理，请用它更新。",
        "KT は {manager} で管理されています。更新も {manager} で行ってください。",
        "KT는 {manager}(으)로 관리됩니다. 업데이트도 {manager}(으)로 하세요.",
        "KT wird von {manager} verwaltet und auch damit aktualisiert.",
    ),
    UPDATE_ELSEWHERE: (
        "KT 是用外部的套件管理工具安裝的，請用那個工具更新。",
        "KT 由外部的包管理器管理，请用那个包管理器更新。",
        "KT は外部のパッケージマネージャーで管理されています。更新もそちらで行ってください。",
        "KT는 외부 패키지 관리자로 관리됩니다. 업데이트도 그 패키지 관리자로 하세요.",
        "KT wird von einem externen Paketmanager verwaltet und auch damit aktualisiert.",
    ),
    REPAIR_THERE: (
        "KT 是用 {manager} 安裝的。要修復，請用它重新安裝套件 {package}。",
        "KT 由 {manager} 管理。要修复，请用它重新安装包 {package}。",
        "KT は {manager} で管理されています。修復するには、{manager} でパッケージ "
        "{package} を入れ直してください。",
        "KT는 {manager}(으)로 관리됩니다. 복구하려면 {manager}(으)로 {package} 패키지를 "
        "다시 설치하세요.",
        "KT wird von {manager} verwaltet. Installiere zum Reparieren das Paket "
        "{package} damit neu.",
    ),
    REPAIR_ELSEWHERE: (
        "KT 是用外部的套件管理工具安裝的。要修復，請用那個工具重新安裝套件 {package}。",
        "KT 由外部的包管理器管理。要修复，请用那个包管理器重新安装包 {package}。",
        "KT は外部のパッケージマネージャーで管理されています。修復するには、そちらで"
        "パッケージ {package} を入れ直してください。",
        "KT는 외부 패키지 관리자로 관리됩니다. 복구하려면 그 패키지 관리자로 {package} "
        "패키지를 다시 설치하세요.",
        "KT wird von einem externen Paketmanager verwaltet. Installiere zum Reparieren "
        "das Paket {package} damit neu.",
    ),
    REMOVE_THERE: (
        "KT 是用 {manager} 安裝的。請用它移除套件 {package}。",
        "KT 由 {manager} 管理。请用它卸载包 {package}。",
        "KT は {manager} で管理されています。{manager} でパッケージ {package} を削除して"
        "ください。",
        "KT는 {manager}(으)로 관리됩니다. {manager}(으)로 {package} 패키지를 제거하세요.",
        "KT wird von {manager} verwaltet. Entferne das Paket {package} damit.",
    ),
    REMOVE_ELSEWHERE: (
        "KT 是用外部的套件管理工具安裝的。請用那個工具移除套件 {package}。",
        "KT 由外部的包管理器管理。请用那个包管理器卸载包 {package}。",
        "KT は外部のパッケージマネージャーで管理されています。そちらでパッケージ "
        "{package} を削除してください。",
        "KT는 외부 패키지 관리자로 관리됩니다. 그 패키지 관리자로 {package} 패키지를 "
        "제거하세요.",
        "KT wird von einem externen Paketmanager verwaltet. Entferne das Paket "
        "{package} damit.",
    ),
    NO_DOWNLOAD: (
        "無法下載 KohakuTerrarium。請檢查網路連線，然後再試一次。",
        "无法下载 KohakuTerrarium。请检查网络连接，然后再试一次。",
        "KohakuTerrarium をダウンロードできませんでした。インターネット接続を確認して、"
        "もう一度試してください。",
        "KohakuTerrarium을 다운로드하지 못했습니다. 인터넷 연결을 확인한 뒤 다시 시도하세요.",
        "KohakuTerrarium konnte nicht heruntergeladen werden. Prüfe die "
        "Internetverbindung und versuche es noch einmal.",
    ),
    PROXY_SIGN_IN: (
        "無法下載 KohakuTerrarium：這個網路的 proxy 需要帳號和密碼。請把它們寫進 proxy 的位址，HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT，然後再試一次。",
        "无法下载 KohakuTerrarium：这里的网络代理需要用户名和密码。请把它们写进网络代理的地址，"
        "HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT，然后再试一次。",
        "KohakuTerrarium をダウンロードできませんでした。このネットワークのプロキシは名前と"
        "パスワードを求めています。アドレスに入れて "
        "(HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT)、もう一度試してください。",
        "KohakuTerrarium을 다운로드하지 못했습니다. 이 네트워크의 프록시에 이름과 비밀번호가 "
        "필요합니다. 프록시 주소에 넣은 뒤(HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT) "
        "다시 시도하세요.",
        "KohakuTerrarium konnte nicht heruntergeladen werden: Der Proxy dieses Netzes "
        "verlangt Name und Passwort. Schreibe sie in seine Adresse, "
        "HTTPS_PROXY=http://NAME:PASSWORD@HOST:PORT, und versuche es noch einmal.",
    ),
    PROXY_REFUSED: (
        "無法下載 KohakuTerrarium：這個網路的 proxy 不放行。請檢查 HTTPS_PROXY，或請管理網路的人放行 github.com。",
        "无法下载 KohakuTerrarium：这里的网络代理不放行。请检查 HTTPS_PROXY，"
        "或请管理网络的人放行 github.com。",
        "KohakuTerrarium をダウンロードできませんでした。このネットワークのプロキシが通して"
        "くれません。HTTPS_PROXY を確かめるか、ネットワークの管理者に github.com の許可を"
        "頼んでください。",
        "KohakuTerrarium을 다운로드하지 못했습니다. 이 네트워크의 프록시가 막고 있습니다. "
        "HTTPS_PROXY를 확인하거나 네트워크 관리자에게 github.com을 허용해 달라고 하세요.",
        "KohakuTerrarium konnte nicht heruntergeladen werden: Der Proxy dieses Netzes "
        "lässt es nicht durch. Prüfe HTTPS_PROXY, oder bitte die Verwaltung des Netzes, "
        "github.com zu erlauben.",
    ),
    NOT_ALLOWED: (
        "無法下載 KohakuTerrarium：這個網路擋下了它，改為顯示自己的頁面。請管理網路的人放行 "
        "github.com 和 githubusercontent.com。",
        "无法下载 KohakuTerrarium：这个网络拦下了它，改为显示自己的页面。请管理网络的人放行 "
        "github.com 和 githubusercontent.com。",
        "KohakuTerrarium をダウンロードできませんでした。このネットワークが代わりに独自のページを"
        "返しています。管理者に github.com と githubusercontent.com の許可を頼んでください。",
        "KohakuTerrarium을 다운로드하지 못했습니다. 이 네트워크가 대신 자체 페이지를 보여 줍니다. "
        "네트워크 관리자에게 github.com과 githubusercontent.com을 허용해 달라고 하세요.",
        "KohakuTerrarium konnte nicht heruntergeladen werden: Dieses Netz zeigt "
        "stattdessen eine eigene Seite. Bitte die Verwaltung des Netzes, github.com und "
        "githubusercontent.com zu erlauben.",
    ),
    NOT_TRUSTED: (
        "無法下載 KohakuTerrarium：這個網路用自己的憑證，而這台電腦不認得它。請索取憑證檔案，"
        "加到系統的憑證裡，或把 SSL_CERT_FILE 設成它的路徑，然後再試一次。",
        "无法下载 KohakuTerrarium：这个网络用自己的证书，而这台电脑不认识它。请索取证书文件，"
        "加到系统的证书里，或把 SSL_CERT_FILE 设成它的路径，然后再试一次。",
        "KohakuTerrarium をダウンロードできませんでした。このネットワークは独自の証明書を使って"
        "いて、このコンピューターはそれを知りません。証明書ファイルをもらってシステムの証明書に"
        "加えるか、SSL_CERT_FILE に指定して、もう一度試してください。",
        "KohakuTerrarium을 다운로드하지 못했습니다. 이 네트워크는 자체 인증서를 쓰는데 이 "
        "컴퓨터가 알지 못합니다. 인증서 파일을 받아 시스템 인증서에 추가하거나 SSL_CERT_FILE에 "
        "지정한 뒤 다시 시도하세요.",
        "KohakuTerrarium konnte nicht heruntergeladen werden: Dieses Netz benutzt ein "
        "eigenes Zertifikat, das dieser Computer nicht kennt. Lass dir die Datei geben "
        "und füge sie den Zertifikaten des Systems hinzu, oder setze SSL_CERT_FILE "
        "darauf, und versuche es noch einmal.",
    ),
    NO_LIST: (
        "無法讀取 KohakuTerrarium 的版本清單。沒有更動任何東西，請稍後再試。",
        "无法读取 KohakuTerrarium 的版本列表。没有改动任何东西，请稍后再试。",
        "KohakuTerrarium のバージョン一覧を読み取れません。何も変更していません。"
        "しばらくしてからもう一度試してください。",
        "KohakuTerrarium의 버전 목록을 읽을 수 없습니다. 바뀐 것은 없습니다. 나중에 다시 "
        "시도하세요.",
        "Die Liste der Versionen von KohakuTerrarium ist nicht lesbar. Es wurde nichts "
        "geändert. Versuche es später noch einmal.",
    ),
    NOT_OFFERED: (
        "KohakuTerrarium 的版本清單裡沒有適合這台電腦和目前設定的版本。沒有更動任何東西，"
        "請稍後再試。",
        "KohakuTerrarium 的版本列表里没有适合这台电脑和当前设置的版本。没有改动任何东西，"
        "请稍后再试。",
        "KohakuTerrarium のバージョン一覧に、このコンピューターと設定に合うものがありません。"
        "何も変更していません。しばらくしてからもう一度試してください。",
        "KohakuTerrarium의 버전 목록에 이 컴퓨터와 설정에 맞는 버전이 없습니다. 바뀐 것은 "
        "없습니다. 나중에 다시 시도하세요.",
        "Die Liste der Versionen von KohakuTerrarium enthält keine, die zu diesem "
        "Computer und seinen Einstellungen passt. Es wurde nichts geändert. Versuche es "
        "später noch einmal.",
    ),
    DISK_FULL: (
        "磁碟已滿。KohakuTerrarium 在 {folder} 需要更多空間；請先清出一些空間，再試一次。",
        "磁盘已满。KohakuTerrarium 在 {folder} 需要更多空间；请先腾出一些空间，再试一次。",
        "ディスクがいっぱいです。KohakuTerrarium は {folder} にもっと空きが必要です。"
        "空きを作ってから、もう一度試してください。",
        "디스크가 가득 찼습니다. KohakuTerrarium은 {folder}에 공간이 더 필요합니다. "
        "공간을 비운 뒤 다시 시도하세요.",
        "Die Festplatte ist voll. KohakuTerrarium braucht mehr Platz in {folder}. "
        "Schaffe Platz und versuche es noch einmal.",
    ),
    NOT_WRITABLE: (
        "KohakuTerrarium 無法寫入 {folder}。請讓你的帳號可以寫入這個資料夾，再試一次。",
        "KohakuTerrarium 无法写入 {folder}。请让你的账号可以写入这个文件夹，再试一次。",
        "KohakuTerrarium は {folder} に書き込めません。お使いのアカウントで書き込めるように"
        "してから、もう一度試してください。",
        "KohakuTerrarium이 {folder}에 쓸 수 없습니다. 사용 중인 계정에 쓰기 권한을 준 뒤 "
        "다시 시도하세요.",
        "KohakuTerrarium darf nicht in {folder} schreiben. Gib deinem Konto dort das "
        "Recht zum Schreiben und versuche es noch einmal.",
    ),
    HELD: (
        "有別的程式開著 KohakuTerrarium 的檔案：可能是還在跑的 KT，或是防毒軟體。請關掉 KT，用 "
        "kt serve stop 結束它的伺服器，再試一次。",
        "有别的程序正开着 KohakuTerrarium 的文件：可能是还在运行的 KT，或者是杀毒软件。请关掉 KT，用 "
        "kt serve stop 结束它的服务器，再试一次。",
        "別のプログラムが KohakuTerrarium のファイルを開いています。動いている KT か、ウイルス"
        "対策ソフトです。KT を閉じ、kt serve stop でサーバーを終わらせてから、もう一度試して"
        "ください。",
        "다른 프로그램이 KohakuTerrarium 파일을 열고 있습니다. 아직 실행 중인 KT이거나 백신 "
        "프로그램입니다. KT를 닫고 kt serve stop으로 서버를 끝낸 뒤 다시 시도하세요.",
        "Ein anderes Programm hat Dateien von KohakuTerrarium geöffnet: ein KT, das noch "
        "läuft, oder ein Virenscanner. Schließe KT, beende seinen Server mit kt serve stop "
        "und versuche es noch einmal.",
    ),
    BUSY: (
        "KohakuTerrarium 已經在啟動或更新。請等它完成，再試一次。",
        "KohakuTerrarium 已经在启动或更新。请等它完成，再试一次。",
        "KohakuTerrarium はすでに起動中か更新中です。終わるまで待ってから、もう一度試して"
        "ください。",
        "KohakuTerrarium이 이미 시작 중이거나 업데이트 중입니다. 끝날 때까지 기다린 뒤 "
        "다시 시도하세요.",
        "KohakuTerrarium wird gerade schon gestartet oder aktualisiert. Warte, bis das "
        "fertig ist, und versuche es noch einmal.",
    ),
    ONLY_MANAGER: (
        "KohakuTerrarium 是用 {manager} 安裝的。請使用：{command}",
        "KohakuTerrarium 是用 {manager} 安装的。请使用：{command}",
        "KohakuTerrarium は {manager} でインストールされています。次を使ってください: "
        "{command}",
        "KohakuTerrarium은 {manager}(으)로 설치되었습니다. 다음을 사용하세요: {command}",
        "KohakuTerrarium wurde mit {manager} installiert. Benutze: {command}",
    ),
    CHECKING: (
        "正在看有沒有新版的 KohakuTerrarium",
        "正在看有没有新版的 KohakuTerrarium",
        "KohakuTerrarium の新しい版を探しています",
        "KohakuTerrarium 새 버전을 찾는 중",
        "Suche nach einem neueren KohakuTerrarium",
    ),
    DOWNLOADING: (
        "正在下載 KohakuTerrarium {version}：{size}",
        "正在下载 KohakuTerrarium {version}：{size}",
        "KohakuTerrarium {version} をダウンロードしています: {size}",
        "KohakuTerrarium {version} 다운로드 중: {size}",
        "KohakuTerrarium {version} wird heruntergeladen: {size}",
    ),
    UNPACKING: (
        "正在解開 {version} 版，只需要這一次，下次幾秒就能啟動。",
        "正在解压 {version} 版，只需要这一次，下次几秒就能启动。",
        "バージョン {version} を展開しています。この一度だけで、次は数秒で起動します。",
        "버전 {version}의 압축을 푸는 중입니다. 이번 한 번뿐이며 다음에는 몇 초 만에 "
        "시작합니다.",
        "Version {version} wird entpackt, nur dieses eine Mal; der nächste Start dauert "
        "Sekunden.",
    ),
    TRYING: (
        "正在試用",
        "正在试用",
        "動作を確認しています",
        "동작을 확인하는 중",
        "Wird ausprobiert",
    ),
    INSTALLED: (
        "KohakuTerrarium {version} 已安裝",
        "KohakuTerrarium {version} 已安装",
        "KohakuTerrarium {version} をインストールしました",
        "KohakuTerrarium {version} 설치 완료",
        "KohakuTerrarium {version} ist installiert",
    ),
    FIRST_START: (
        "正在啟動，第一次會久一點。",
        "正在启动，第一次会久一点。",
        "起動しています。初回は少し時間がかかります。",
        "시작하는 중입니다. 처음에는 조금 더 걸립니다.",
        "Wird gestartet. Beim ersten Mal dauert es etwas länger.",
    ),
    START_WITH: (
        "在終端機使用 KT：{kt}。在瀏覽器使用：{serve}。",
        "在终端里使用 KT：{kt}。在浏览器里使用：{serve}。",
        "ターミナルで使うには {kt}、ブラウザーで使うには {serve} を実行します。",
        "터미널에서 쓰려면 {kt}, 브라우저에서 쓰려면 {serve} 명령을 실행하세요.",
        "KT im Terminal: {kt}. Im Browser: {serve}.",
    ),
    OPEN_ANOTHER: (
        "如果找不到 kt 指令，請開一個新的終端機。",
        "如果找不到 kt 命令，请新开一个终端。",
        "kt が見つからないときは、新しいターミナルを開いてください。",
        "kt 명령을 찾을 수 없으면 새 터미널을 여세요.",
        "Wird kt nicht gefunden, öffne ein neues Terminal.",
    ),
    PATH_ADDED: (
        "已在 {file} 裡把 {folder} 加進 PATH（設定 KT_NO_MODIFY_PATH=1 就不會改它）。",
        "已在 {file} 里把 {folder} 加入 PATH（设置 KT_NO_MODIFY_PATH=1 就不会改动它）。",
        "{file} で {folder} を PATH に加えました（KT_NO_MODIFY_PATH=1 なら変更しません）。",
        "{file}에서 {folder}을(를) PATH에 추가했습니다(KT_NO_MODIFY_PATH=1이면 바꾸지 "
        "않습니다).",
        "{file} nimmt {folder} jetzt in den PATH auf (mit KT_NO_MODIFY_PATH=1 bleibt "
        "die Datei, wie sie ist).",
    ),
    THIS_TERMINAL: (
        "新開的終端機就有 kt 指令。要在這個終端機使用，請輸入：",
        "新开的终端就能用 kt 命令。要在这个终端里使用，请输入：",
        "新しいターミナルでは kt コマンドが使えます。このターミナルで使うには、次を入力して"
        "ください:",
        "새 터미널에서는 kt 명령을 쓸 수 있습니다. 이 터미널에서 쓰려면 다음을 입력하세요:",
        "Neue Terminals finden den Befehl kt. Für dieses hier gib ein:",
    ),
    PATH_LINE: (
        "想直接輸入 kt 就能用，請把這一行加進 {file}：",
        "想直接输入 kt 就能用，请把这一行加到 {file}：",
        "kt とだけ入力して使うには、次の行を {file} に加えてください:",
        "kt만 입력해서 쓰려면 다음 줄을 {file}에 추가하세요:",
        "Damit kt allein genügt, füge diese Zeile in {file} ein:",
    ),
    PATH_FOLDER: (
        "想直接輸入 kt 就能用，請把 {folder} 加進 PATH。",
        "想直接输入 kt 就能用，请把 {folder} 加入 PATH。",
        "kt とだけ入力して使うには、{folder} を PATH に加えてください。",
        "kt만 입력해서 쓰려면 {folder}을(를) PATH에 추가하세요.",
        "Damit kt allein genügt, nimm {folder} in deinen PATH auf.",
    ),
    KEEP_SETTINGS: (
        "KT 需要這個終端機裡的這些設定，新開的終端機也要有：{names}",
        "新开的终端也需要当前终端里的这些设置，KT 才能使用：{names}",
        "KT は、このターミナルの次の設定を新しいターミナルでも必要とします: {names}",
        "KT는 새 터미널에서도 이 터미널의 다음 설정이 필요합니다: {names}",
        "KT braucht diese Einstellungen dieses Terminals auch in neuen: {names}",
    ),
    KEEP_LINES: (
        "請把它們的 export 那幾行寫進 {file}。",
        "请把它们的 export 那几行写进 {file}。",
        "その export の行を {file} に書いてください。",
        "해당 export 줄을 {file}에 넣으세요.",
        "Schreibe ihre export-Zeilen in {file}.",
    ),
}


def say(sentence: str, /, **values: str) -> str:
    """``sentence`` in the language of the system, filled in with ``values``."""
    language = system_language()
    if language in TRANSLATED:
        sentence = WORDS[sentence][TRANSLATED.index(language)]
    return sentence.format(**values)


__all__ = ["WORDS", "say"]
