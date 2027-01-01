/** Settings, Machines: servers that KT reaches with the user's SSH and that become machines. */
export default {
  en: {
    "bySsh.title": "A server you reach with SSH",
    "bySsh.hint":
      "KT logs in with your SSH, installs itself there if it has to, and connects. Creatures then run on the server itself and go on while the connection is away.",
    "bySsh.login": "Login of the server",
    "bySsh.add": "Add",
    "bySsh.folder": "Folder for KT there",
    "bySsh.folder.hint":
      "KT needs about 1 GB. Name another folder when your home there is small, such as one on a larger disk.",
    "bySsh.again": "Try again",
    "bySsh.state.connected": "Connected",
    "bySsh.state.again":
      "Not reached. What works there goes on, and KT here connects again by itself.",
    "bySsh.state.again.new": "Not reached. KT tries again by itself.",
    "bySsh.state.off": "Disconnected by you",
    "bySsh.there.own": "KT runs there, in {folder} ({megabytes} MB)",
    "bySsh.there.theirs": "KT runs there, the one you had: {command}",
    "bySsh.step.reach": "Logging in…",
    "bySsh.step.node": "Going on to {node}, where this machine works…",
    "bySsh.step.move": "Moving this machine away from {node}…",
    "bySsh.step.look": "Looking for a KT there…",
    "bySsh.step.python": "Preparing KT, which takes about {needs} MB there…",
    "bySsh.step.send": "Sending KT: {done} of {whole} MB. It takes about {needs} MB there.",
    "bySsh.step.unpack": "Unpacking…",
    "bySsh.step.libraries": "Getting the libraries: {library}",
    "bySsh.step.fetch":
      "The server does not get to the libraries. This computer fetches them and sends them…",
    "bySsh.step.put": "Putting everything in its place…",
    "bySsh.step.start": "Starting KT there…",
    "bySsh.why.already": "This server is a machine here already: {name}.",
    "bySsh.why.asks_always":
      "{host} wants a password or a second factor at every login, and a key alone is not enough. KT cannot give it, so it cannot keep this server over SSH, unless a login of yours stays open (ControlMaster in the SSH settings, not on Windows). This works: install KT at the server and join it with kt join; Settings > Machines > From another network shows the line for it.",
    "bySsh.why.disk_full":
      "There is not enough room at the server: {folder} has {free} MB free, KT needs {needed} MB. Make room there, or add the server again with another folder.",
    "bySsh.why.failed": "Something went wrong at the server.",
    "bySsh.why.list_unread":
      "The list of servers on this computer cannot be read right now, so nothing was added. Try again in a moment.",
    "bySsh.why.kept_elsewhere":
      "Another KohakuTerrarium with the same settings folder keeps the servers. Add this one there, or end that KohakuTerrarium.",
    "bySsh.why.key_wanted":
      "{host} wants a password, and KT logs in with a key alone. Run the line below once in a terminal of the computer KT runs on: it asks for the password, which KT does not see, and puts a key there. Then KT goes on by itself.",
    "bySsh.why.no_build": "There is no {what} for this kind of computer ({machine}).",
    "bySsh.why.no_internet":
      "The server has no way to the Python libraries, and this computer could not fetch them for it either.",
    "bySsh.why.no_internet_here":
      "This computer could not fetch the Python that KT brings to the server.",
    "bySsh.why.no_login": "Write user@server, or a name of your SSH config.",
    "bySsh.why.not_brought":
      "What was written at {name} last did not come over to this computer. Nothing was deleted there: deleting KT there now would lose it.",
    "bySsh.why.not_installed": "KT could not be installed at the server.",
    "bySsh.why.not_packed": "This KohakuTerrarium cannot send itself to a server: {why}",
    "bySsh.why.not_ssh": "Write user@server, or a name of your SSH config.",
    "bySsh.why.not_started": "KT is at the server, but it does not start there.",
    "bySsh.why.not_written": "KT may not write into its folder at the server.",
    "bySsh.why.on_other_node":
      "This machine works at {node}, another computer behind the same login, and KT does not get there.",
    "bySsh.remove.title": "Remove {name}?",
    "bySsh.remove.all": "Remove it, and KT there",
    "bySsh.remove.all.hint":
      "Its work ends, and {folder} is deleted at the server. Its conversations stay here.",
    "bySsh.remove.only": "Remove it here only",
    "bySsh.remove.only.hint": "Its work ends. KT and its conversations stay at the server too.",
    "bySsh.remove.anyway": "Delete it and lose that",
    "bySsh.remove.keep": "Keep it",
    "bySsh.remove.busy": "Ending the work there…",
    "bySsh.remove.left":
      "It is removed here. {folder} is still at the server. If no other KT uses it, this line deletes it:",
  },
  "zh-TW": {
    "bySsh.title": "用 SSH 連得到的伺服器",
    "bySsh.hint":
      "KT 用你的 SSH 登入，那裡需要裝的話就自己裝好，然後連上。之後生物就在那台伺服器上執行，連線斷掉也照樣做事。",
    "bySsh.login": "伺服器的登入位址",
    "bySsh.add": "加入",
    "bySsh.folder": "KT 在那裡用的資料夾",
    "bySsh.folder.hint":
      "KT 大約需要 1 GB。那裡的家目錄空間小的話，可以指定別的資料夾，例如較大的磁碟。",
    "bySsh.again": "再試一次",
    "bySsh.state.connected": "已連線",
    "bySsh.state.again": "目前連不到。那裡的工作會繼續，這裡的 KT 會自己接回去。",
    "bySsh.state.again.new": "目前連不到，KT 會自己再試。",
    "bySsh.state.off": "你已中斷它的連線",
    "bySsh.there.own": "KT 在那裡執行，裝在 {folder}（{megabytes} MB）",
    "bySsh.there.theirs": "KT 在那裡執行，用的是你原本裝的：{command}",
    "bySsh.step.reach": "登入中…",
    "bySsh.step.node": "轉到 {node}，這台電腦在那裡工作…",
    "bySsh.step.move": "正在把這台電腦從 {node} 移過來…",
    "bySsh.step.look": "查看那裡有沒有 KT…",
    "bySsh.step.python": "準備 KT（在那裡大約占 {needs} MB）…",
    "bySsh.step.send": "傳送 KT：{done} / {whole} MB（裝好後大約占 {needs} MB）",
    "bySsh.step.unpack": "解壓縮中…",
    "bySsh.step.libraries": "下載函式庫：{library}",
    "bySsh.step.fetch": "伺服器下載不到函式庫，改由這台電腦下載後傳過去…",
    "bySsh.step.put": "安裝中…",
    "bySsh.step.start": "在那裡啟動 KT…",
    "bySsh.why.already": "這台伺服器已經是這裡的電腦：{name}。",
    "bySsh.why.asks_always":
      "{host} 每次登入都要密碼或兩步驟驗證，光有金鑰不夠。KT 沒辦法替你輸入，所以沒辦法靠 SSH 一直連著這台伺服器，除非你自己讓一個登入一直開著（SSH 設定的 ControlMaster，Windows 沒有）。可行的做法是在伺服器上安裝 KT，再用 kt join 加入；要用的那一行在「設定 > 電腦 > 從別的網路」。",
    "bySsh.why.disk_full":
      "伺服器的空間不夠：{folder} 只剩 {free} MB，KT 需要 {needed} MB。請在那裡清出空間，或指定別的資料夾再加入一次。",
    "bySsh.why.failed": "伺服器那邊出了問題。",
    "bySsh.why.list_unread": "現在讀不到這台電腦上的伺服器清單，所以沒有加入。請稍後再試一次。",
    "bySsh.why.kept_elsewhere":
      "另一個使用同一個設定資料夾的 KohakuTerrarium 正在管理這些伺服器。請在那邊加入，或先結束它。",
    "bySsh.why.key_wanted":
      "{host} 要密碼，而 KT 只用金鑰登入。請在執行 KT 的那台電腦的終端機執行一次下面這行：它會問密碼（KT 看不到），並把一把金鑰放過去。之後 KT 會自己繼續。",
    "bySsh.why.no_build": "{what} 沒有給這種電腦（{machine}）的版本。",
    "bySsh.why.no_internet": "伺服器連不到 Python 函式庫的下載點，這台電腦也沒能替它下載。",
    "bySsh.why.no_internet_here": "這台電腦沒能下載要帶到伺服器的 Python。",
    "bySsh.why.no_login": "請輸入 使用者@伺服器，或你 SSH 設定裡的名稱。",
    "bySsh.why.not_brought":
      "{name} 上最後寫的內容沒有傳到這台電腦。那裡什麼都沒有刪：現在刪掉那裡的 KT，這些內容就沒了。",
    "bySsh.why.not_installed": "KT 沒能裝到伺服器上。",
    "bySsh.why.not_packed": "這個 KohakuTerrarium 沒辦法把自己送到伺服器：{why}",
    "bySsh.why.not_ssh": "請輸入 使用者@伺服器，或你 SSH 設定裡的名稱。",
    "bySsh.why.not_started": "KT 已經在伺服器上，但在那裡啟動不了。",
    "bySsh.why.not_written": "KT 沒有權限寫入它在伺服器上的資料夾。",
    "bySsh.why.on_other_node":
      "這台電腦目前在 {node} 上工作，那是同一個登入位址後面的另一個節點，KT 連不過去。",
    "bySsh.remove.title": "移除 {name}？",
    "bySsh.remove.all": "移除，連同那裡的 KT",
    "bySsh.remove.all.hint": "那裡的工作會結束，伺服器上的 {folder} 會刪除。對話留在這裡。",
    "bySsh.remove.only": "只在這裡移除",
    "bySsh.remove.only.hint": "那裡的工作會結束。KT 和對話也留在伺服器上。",
    "bySsh.remove.anyway": "照樣刪除，那些內容不要了",
    "bySsh.remove.keep": "先留著",
    "bySsh.remove.busy": "正在結束那裡的工作…",
    "bySsh.remove.left":
      "這裡已經移除。{folder} 還在伺服器上。如果沒有別的 KT 在用，可以用這行指令刪掉：",
  },
  "zh-CN": {
    "bySsh.title": "用 SSH 连得上的服务器",
    "bySsh.hint":
      "KT 用你的 SSH 登录，那里需要装的话就自己装好，然后连上。之后生物就在那台服务器上运行，连接断开也照常干活。",
    "bySsh.login": "服务器的登录地址",
    "bySsh.add": "添加",
    "bySsh.folder": "KT 在那里用的文件夹",
    "bySsh.folder.hint":
      "KT 大约需要 1 GB。那里的主目录空间小的话，可以指定别的文件夹，例如更大的磁盘。",
    "bySsh.again": "再试一次",
    "bySsh.state.connected": "已连接",
    "bySsh.state.again": "目前连不上。那里的工作会继续，这里的 KT 会自己接回去。",
    "bySsh.state.again.new": "目前连不上，KT 会自己再试。",
    "bySsh.state.off": "你已断开它的连接",
    "bySsh.there.own": "KT 在那里运行，装在 {folder}（{megabytes} MB）",
    "bySsh.there.theirs": "KT 在那里运行，用的是你原来装的：{command}",
    "bySsh.step.reach": "正在登录…",
    "bySsh.step.node": "转到 {node}，这台机器在那里工作…",
    "bySsh.step.move": "正在把这台机器从 {node} 移过来…",
    "bySsh.step.look": "查看那里有没有 KT…",
    "bySsh.step.python": "正在准备 KT（在那里大约占 {needs} MB）…",
    "bySsh.step.send": "发送 KT：{done} / {whole} MB（装好后大约占 {needs} MB）",
    "bySsh.step.unpack": "正在解压…",
    "bySsh.step.libraries": "下载库：{library}",
    "bySsh.step.fetch": "服务器连不上库的下载源，由这台电脑下载后传过去…",
    "bySsh.step.put": "正在安装…",
    "bySsh.step.start": "正在那里启动 KT…",
    "bySsh.why.already": "这台服务器已经是这里的机器：{name}。",
    "bySsh.why.asks_always":
      "{host} 每次登录都要密码或两步验证，只有密钥不够。KT 没法替你输入，所以没法靠 SSH 一直连着这台服务器，除非你自己让一个登录一直开着（SSH 配置的 ControlMaster，Windows 没有）。可行的做法是在服务器上安装 KT，再用 kt join 加入；要用的那一行在“设置 > 机器 > 从别的网络”。",
    "bySsh.why.disk_full":
      "服务器空间不够：{folder} 只剩 {free} MB，KT 需要 {needed} MB。请在那里腾出空间，或指定别的文件夹再添加一次。",
    "bySsh.why.failed": "服务器那边出了问题。",
    "bySsh.why.list_unread": "现在读不到这台电脑上的服务器列表，所以没有添加。请稍后再试一次。",
    "bySsh.why.kept_elsewhere":
      "另一个使用同一个配置文件夹的 KohakuTerrarium 正在管理这些服务器。请在那边添加，或先结束它。",
    "bySsh.why.key_wanted":
      "{host} 要密码，而 KT 只用密钥登录。请在运行 KT 的那台电脑的终端里运行一次下面这行：它会问密码（KT 看不到），并把一把密钥放过去。之后 KT 会自己继续。",
    "bySsh.why.no_build": "{what} 没有适用于这种电脑（{machine}）的版本。",
    "bySsh.why.no_internet": "服务器连不上 Python 库的下载源，这台电脑也没能替它下载。",
    "bySsh.why.no_internet_here": "这台电脑没能下载要带到服务器的 Python。",
    "bySsh.why.no_login": "请输入 用户名@服务器，或你 SSH 配置里的名称。",
    "bySsh.why.not_brought":
      "{name} 上最后写的内容没有传到这台电脑。那里什么都没有删：现在删掉那里的 KT，这些内容就没了。",
    "bySsh.why.not_installed": "KT 没能装到服务器上。",
    "bySsh.why.not_packed": "这个 KohakuTerrarium 没法把自己送到服务器：{why}",
    "bySsh.why.not_ssh": "请输入 用户名@服务器，或你 SSH 配置里的名称。",
    "bySsh.why.not_started": "KT 已经在服务器上，但在那里启动不了。",
    "bySsh.why.not_written": "KT 没有权限写入它在服务器上的文件夹。",
    "bySsh.why.on_other_node":
      "这台机器目前在 {node} 上工作，那是同一个登录地址后面的另一个节点，KT 连不过去。",
    "bySsh.remove.title": "移除 {name}？",
    "bySsh.remove.all": "移除，连同那里的 KT",
    "bySsh.remove.all.hint": "那里的工作会结束，服务器上的 {folder} 会删除。对话留在这里。",
    "bySsh.remove.only": "只在这里移除",
    "bySsh.remove.only.hint": "那里的工作会结束。KT 和对话也留在服务器上。",
    "bySsh.remove.anyway": "仍然删除，那些内容不要了",
    "bySsh.remove.keep": "先留着",
    "bySsh.remove.busy": "正在结束那里的工作…",
    "bySsh.remove.left":
      "这里已经移除。{folder} 还在服务器上。如果没有别的 KT 在用，可以用这行命令删掉：",
  },
  ja: {
    "bySsh.title": "SSH でつながるサーバー",
    "bySsh.hint":
      "KT があなたの SSH でログインし、必要なら自分を入れて、つながります。生物はサーバー自体で動き、接続が切れている間も続けます。",
    "bySsh.login": "サーバーのログイン先",
    "bySsh.add": "追加",
    "bySsh.folder": "そこで KT が使うフォルダー",
    "bySsh.folder.hint":
      "KT には約 1 GB が必要です。ホームが小さいときは、大きなディスクなど別のフォルダーを指定してください。",
    "bySsh.again": "もう一度試す",
    "bySsh.state.connected": "接続中",
    "bySsh.state.again":
      "つながりません。そこでの作業は続きます。こちらの KT が自動でつなぎ直します。",
    "bySsh.state.again.new": "つながりません。KT が自動で再試行します。",
    "bySsh.state.off": "あなたが切断しました",
    "bySsh.there.own": "KT がそこで動いています：{folder}（{megabytes} MB）",
    "bySsh.there.theirs": "もとからある KT がそこで動いています：{command}",
    "bySsh.step.reach": "ログインしています…",
    "bySsh.step.node": "このマシンが動いている {node} に進んでいます…",
    "bySsh.step.move": "このマシンを {node} から移しています…",
    "bySsh.step.look": "KT があるか調べています…",
    "bySsh.step.python": "KT を用意しています。そこで約 {needs} MB 使います…",
    "bySsh.step.send": "KT を送っています：{done} / {whole} MB。そこで約 {needs} MB 使います",
    "bySsh.step.unpack": "展開しています…",
    "bySsh.step.libraries": "ライブラリを取得しています：{library}",
    "bySsh.step.fetch": "サーバーがライブラリに届かないので、このコンピューターで取得して送ります…",
    "bySsh.step.put": "配置しています…",
    "bySsh.step.start": "KT を起動しています…",
    "bySsh.why.already": "このサーバーはすでにここのマシンです：{name}。",
    "bySsh.why.asks_always":
      "{host} はログインのたびにパスワードか二段階認証を求め、キーだけでは入れません。KT には答えられないので、あなたのログインが開いたまま（SSH 設定の ControlMaster、Windows にはありません）でない限り、SSH でこのサーバーを保てません。できる方法：サーバーに KT を入れて kt join で参加させます。「設定 > マシン > 別のネットワークから」にその行があります。",
    "bySsh.why.disk_full":
      "サーバーの空きが足りません：{folder} の空きは {free} MB、KT には {needed} MB 必要です。空きを作るか、別のフォルダーでもう一度追加してください。",
    "bySsh.why.failed": "サーバー側で問題が起きました。",
    "bySsh.why.list_unread":
      "このコンピューターにあるサーバーの一覧を今は読めないため、追加していません。少し待ってからもう一度試してください。",
    "bySsh.why.kept_elsewhere":
      "同じ設定フォルダーを使う別の KohakuTerrarium がサーバーを受け持っています。そちらで追加するか、それを終了してください。",
    "bySsh.why.key_wanted":
      "{host} はパスワードを求めていますが、KT はキーだけでログインします。KT が動いているコンピューターのターミナルで下の行を一度実行してください。パスワードを尋ね（KT には見えません）、キーを置きます。そのあと KT が自動で続けます。",
    "bySsh.why.no_build": "この種類のコンピューター（{machine}）用の {what} がありません。",
    "bySsh.why.no_internet":
      "サーバーは Python ライブラリの取得先につながらず、このコンピューターも代わりに取得できませんでした。",
    "bySsh.why.no_internet_here":
      "サーバーに届ける Python をこのコンピューターで取得できませんでした。",
    "bySsh.why.no_login": "「ユーザー@サーバー」か、SSH 設定にある名前を入力してください。",
    "bySsh.why.not_brought":
      "{name} で最後に書かれたものが、このコンピューターに届いていません。サーバーでは何も削除していません。今そこの KT を削除すると、それは失われます。",
    "bySsh.why.not_installed": "サーバーに KT をインストールできませんでした。",
    "bySsh.why.not_packed": "この KohakuTerrarium は自分をサーバーに送れません：{why}",
    "bySsh.why.not_ssh": "「ユーザー@サーバー」か、SSH 設定にある名前を入力してください。",
    "bySsh.why.not_started": "KT はサーバーにありますが、起動しません。",
    "bySsh.why.not_written": "KT はサーバー上の自分のフォルダーに書き込めません。",
    "bySsh.why.on_other_node":
      "このマシンは、同じログイン先の奥にある別のコンピューター {node} で動いていて、KT はそこに届きません。",
    "bySsh.remove.title": "{name} を削除しますか？",
    "bySsh.remove.all": "そこの KT ごと削除",
    "bySsh.remove.all.hint": "作業は終わり、サーバーの {folder} は消えます。会話はここに残ります。",
    "bySsh.remove.only": "ここからだけ削除",
    "bySsh.remove.only.hint": "作業は終わります。KT と会話はサーバーにも残ります。",
    "bySsh.remove.anyway": "削除してそれを失う",
    "bySsh.remove.keep": "残しておく",
    "bySsh.remove.busy": "そこでの作業を終了しています…",
    "bySsh.remove.left":
      "ここからは削除しました。{folder} はサーバーに残っています。ほかの KT が使っていなければ、次の行で削除できます：",
  },
  ko: {
    "bySsh.title": "SSH로 닿는 서버",
    "bySsh.hint":
      "KT가 당신의 SSH로 로그인해 필요하면 그곳에 자신을 설치하고 연결합니다. 생물은 서버에서 직접 실행되며, 연결이 끊긴 동안에도 계속합니다.",
    "bySsh.login": "서버 로그인",
    "bySsh.add": "추가",
    "bySsh.folder": "그곳에서 KT가 쓸 폴더",
    "bySsh.folder.hint":
      "KT에는 약 1 GB가 필요합니다. 그곳의 홈이 작으면 더 큰 디스크 같은 다른 폴더를 지정하세요.",
    "bySsh.again": "다시 시도",
    "bySsh.state.connected": "연결됨",
    "bySsh.state.again":
      "연결되지 않음. 그곳의 작업은 계속되고, 여기의 KT가 알아서 다시 연결합니다.",
    "bySsh.state.again.new": "연결되지 않음. KT가 알아서 다시 시도합니다.",
    "bySsh.state.off": "사용자가 연결을 끊음",
    "bySsh.there.own": "KT가 그곳에서 실행 중: {folder} ({megabytes} MB)",
    "bySsh.there.theirs": "원래 있던 KT가 그곳에서 실행 중: {command}",
    "bySsh.step.reach": "로그인하는 중…",
    "bySsh.step.node": "이 컴퓨터가 작업 중인 {node}(으)로 이동하는 중…",
    "bySsh.step.move": "이 컴퓨터를 {node}에서 옮기는 중…",
    "bySsh.step.look": "그곳에 KT가 있는지 보는 중…",
    "bySsh.step.python": "KT를 준비하는 중. 그곳에서 약 {needs} MB를 씁니다…",
    "bySsh.step.send": "KT를 보내는 중: {done} / {whole} MB. 그곳에서 약 {needs} MB를 씁니다",
    "bySsh.step.unpack": "압축을 푸는 중…",
    "bySsh.step.libraries": "라이브러리를 받는 중: {library}",
    "bySsh.step.fetch": "서버가 라이브러리에 닿지 못해 이 컴퓨터가 받아서 보냅니다…",
    "bySsh.step.put": "제자리에 놓는 중…",
    "bySsh.step.start": "그곳에서 KT를 시작하는 중…",
    "bySsh.why.already": "이 서버는 이미 여기의 컴퓨터입니다: {name}.",
    "bySsh.why.asks_always":
      "{host}은(는) 로그인할 때마다 암호나 2단계 인증을 요구하며 키만으로는 부족합니다. KT가 답할 수 없으므로, 로그인을 하나 열어 두지 않는 한(SSH 설정의 ControlMaster, Windows에는 없음) SSH로 이 서버를 유지할 수 없습니다. 가능한 방법: 서버에 KT를 설치하고 kt join으로 참여시키세요. 설정 > 컴퓨터 > ‘다른 네트워크에서’에 그 명령이 있습니다.",
    "bySsh.why.disk_full":
      "서버에 공간이 부족합니다: {folder}에 {free} MB가 남아 있고 KT는 {needed} MB가 필요합니다. 공간을 비우거나 다른 폴더로 다시 추가하세요.",
    "bySsh.why.failed": "서버 쪽에서 문제가 생겼습니다.",
    "bySsh.why.list_unread":
      "지금 이 컴퓨터의 서버 목록을 읽을 수 없어 추가하지 않았습니다. 잠시 후 다시 시도하세요.",
    "bySsh.why.kept_elsewhere":
      "같은 설정 폴더를 쓰는 다른 KohakuTerrarium이 서버를 맡고 있습니다. 그쪽에서 추가하거나 그것을 종료하세요.",
    "bySsh.why.key_wanted":
      "{host}은(는) 암호를 요구하지만 KT는 키로만 로그인합니다. KT가 실행되는 컴퓨터의 터미널에서 아래 줄을 한 번 실행하세요. 암호를 묻고(KT는 보지 못함) 키를 넣습니다. 그다음 KT가 알아서 계속합니다.",
    "bySsh.why.no_build": "이 종류의 컴퓨터({machine})용 {what}이(가) 없습니다.",
    "bySsh.why.no_internet":
      "서버가 Python 라이브러리를 받을 곳에 연결하지 못하고, 이 컴퓨터도 대신 받지 못했습니다.",
    "bySsh.why.no_internet_here": "서버로 가져갈 Python을 이 컴퓨터에서 받지 못했습니다.",
    "bySsh.why.no_login": "사용자@서버 또는 SSH 설정에 있는 이름을 입력하세요.",
    "bySsh.why.not_brought":
      "{name}에서 마지막으로 쓴 내용이 이 컴퓨터로 오지 않았습니다. 그곳에서는 아무것도 삭제하지 않았습니다. 지금 그곳의 KT를 삭제하면 그 내용이 사라집니다.",
    "bySsh.why.not_installed": "서버에 KT를 설치하지 못했습니다.",
    "bySsh.why.not_packed": "이 KohakuTerrarium은 자신을 서버로 보낼 수 없습니다: {why}",
    "bySsh.why.not_ssh": "사용자@서버 또는 SSH 설정에 있는 이름을 입력하세요.",
    "bySsh.why.not_started": "KT가 서버에 있지만 그곳에서 시작되지 않습니다.",
    "bySsh.why.not_written": "KT가 서버에 있는 자신의 폴더에 쓸 수 없습니다.",
    "bySsh.why.on_other_node":
      "이 컴퓨터는 같은 로그인 뒤의 다른 컴퓨터 {node}에서 작업 중이며 KT가 그곳에 닿지 못합니다.",
    "bySsh.remove.title": "{name}을(를) 제거할까요?",
    "bySsh.remove.all": "그곳의 KT까지 제거",
    "bySsh.remove.all.hint":
      "작업이 끝나고 서버의 {folder}이(가) 지워집니다. 대화는 여기에 남습니다.",
    "bySsh.remove.only": "여기서만 제거",
    "bySsh.remove.only.hint": "작업이 끝납니다. KT와 대화는 서버에도 남습니다.",
    "bySsh.remove.anyway": "삭제하고 그 내용을 버리기",
    "bySsh.remove.keep": "그대로 두기",
    "bySsh.remove.busy": "그곳의 작업을 끝내는 중…",
    "bySsh.remove.left":
      "여기서는 제거했습니다. {folder}은(는) 서버에 남아 있습니다. 다른 KT가 쓰지 않으면 다음 줄로 지울 수 있습니다:",
  },
  de: {
    "bySsh.title": "Ein Server, den du mit SSH erreichst",
    "bySsh.hint":
      "KT meldet sich mit deinem SSH an, installiert sich dort, wenn nötig, und verbindet sich. Kreaturen laufen dann auf dem Server selbst und machen weiter, während die Verbindung weg ist.",
    "bySsh.login": "Login des Servers",
    "bySsh.add": "Hinzufügen",
    "bySsh.folder": "Ordner für KT dort",
    "bySsh.folder.hint":
      "KT braucht etwa 1 GB. Nenne einen anderen Ordner, wenn dein Zuhause dort klein ist, etwa auf einer größeren Platte.",
    "bySsh.again": "Noch einmal versuchen",
    "bySsh.state.connected": "Verbunden",
    "bySsh.state.again":
      "Nicht erreicht. Was dort arbeitet, macht weiter, und KT hier verbindet sich von selbst wieder.",
    "bySsh.state.again.new": "Nicht erreicht. KT versucht es von selbst wieder.",
    "bySsh.state.off": "Von dir getrennt",
    "bySsh.there.own": "KT läuft dort, in {folder} ({megabytes} MB)",
    "bySsh.there.theirs": "KT läuft dort, das schon vorhandene: {command}",
    "bySsh.step.reach": "Melde mich an…",
    "bySsh.step.node": "Gehe weiter zu {node}, wo diese Maschine arbeitet…",
    "bySsh.step.move": "Hole diese Maschine von {node} weg…",
    "bySsh.step.look": "Sehe nach, ob dort ein KT ist…",
    "bySsh.step.python": "Bereite KT vor, das dort etwa {needs} MB braucht…",
    "bySsh.step.send": "Schicke KT: {done} von {whole} MB. Es braucht dort etwa {needs} MB.",
    "bySsh.step.unpack": "Packe aus…",
    "bySsh.step.libraries": "Hole die Bibliotheken: {library}",
    "bySsh.step.fetch":
      "Der Server kommt nicht an die Bibliotheken. Dieser Computer holt und schickt sie…",
    "bySsh.step.put": "Lege alles an seinen Platz…",
    "bySsh.step.start": "Starte KT dort…",
    "bySsh.why.already": "Dieser Server ist hier schon eine Maschine: {name}.",
    "bySsh.why.asks_always":
      "{host} will bei jeder Anmeldung ein Passwort oder einen zweiten Faktor, ein Schlüssel allein genügt nicht. KT kann das nicht geben und den Server deshalb nicht über SSH halten, außer eine Anmeldung von dir bleibt offen (ControlMaster in den SSH-Einstellungen, nicht unter Windows). Das geht: installiere KT auf dem Server und lass es mit kt join beitreten; Einstellungen > Maschinen > Aus einem anderen Netz zeigt die Zeile dafür.",
    "bySsh.why.disk_full":
      "Auf dem Server ist zu wenig Platz: {folder} hat {free} MB frei, KT braucht {needed} MB. Schaffe dort Platz, oder füge den Server mit einem anderen Ordner noch einmal hinzu.",
    "bySsh.why.failed": "Auf dem Server ist etwas schiefgegangen.",
    "bySsh.why.list_unread":
      "Die Liste der Server auf diesem Computer lässt sich gerade nicht lesen, deshalb wurde nichts hinzugefügt. Versuche es gleich noch einmal.",
    "bySsh.why.kept_elsewhere":
      "Ein anderes KohakuTerrarium mit demselben Einstellungsordner kümmert sich um die Server. Füge ihn dort hinzu oder beende jenes.",
    "bySsh.why.key_wanted":
      "{host} will ein Passwort, KT meldet sich aber nur mit einem Schlüssel an. Führe die Zeile unten einmal in einem Terminal des Computers aus, auf dem KT läuft: sie fragt nach dem Passwort, das KT nicht sieht, und legt dort einen Schlüssel ab. Danach macht KT von selbst weiter.",
    "bySsh.why.no_build": "Für diese Art Computer ({machine}) gibt es kein {what}.",
    "bySsh.why.no_internet":
      "Der Server kommt nicht an die Python-Bibliotheken, und dieser Computer konnte sie auch nicht für ihn holen.",
    "bySsh.why.no_internet_here":
      "Dieser Computer konnte das Python nicht holen, das KT zum Server bringt.",
    "bySsh.why.no_login": "Schreibe nutzer@server oder einen Namen aus deiner SSH-Konfiguration.",
    "bySsh.why.not_brought":
      "Was auf {name} zuletzt geschrieben wurde, ist nicht auf diesen Computer gekommen. Dort wurde nichts gelöscht: KT dort jetzt zu löschen hieße, es zu verlieren.",
    "bySsh.why.not_installed": "KT ließ sich auf dem Server nicht installieren.",
    "bySsh.why.not_packed":
      "Dieses KohakuTerrarium kann sich nicht selbst zu einem Server schicken: {why}",
    "bySsh.why.not_ssh": "Schreibe nutzer@server oder einen Namen aus deiner SSH-Konfiguration.",
    "bySsh.why.not_started": "KT ist auf dem Server, startet dort aber nicht.",
    "bySsh.why.not_written": "KT darf auf dem Server nicht in seinen Ordner schreiben.",
    "bySsh.why.on_other_node":
      "Diese Maschine arbeitet auf {node}, einem anderen Computer hinter demselben Login, und KT kommt dort nicht hin.",
    "bySsh.remove.title": "{name} entfernen?",
    "bySsh.remove.all": "Entfernen, samt KT dort",
    "bySsh.remove.all.hint":
      "Seine Arbeit endet, und {folder} wird auf dem Server gelöscht. Seine Unterhaltungen bleiben hier.",
    "bySsh.remove.only": "Nur hier entfernen",
    "bySsh.remove.only.hint":
      "Seine Arbeit endet. KT und seine Unterhaltungen bleiben auch auf dem Server.",
    "bySsh.remove.anyway": "Löschen und das verlieren",
    "bySsh.remove.keep": "Behalten",
    "bySsh.remove.busy": "Beende die Arbeit dort…",
    "bySsh.remove.left":
      "Hier ist er entfernt. {folder} ist noch auf dem Server. Wenn kein anderes KT ihn benutzt, löscht ihn diese Zeile:",
  },
}
