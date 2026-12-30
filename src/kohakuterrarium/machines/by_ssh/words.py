"""What is said of a server that becomes a machine, in the languages of the terminal; the
page has words of its own (``locales/machines/bySsh.js``).

The translations are in the order of the other tables: zh-TW, zh-CN, ja, ko, de.
"""

# By the code of a ServerError.
REASONS = {
    "already": "This server is a machine here already: {name}",
    "disk_full": "There is not enough room at the server: {folder} has {free} MB free, KT "
    "needs {needed} MB. Make room there, or add the server again with another folder",
    "kept_elsewhere": "Another KohakuTerrarium with the same settings folder keeps the "
    "servers. Add this one there, or end that KohakuTerrarium",
    "no_build": "There is no {what} for this kind of computer ({machine})",
    "no_internet": "The server has no way to the Python libraries, and this computer could "
    "not fetch them for it either",
    "no_internet_here": "This computer could not fetch the Python that KT brings to the server",
    "not_installed": "KT could not be installed at the server",
    "not_packed": "This KohakuTerrarium cannot send itself to a server: {why}",
    "not_ssh": "Write user@server, or a name of your SSH config",
    "not_started": "KT is at the server, but it does not start there",
    "not_written": "KT may not write into its folder at the server",
    "on_other_node": "This machine works at {node}, another computer behind the same login, "
    "and KT does not get there",
    "failed": "Something went wrong at the server",
}
# By the name of a step.
STEPS = {
    "reach": "Logging in",
    "node": "Going on to {node}, where this machine works",
    "move": "Moving this machine away from {node}",
    "look": "Looking for a KT there",
    "python": "Preparing KT, which takes about {needs} MB there",
    "send": "Sending KT: {done} of {whole} MB. It takes about {needs} MB there",
    "unpack": "Unpacking",
    "libraries": "Getting the libraries {library}",
    "fetch": "The server does not get to the libraries. This computer fetches them",
    "put": "Putting everything in its place",
    "start": "Starting KT there",
}

WORDS = {
    REASONS["already"]: (
        "這台伺服器已經是這裡的電腦：{name}",
        "这台服务器已经是这里的机器：{name}",
        "このサーバーはすでにここのマシンです：{name}",
        "이 서버는 이미 여기의 컴퓨터입니다: {name}",
        "Dieser Server ist hier schon eine Maschine: {name}",
    ),
    REASONS["disk_full"]: (
        "伺服器的空間不夠：{folder} 只剩 {free} MB，KT 需要 {needed} MB。請在那裡清出空間，或指定別的資料夾再加入一次",
        "服务器空间不够：{folder} 只剩 {free} MB，KT 需要 {needed} MB。请在那里腾出空间，或指定别的文件夹再添加一次",
        "サーバーの空きが足りません：{folder} の空きは {free} MB、KT には {needed} MB 必要です。空きを作るか、別のフォルダーでもう一度追加してください",
        "서버에 공간이 부족합니다: {folder}에 {free} MB가 남아 있고 KT는 {needed} MB가 필요합니다. 공간을 비우거나 다른 폴더로 다시 추가하세요",
        "Auf dem Server ist zu wenig Platz: {folder} hat {free} MB frei, KT braucht {needed} MB. Schaffe dort Platz oder füge den Server mit einem anderen Ordner noch einmal hinzu",
    ),
    REASONS["kept_elsewhere"]: (
        "另一個使用同一個設定資料夾的 KohakuTerrarium 正在管理這些伺服器。請在那邊加入，或先結束它",
        "另一个使用同一个配置文件夹的 KohakuTerrarium 正在管理这些服务器。请在那边添加，或先结束它",
        "同じ設定フォルダーを使う別の KohakuTerrarium がサーバーを受け持っています。そちらで追加するか、それを終了してください",
        "같은 설정 폴더를 쓰는 다른 KohakuTerrarium이 서버를 맡고 있습니다. 그쪽에서 추가하거나 그것을 종료하세요",
        "Ein anderes KohakuTerrarium mit demselben Einstellungsordner kümmert sich um die Server. Füge ihn dort hinzu oder beende jenes",
    ),
    REASONS["no_build"]: (
        "{what} 沒有給這種電腦（{machine}）的版本",
        "{what} 没有适用于这种电脑（{machine}）的版本",
        "この種類のコンピューター（{machine}）用の {what} がありません",
        "이 종류의 컴퓨터({machine})용 {what}이(가) 없습니다",
        "Für diese Art Computer ({machine}) gibt es kein {what}",
    ),
    REASONS["no_internet"]: (
        "伺服器連不到 Python 函式庫的下載點，這台電腦也沒能替它下載",
        "服务器连不上 Python 库的下载源，这台电脑也没能替它下载",
        "サーバーは Python ライブラリの取得先につながらず、このコンピューターも代わりに取得できませんでした",
        "서버가 Python 라이브러리를 받을 곳에 연결하지 못하고, 이 컴퓨터도 대신 받지 못했습니다",
        "Der Server kommt nicht an die Python-Bibliotheken, und dieser Computer konnte sie auch nicht für ihn holen",
    ),
    REASONS["no_internet_here"]: (
        "這台電腦沒能下載要帶到伺服器的 Python",
        "这台电脑没能下载要带到服务器的 Python",
        "サーバーに届ける Python をこのコンピューターで取得できませんでした",
        "서버로 가져갈 Python을 이 컴퓨터에서 받지 못했습니다",
        "Dieser Computer konnte das Python nicht holen, das KT zum Server bringt",
    ),
    REASONS["not_installed"]: (
        "KT 沒能裝到伺服器上",
        "KT 没能装到服务器上",
        "サーバーに KT をインストールできませんでした",
        "서버에 KT를 설치하지 못했습니다",
        "KT ließ sich auf dem Server nicht installieren",
    ),
    REASONS["not_packed"]: (
        "這個 KohakuTerrarium 沒辦法把自己送到伺服器：{why}",
        "这个 KohakuTerrarium 没法把自己送到服务器：{why}",
        "この KohakuTerrarium は自分をサーバーに送れません：{why}",
        "이 KohakuTerrarium은 자신을 서버로 보낼 수 없습니다: {why}",
        "Dieses KohakuTerrarium kann sich nicht selbst zu einem Server schicken: {why}",
    ),
    REASONS["not_ssh"]: (
        "請輸入 使用者@伺服器，或你 SSH 設定裡的名稱",
        "请输入 用户名@服务器，或你 SSH 配置里的名称",
        "「ユーザー@サーバー」か、SSH 設定にある名前を入力してください",
        "사용자@서버 또는 SSH 설정에 있는 이름을 입력하세요",
        "Schreibe nutzer@server oder einen Namen aus deiner SSH-Konfiguration",
    ),
    REASONS["not_started"]: (
        "KT 已經在伺服器上，但在那裡啟動不了",
        "KT 已经在服务器上，但在那里启动不了",
        "KT はサーバーにありますが、起動しません",
        "KT가 서버에 있지만 그곳에서 시작되지 않습니다",
        "KT ist auf dem Server, startet dort aber nicht",
    ),
    REASONS["not_written"]: (
        "KT 沒有權限寫入它在伺服器上的資料夾",
        "KT 没有权限写入它在服务器上的文件夹",
        "KT はサーバー上の自分のフォルダーに書き込めません",
        "KT가 서버에 있는 자신의 폴더에 쓸 수 없습니다",
        "KT darf auf dem Server nicht in seinen Ordner schreiben",
    ),
    REASONS["on_other_node"]: (
        "這台電腦目前在 {node} 上工作，那是同一個登入位址後面的另一個節點，KT 連不過去",
        "这台机器目前在 {node} 上工作，那是同一个登录地址后面的另一个节点，KT 连不过去",
        "このマシンは、同じログイン先の奥にある別のコンピューター {node} で動いていて、KT はそこに届きません",
        "이 컴퓨터는 같은 로그인 뒤의 다른 컴퓨터 {node}에서 작업 중이며 KT가 그곳에 닿지 못합니다",
        "Diese Maschine arbeitet auf {node}, einem anderen Computer hinter demselben Login, und KT kommt dort nicht hin",
    ),
    REASONS["failed"]: (
        "伺服器那邊出了問題",
        "服务器那边出了问题",
        "サーバー側で問題が起きました",
        "서버 쪽에서 문제가 생겼습니다",
        "Auf dem Server ist etwas schiefgegangen",
    ),
    STEPS["reach"]: (
        "登入中",
        "正在登录",
        "ログインしています",
        "로그인하는 중",
        "Melde mich an",
    ),
    STEPS["node"]: (
        "轉到 {node}，這台電腦在那裡工作",
        "转到 {node}，这台机器在那里工作",
        "このマシンが動いている {node} に進んでいます",
        "이 컴퓨터가 작업 중인 {node}(으)로 이동하는 중",
        "Gehe weiter zu {node}, wo diese Maschine arbeitet",
    ),
    STEPS["move"]: (
        "正在把這台電腦從 {node} 移過來",
        "正在把这台机器从 {node} 移过来",
        "このマシンを {node} から移しています",
        "이 컴퓨터를 {node}에서 옮기는 중",
        "Hole diese Maschine von {node} weg",
    ),
    STEPS["look"]: (
        "查看那裡有沒有 KT",
        "查看那里有没有 KT",
        "KT があるか調べています",
        "그곳에 KT가 있는지 보는 중",
        "Sehe nach, ob dort ein KT ist",
    ),
    STEPS["python"]: (
        "準備 KT（在那裡大約占 {needs} MB）",
        "正在准备 KT（在那里大约占 {needs} MB）",
        "KT を用意しています。そこで約 {needs} MB 使います",
        "KT를 준비하는 중. 그곳에서 약 {needs} MB를 씁니다",
        "Bereite KT vor, das dort etwa {needs} MB braucht",
    ),
    STEPS["send"]: (
        "傳送 KT：{done} / {whole} MB（裝好後大約占 {needs} MB）",
        "发送 KT：{done} / {whole} MB（装好后大约占 {needs} MB）",
        "KT を送っています：{done} / {whole} MB。そこで約 {needs} MB 使います",
        "KT를 보내는 중: {done} / {whole} MB. 그곳에서 약 {needs} MB를 씁니다",
        "Schicke KT: {done} von {whole} MB. Es braucht dort etwa {needs} MB",
    ),
    STEPS["unpack"]: (
        "解壓縮中",
        "正在解压",
        "展開しています",
        "압축을 푸는 중",
        "Packe aus",
    ),
    STEPS["libraries"]: (
        "下載函式庫 {library}",
        "下载库 {library}",
        "ライブラリを取得しています {library}",
        "라이브러리를 받는 중 {library}",
        "Hole die Bibliotheken {library}",
    ),
    STEPS["fetch"]: (
        "伺服器下載不到函式庫，改由這台電腦下載",
        "服务器连不上库的下载源，由这台电脑下载",
        "サーバーがライブラリに届かないので、このコンピューターで取得しています",
        "서버가 라이브러리에 닿지 못해 이 컴퓨터가 받는 중",
        "Der Server kommt nicht an die Bibliotheken. Dieser Computer holt sie",
    ),
    STEPS["put"]: (
        "安裝中",
        "正在安装",
        "配置しています",
        "제자리에 놓는 중",
        "Lege alles an seinen Platz",
    ),
    STEPS["start"]: (
        "在那裡啟動 KT",
        "正在那里启动 KT",
        "KT を起動しています",
        "그곳에서 KT를 시작하는 중",
        "Starte KT dort",
    ),
}

__all__ = ["REASONS", "STEPS", "WORDS"]
