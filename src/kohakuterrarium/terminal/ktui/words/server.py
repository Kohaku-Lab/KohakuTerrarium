"""Signing in to a KT server, and what one says of the user's ``!`` commands."""

# said by the server itself
ANSWERS: dict[str, tuple[str, ...]] = {
    "Sign in with `grok login`. Check that `grok models` shows grok.com and run `kt setup --source grok-cli`. For an xAI login in OpenCode, run `kt setup --source opencode`.": (
        "用 `grok login` 登入。確認 `grok models` 顯示 grok.com，再執行 `kt setup --source grok-cli`。如果 xAI 是在 OpenCode 裡登入的，改執行 `kt setup --source opencode`。",
        "用 `grok login` 登录。确认 `grok models` 显示 grok.com，再运行 `kt setup --source grok-cli`。如果 xAI 是在 OpenCode 里登录的，改为运行 `kt setup --source opencode`。",
        "`grok login` でログインし、`grok models` に grok.com と表示されることを確認してから `kt setup --source grok-cli` を実行してください。OpenCode で xAI にログイン済みの場合は `kt setup --source opencode` を実行してください。",
        "`grok login`으로 로그인하세요. `grok models`에 grok.com이 표시되는지 확인한 다음 `kt setup --source grok-cli`를 실행하세요. OpenCode에서 xAI에 로그인했다면 `kt setup --source opencode`를 실행하세요.",
        "Melde dich mit `grok login` an. Prüfe, ob `grok models` grok.com anzeigt, und führe `kt setup --source grok-cli` aus. Wenn du bei xAI in OpenCode angemeldet bist, führe `kt setup --source opencode` aus.",
    ),
    "You sign in to {name} through its package {package}; KT keeps no key for it.": (
        "{name} 由它的套件 {package} 負責登入；KT 不儲存它的金鑰。",
        "{name} 由它的扩展包 {package} 负责登录；KT 不保存它的密钥。",
        "{name} のログインはパッケージ {package} が行います。KT はキーを保存しません。",
        "{name} 로그인은 {package} 패키지가 맡습니다. KT는 키를 저장하지 않습니다.",
        "Die Anmeldung bei {name} übernimmt sein Paket {package}; KT speichert dafür keinen Schlüssel.",
    ),
    "the folder {folder} is not there": (
        "找不到資料夾 {folder}",
        "找不到文件夹 {folder}",
        "フォルダー {folder} がありません",
        "폴더 {folder}이(가) 없습니다",
        "den Ordner {folder} gibt es nicht",
    ),
    "It runs on another machine, and only one that runs with KT itself can be kept": (
        "它在另一台電腦上跑，只有跟著 KT 本身跑的生物才留得下來",
        "它在另一台机器上运行，只有和 KT 本身一起运行的生物才能留下来",
        "別のマシンで動いています。残せるのは KT 本体と一緒に動いているものだけです",
        "다른 컴퓨터에서 실행 중입니다. KT 자체와 함께 실행되는 것만 남길 수 있습니다",
        "Sie läuft auf einer anderen Maschine; behalten lässt sich nur eine, die bei KT selbst läuft",
    ),
    "the server does not know this command any more": (
        "伺服器已經不知道這個指令了",
        "服务器上已没有这条命令的记录",
        "サーバーはこのコマンドをもう把握していません",
        "서버가 이 명령을 더 이상 알지 못합니다",
        "der Server kennt diesen Befehl nicht mehr",
    ),
    "Your account is limited on this server and cannot use this. "
    "An administrator can change that in the account list.": (
        "你的帳號在這台伺服器上受限，不能使用這個功能。管理員可以在帳號清單裡更改。",
        "你的账号在这台服务器上受限，不能使用这个功能。管理员可以在账号列表里更改。",
        "このサーバーではアカウントが制限されており、これは使えません。"
        "管理者がアカウント一覧で変更できます。",
        "이 서버에서 계정이 제한되어 이 기능을 쓸 수 없습니다. "
        "관리자가 계정 목록에서 바꿀 수 있습니다.",
        "Dein Konto ist auf diesem Server eingeschränkt und kann das nicht nutzen. "
        "Ein Administrator kann das in der Kontenliste ändern.",
    ),
    "A turn is still running. Stop it, or wait until it has ended.": (
        "它還在回答。先停掉，或等它答完。",
        "它还在回复。先停止它，或等它结束。",
        "まだ応答中です。停止するか、終わるまで待ってください。",
        "아직 응답 중입니다. 멈추거나 끝날 때까지 기다리세요.",
        "Es antwortet noch. Halte es an, oder warte, bis es fertig ist.",
    ),
    "A message still waits for its turn. Try again after that.": (
        "還有一則訊息在排隊，等一下再試。",
        "还有消息在等它处理。处理完后再试一次。",
        "まだ順番を待っているメッセージがあります。その後でもう一度試してください。",
        "아직 차례를 기다리는 메시지가 있습니다. 그 뒤에 다시 시도하세요.",
        "Eine Nachricht wartet noch. Versuche es danach noch einmal.",
    ),
    "The conversation is being compacted. Try again once that is done.": (
        "對話正在壓縮，好了再試。",
        "上下文正在压缩。完成后再试一次。",
        "会話を圧縮しています。終わってからもう一度試してください。",
        "대화를 압축하는 중입니다. 끝난 뒤 다시 시도하세요.",
        "Das Gespräch wird gerade verdichtet. Versuche es danach noch einmal.",
    ),
    "The conversation is being changed. Try again in a moment.": (
        "對話正在變更，稍後再試。",
        "聊天记录正在修改。稍后再试一次。",
        "会話を変更しています。少し待ってからもう一度試してください。",
        "대화를 바꾸는 중입니다. 잠시 뒤 다시 시도하세요.",
        "Das Gespräch wird gerade geändert. Versuche es gleich noch einmal.",
    ),
    "A tool or a job in the background is still running. Stop it, or wait for it.": (
        "背景還有工具或工作在跑。停掉它，或等它跑完。",
        "还有工具或后台任务在运行。先停止它，或等它完成。",
        "ツールかバックグラウンドの処理がまだ動いています。停止するか、終わるまで待ってください。",
        "도구나 백그라운드 작업이 아직 실행 중입니다. 멈추거나 끝날 때까지 기다리세요.",
        "Ein Werkzeug oder eine Hintergrundaufgabe läuft noch. Halte sie an, oder warte darauf.",
    ),
    "What was stopped is still ending. Try again in a moment.": (
        "剛停掉的東西還在收尾，稍後再試。",
        "刚停止的任务正在收尾，请稍后再试。",
        "停止した処理がまだ終わっていません。少し待ってからもう一度試してください。",
        "멈춘 작업이 아직 끝나는 중입니다. 잠시 뒤 다시 시도하세요.",
        "Was angehalten wurde, endet noch. Versuche es gleich noch einmal.",
    ),
    "The creature is paused. Start it again first.": (
        "這隻生物暫停中，先讓它繼續。",
        "这只生物已暂停。请先让它继续。",
        "このクリーチャーは一時停止中です。先に再開してください。",
        "이 크리처는 일시 중지되어 있습니다. 먼저 다시 시작하세요.",
        "Die Kreatur pausiert. Setze sie zuerst fort.",
    ),
    "The creature is stopped. Start it again first.": (
        "這隻生物停了，先啟動它。",
        "这只生物已停止。请先重新启动它。",
        "このクリーチャーは停止しています。先に起動してください。",
        "이 크리처는 멈춰 있습니다. 먼저 다시 시작하세요.",
        "Die Kreatur ist angehalten. Starte sie zuerst wieder.",
    ),
}

WORDS: dict[str, tuple[str, ...]] = {
    **ANSWERS,
    "the server answered {code}": (
        "伺服器回答 {code}",
        "服务器返回 {code}",
        "サーバーの応答は {code} でした",
        "서버가 {code}(으)로 답했습니다",
        "der Server hat mit {code} geantwortet",
    ),
    "signed in to {url}, kept on this computer; to forget it: {command}": (
        "已登入 {url}，並記在這台電腦上；要忘記它：{command}",
        "已登录 {url}，并记在这台电脑上；要忘记它：{command}",
        "{url} にログインし、このコンピューターに保存しました。消すには: {command}",
        "{url}에 로그인했고 이 컴퓨터에 저장했습니다. 지우려면: {command}",
        "bei {url} angemeldet und auf diesem Computer gemerkt; vergessen mit: {command}",
    ),
    "{url} no longer accepts the earlier host token": (
        "{url} 不再接受先前的 host token",
        "{url} 不再接受之前的主机 Token",
        "{url} は以前のホストトークンを受け付けなくなりました",
        "{url}이(가) 이전 호스트 토큰을 더 이상 받지 않습니다",
        "{url} nimmt das bisherige Host-Token nicht mehr an",
    ),
    "you are not signed in to {url} any more": (
        "你在 {url} 的登入失效了",
        "你在 {url} 的登录已经失效",
        "{url} へのログインは無効になりました",
        "{url}의 로그인이 더 이상 유효하지 않습니다",
        "du bist bei {url} nicht mehr angemeldet",
    ),
    "whose sign-in? name the server with --url:": (
        "要忘掉哪一台的登入？用 --url 指定伺服器：",
        "要忘记哪一台的登录？请用 --url 指定服务器：",
        "どのサーバーのログインですか？--url で指定してください：",
        "어느 서버의 로그인인가요? --url로 지정하세요:",
        "welche Anmeldung? nenne den Server mit --url:",
    ),
    "no sign-in of a server is kept here": (
        "這台電腦沒有記住任何伺服器的登入",
        "这台电脑没有记住任何服务器的登录",
        "このコンピューターに保存されたログインはありません",
        "이 컴퓨터에 저장된 서버 로그인이 없습니다",
        "hier ist keine Anmeldung bei einem Server gemerkt",
    ),
    "the sign-in to {url} is forgotten here": (
        "已忘掉 {url} 的登入",
        "这台电脑已忘记 {url} 的登录",
        "{url} のログインをこのコンピューターから消しました",
        "이 컴퓨터에서 {url}의 로그인을 지웠습니다",
        "die Anmeldung bei {url} ist hier vergessen",
    ),
    "no sign-in to {url} is kept here": (
        "這台電腦沒有記住 {url} 的登入",
        "这台电脑没有记住 {url} 的登录",
        "{url} のログインはこのコンピューターに保存されていません",
        "이 컴퓨터에 {url}의 로그인이 저장되어 있지 않습니다",
        "hier ist keine Anmeldung bei {url} gemerkt",
    ),
    "attached to a server: forget the sign-in to it kept on this computer": (
        "連到伺服器時：忘掉這台電腦記住的登入",
        "连接到服务器时：忘记这台电脑上记住的登录",
        "サーバーに接続中：このコンピューターに保存したログインを消す",
        "서버에 연결된 경우: 이 컴퓨터에 저장된 로그인 지우기",
        "mit einem Server verbunden: die hier gemerkte Anmeldung vergessen",
    ),
}
