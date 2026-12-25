"""Signing in to a KT server, and what one says of the user's ``!`` commands."""

# said by the server itself
ANSWERS: dict[str, tuple[str, ...]] = {
    "the folder {folder} is not there": (
        "找不到資料夾 {folder}",
        "找不到文件夹 {folder}",
        "フォルダー {folder} がありません",
        "폴더 {folder}이(가) 없습니다",
        "den Ordner {folder} gibt es nicht",
    ),
    "It runs on another machine, and only one that runs with KT itself can be kept": (
        "牠在另一台機器上執行，只有和 KT 本身一起執行的生物才能留下來",
        "它在另一台机器上运行，只有和 KT 本身一起运行的生物才能留下来",
        "別のマシンで動いています。残せるのは KT 本体と一緒に動いているものだけです",
        "다른 기계에서 실행 중입니다. KT 자체와 함께 실행되는 것만 남길 수 있습니다",
        "Es läuft auf einem anderen Rechner; behalten kann man nur eines, das bei KT selbst läuft",
    ),
    "the server does not know this command any more": (
        "伺服器已經不知道這個指令了",
        "服务器已经不知道这个命令了",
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
}

WORDS: dict[str, tuple[str, ...]] = {
    **ANSWERS,
    "signed in to {url}, kept on this computer; to forget it: {command}": (
        "已登入 {url}，並記在這台電腦上；要忘記它：{command}",
        "已登录 {url}，并记在这台电脑上；要忘记它：{command}",
        "{url} にログインし、このコンピューターに保存しました。消すには: {command}",
        "{url}에 로그인했고 이 컴퓨터에 저장했습니다. 지우려면: {command}",
        "bei {url} angemeldet und auf diesem Computer gemerkt; vergessen mit: {command}",
    ),
    "{url} no longer accepts the earlier host token": (
        "{url} 不再接受之前的主機權杖",
        "{url} 不再接受之前的主机令牌",
        "{url} は以前のホストトークンを受け付けなくなりました",
        "{url}이(가) 이전 호스트 토큰을 더 이상 받지 않습니다",
        "{url} nimmt das bisherige Host-Token nicht mehr an",
    ),
    "you are not signed in to {url} any more": (
        "你在 {url} 的登入已經失效",
        "你在 {url} 的登录已经失效",
        "{url} へのログインは無効になりました",
        "{url}의 로그인이 더 이상 유효하지 않습니다",
        "du bist bei {url} nicht mehr angemeldet",
    ),
    "whose sign-in? name the server with --url:": (
        "要忘記哪一台的登入？請用 --url 指定伺服器：",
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
        "這台電腦已忘記 {url} 的登入",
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
        "連接到伺服器時：忘記這台電腦上記住的登入",
        "连接到服务器时：忘记这台电脑上记住的登录",
        "サーバーに接続中：このコンピューターに保存したログインを消す",
        "서버에 연결된 경우: 이 컴퓨터에 저장된 로그인 지우기",
        "mit einem Server verbunden: die hier gemerkte Anmeldung vergessen",
    ),
}
