/** The words of the audit page: a finding's title and meaning, and its button. */
export default {
  en: {
    "audit.section": "Check",
    "audit.desc":
      "What this KohakuTerrarium leaves open. It only tells you; nothing here is blocked.",
    "audit.fresh": "{n} things were opened since you last looked",
    "audit.noneForOthers": "Nothing is open to other people.",
    "audit.level.others": "Other people can use this",
    "audit.level.owner": "Only concerns you",
    "audit.more": "{n} more",
    "audit.silent": "{node} did not answer, so nothing is known about it.",
    "audit.failed": "The list could not be read.",
    "audit.fix.remote": "Open the settings",
    "audit.fix.guide": "Set up a login",
    "audit.fix.invite_only": "Invitation only",
    "audit.fix.ask": "Ask first",
    "audit.fix.library": "Open the list",
    "audit.fix.session": "Open session",
    "audit.fix.forget": "Ask again",
    "audit.reach.no_login.title": "Other computers can open KohakuTerrarium without a login",
    "audit.reach.no_login.meaning":
      "It listens on {address}. Anyone who can reach this address can run commands on this computer.",
    "audit.reach.tunnel.title": "A tunnel is open: this computer can be reached from the internet",
    "audit.reach.tunnel.meaning":
      "At {address} only paired devices get in ({devices} so far). Each of them can do what you can do here, the terminal too.",
    "audit.reach.public_allowed.title": "Requests from the internet are answered without a login",
    "audit.reach.public_allowed.meaning":
      "refuse_public_without_login is off. If a tunnel or a proxy leads here, anyone who finds its address can run commands on this computer.",
    "audit.accounts.open_registration.title": "Anyone who can open the page can make an account",
    "audit.accounts.open_registration.meaning":
      "Registration is open. With an invitation link you decide who joins.",
    "audit.approvals.off.title": "New sessions do not ask before creatures change something",
    "audit.approvals.off.meaning": "Files are changed and commands run without a question to you.",
    "audit.creatures.free.title": "Running creatures that change things without asking",
    "audit.creatures.free.meaning": "They change files and run commands without a question to you.",
    "audit.approvals.remembered.title": "Tools you always allow",
    "audit.approvals.remembered.meaning": "In these sessions the tool is no longer asked about.",
    "audit.packages.full_access.title": "Installed packages can do everything KohakuTerrarium can",
    "audit.packages.full_access.meaning":
      "Their code runs without a limit, also with your keys and files. Keep only the ones you trust.",
    "audit.packages.untried.title": "Packages not tried with this version",
    "audit.packages.untried.meaning":
      "Their authors have not tried them with this KohakuTerrarium. They may work all the same; look for an update when something is wrong.",
    "audit.sandbox.commands.title": "The sandbox does not hold back commands on this computer",
    "audit.sandbox.commands.meaning":
      "Only macOS and newer Linux can confine a command. Here the sandbox checks the file and web tools, but not what a shell command does.",
    "audit.browser.own_servers.title": "Browsers that may open KohakuTerrarium itself",
    "audit.browser.own_servers.meaning":
      "A web page the creature visits could then control KohakuTerrarium. Turn allow_host_api off in the options of the browser plugin.",
  },
  "zh-TW": {
    "audit.section": "檢查",
    "audit.desc": "這台 KohakuTerrarium 現在開放的事。它只告訴你，不會擋任何事。",
    "audit.fresh": "上次看過之後，多開放了 {n} 項",
    "audit.noneForOthers": "沒有開放給別人。",
    "audit.level.others": "別人碰得到",
    "audit.level.owner": "只和你自己有關",
    "audit.more": "還有 {n} 個",
    "audit.silent": "{node} 沒有回應，不知道它開放了什麼。",
    "audit.failed": "讀不到清單。",
    "audit.fix.remote": "打開設定",
    "audit.fix.guide": "設定登入",
    "audit.fix.invite_only": "改成只限邀請",
    "audit.fix.ask": "改成先問",
    "audit.fix.library": "看清單",
    "audit.fix.session": "打開 session",
    "audit.fix.forget": "再次詢問",
    "audit.reach.no_login.title": "沒有登入，別的電腦也能打開 KohakuTerrarium",
    "audit.reach.no_login.meaning":
      "它在 {address} 上等候連線。連得到這個位址的人，都能在這台電腦上執行指令。",
    "audit.reach.tunnel.title": "通道開著：從網際網路連得到這台電腦",
    "audit.reach.tunnel.meaning":
      "在 {address}，只有配對過的裝置進得來（目前 {devices} 台）。它們能做你在這裡能做的所有事，也包括終端機。",
    "audit.reach.public_allowed.title": "來自網際網路的請求不用登入就會得到回應",
    "audit.reach.public_allowed.meaning":
      "refuse_public_without_login 是關的。如果有通道或代理伺服器通到這裡，找到位址的人都能在這台電腦上執行指令。",
    "audit.accounts.open_registration.title": "能打開頁面的人都能自己註冊帳號",
    "audit.accounts.open_registration.meaning": "註冊是開放的。改用邀請連結，就由你決定誰能加入。",
    "audit.approvals.off.title": "新的 session 裡，creature 要改東西時不會先問",
    "audit.approvals.off.meaning": "它們會直接改檔案、執行指令，不會先問你。",
    "audit.creatures.free.title": "這些正在跑的 creature 不問就改東西",
    "audit.creatures.free.meaning": "它們會直接改檔案、執行指令，不會先問你。",
    "audit.approvals.remembered.title": "你設為一律允許的工具",
    "audit.approvals.remembered.meaning": "在這些 session 裡，使用這個工具時不會再問你。",
    "audit.packages.full_access.title": "安裝的套件能做 KohakuTerrarium 能做的所有事",
    "audit.packages.full_access.meaning":
      "它們的程式碼沒有限制，也用得到你的金鑰和檔案。只留下你信任的。",
    "audit.packages.untried.title": "沒試過這個版本的套件",
    "audit.packages.untried.meaning":
      "作者還沒有用這個版本的 KohakuTerrarium 試過，可能照樣能用；用起來怪怪的話，先更新它。",
    "audit.sandbox.commands.title": "沙盒在這台電腦上管不住指令",
    "audit.sandbox.commands.meaning":
      "只有 macOS 和較新的 Linux 能限制一個指令。在這裡，沙盒會檢查檔案和網頁工具，但管不到 shell 指令做的事。",
    "audit.browser.own_servers.title": "能打開 KohakuTerrarium 自己的瀏覽器",
    "audit.browser.own_servers.meaning":
      "creature 看的網頁可能因此控制 KohakuTerrarium。可以在瀏覽器外掛的選項裡關掉 allow_host_api。",
  },
  "zh-CN": {
    "audit.section": "检查",
    "audit.desc": "这台 KohakuTerrarium 现在开放的内容。它只告诉你，不会拦截任何事。",
    "audit.fresh": "上次查看之后，多开放了 {n} 项",
    "audit.noneForOthers": "没有开放给别人。",
    "audit.level.others": "别人能接触到",
    "audit.level.owner": "只和你自己有关",
    "audit.more": "还有 {n} 个",
    "audit.silent": "{node} 没有回应，不知道它开放了什么。",
    "audit.failed": "无法读取清单。",
    "audit.fix.remote": "打开设置",
    "audit.fix.guide": "设置登录",
    "audit.fix.invite_only": "改为仅限邀请",
    "audit.fix.ask": "改为先问",
    "audit.fix.library": "查看清单",
    "audit.fix.session": "打开 session",
    "audit.fix.forget": "再次询问",
    "audit.reach.no_login.title": "没有登录，别的电脑也能打开 KohakuTerrarium",
    "audit.reach.no_login.meaning":
      "它在 {address} 上等待连接。能连到这个地址的人，都能在这台电脑上执行命令。",
    "audit.reach.tunnel.title": "隧道开着：从互联网能连到这台电脑",
    "audit.reach.tunnel.meaning":
      "在 {address}，只有配对过的设备进得来（目前 {devices} 台）。它们能做你在这里能做的所有事，也包括终端。",
    "audit.reach.public_allowed.title": "来自互联网的请求不用登录就会得到回应",
    "audit.reach.public_allowed.meaning":
      "refuse_public_without_login 是关的。如果有隧道或代理服务器通到这里，找到地址的人都能在这台电脑上执行命令。",
    "audit.accounts.open_registration.title": "能打开页面的人都能自己注册账号",
    "audit.accounts.open_registration.meaning": "注册是开放的。改用邀请链接，就由你决定谁能加入。",
    "audit.approvals.off.title": "新的 session 里，creature 要改动时不会先问",
    "audit.approvals.off.meaning": "它们会直接修改文件、执行命令，不会先问你。",
    "audit.creatures.free.title": "这些正在运行的 creature 不问就改动",
    "audit.creatures.free.meaning": "它们会直接修改文件、执行命令，不会先问你。",
    "audit.approvals.remembered.title": "你设为始终允许的工具",
    "audit.approvals.remembered.meaning": "在这些 session 里，使用这个工具时不会再问你。",
    "audit.packages.full_access.title": "安装的包能做 KohakuTerrarium 能做的所有事",
    "audit.packages.full_access.meaning":
      "它们的代码没有限制，也能用到你的密钥和文件。只留下你信任的。",
    "audit.packages.untried.title": "没试过这个版本的包",
    "audit.packages.untried.meaning":
      "作者还没有用这个版本的 KohakuTerrarium 试过，可能照样能用；用起来不对劲时，先更新它。",
    "audit.sandbox.commands.title": "沙盒在这台电脑上管不住命令",
    "audit.sandbox.commands.meaning":
      "只有 macOS 和较新的 Linux 能限制一个命令。在这里，沙盒会检查文件和网页工具，但管不到 shell 命令做的事。",
    "audit.browser.own_servers.title": "能打开 KohakuTerrarium 自己的浏览器",
    "audit.browser.own_servers.meaning":
      "creature 浏览的网页可能因此控制 KohakuTerrarium。可以在浏览器插件的选项里关掉 allow_host_api。",
  },
  ja: {
    "audit.section": "チェック",
    "audit.desc":
      "この KohakuTerrarium が今開放しているものです。お知らせするだけで、何も止めません。",
    "audit.fresh": "前回見てから {n} 件が新しく開放されました",
    "audit.noneForOthers": "ほかの人に開放されているものはありません。",
    "audit.level.others": "ほかの人が使えます",
    "audit.level.owner": "あなただけに関係します",
    "audit.more": "ほか {n} 件",
    "audit.silent": "{node} から応答がないため、状態がわかりません。",
    "audit.failed": "一覧を読み込めませんでした。",
    "audit.fix.remote": "設定を開く",
    "audit.fix.guide": "ログインを設定",
    "audit.fix.invite_only": "招待制にする",
    "audit.fix.ask": "先に確認する",
    "audit.fix.library": "一覧を開く",
    "audit.fix.session": "セッションを開く",
    "audit.fix.forget": "もう一度確認する",
    "audit.reach.no_login.title":
      "ログインなしで、ほかのコンピューターから KohakuTerrarium を開けます",
    "audit.reach.no_login.meaning":
      "{address} で待ち受けています。このアドレスに届く人は誰でも、このコンピューターでコマンドを実行できます。",
    "audit.reach.tunnel.title":
      "トンネルが開いています：インターネットからこのコンピューターに届きます",
    "audit.reach.tunnel.meaning":
      "{address} に入れるのはペアリングした端末だけです（現在 {devices} 台）。どの端末も、ターミナルを含めてここでできることをすべて行えます。",
    "audit.reach.public_allowed.title": "インターネットからのリクエストにログインなしで応答します",
    "audit.reach.public_allowed.meaning":
      "refuse_public_without_login がオフです。トンネルやプロキシがここにつながっていると、アドレスを見つけた人は誰でもこのコンピューターでコマンドを実行できます。",
    "audit.accounts.open_registration.title": "ページを開ける人は誰でもアカウントを作れます",
    "audit.accounts.open_registration.meaning":
      "登録が開放されています。招待リンクを使えば、誰が参加するかを決められます。",
    "audit.approvals.off.title": "新しいセッションでは、creature が変更の前に確認しません",
    "audit.approvals.off.meaning": "確認なしでファイルを変更し、コマンドを実行します。",
    "audit.creatures.free.title": "実行中の creature のうち、確認せずに変更するもの",
    "audit.creatures.free.meaning": "確認なしでファイルを変更し、コマンドを実行します。",
    "audit.approvals.remembered.title": "常に許可しているツール",
    "audit.approvals.remembered.meaning":
      "これらのセッションでは、このツールについて確認しなくなっています。",
    "audit.packages.full_access.title":
      "インストール済みパッケージは KohakuTerrarium と同じことがすべてできます",
    "audit.packages.full_access.meaning":
      "コードは制限なしで動き、キーやファイルも使えます。信頼できるものだけを残してください。",
    "audit.packages.untried.title": "このバージョンで試されていないパッケージ",
    "audit.packages.untried.meaning":
      "作者がこの KohakuTerrarium でまだ試していません。そのまま動くこともあります。おかしいときは、まず更新してください。",
    "audit.sandbox.commands.title":
      "このコンピューターでは、サンドボックスがコマンドを制限できません",
    "audit.sandbox.commands.meaning":
      "コマンドを閉じ込められるのは macOS と新しい Linux だけです。ここではファイルと Web のツールは確認しますが、シェルコマンドの動作までは確認しません。",
    "audit.browser.own_servers.title": "KohakuTerrarium 自身を開けるブラウザー",
    "audit.browser.own_servers.meaning":
      "creature が見る Web ページから KohakuTerrarium を操作されるおそれがあります。ブラウザープラグインのオプションで allow_host_api をオフにできます。",
  },
  ko: {
    "audit.section": "점검",
    "audit.desc":
      "이 KohakuTerrarium이 지금 열어 둔 것입니다. 알려 주기만 하며 아무것도 막지 않습니다.",
    "audit.fresh": "마지막으로 본 뒤 {n}개가 새로 열렸습니다",
    "audit.noneForOthers": "다른 사람에게 열린 것이 없습니다.",
    "audit.level.others": "다른 사람이 쓸 수 있음",
    "audit.level.owner": "나에게만 해당됨",
    "audit.more": "{n}개 더",
    "audit.silent": "{node}이(가) 응답하지 않아 상태를 알 수 없습니다.",
    "audit.failed": "목록을 읽지 못했습니다.",
    "audit.fix.remote": "설정 열기",
    "audit.fix.guide": "로그인 설정",
    "audit.fix.invite_only": "초대받은 사람만",
    "audit.fix.ask": "먼저 묻기",
    "audit.fix.library": "목록 열기",
    "audit.fix.session": "세션 열기",
    "audit.fix.forget": "다시 묻기",
    "audit.reach.no_login.title": "로그인 없이 다른 컴퓨터에서 KohakuTerrarium을 열 수 있습니다",
    "audit.reach.no_login.meaning":
      "{address}에서 연결을 기다립니다. 이 주소에 닿는 사람은 누구나 이 컴퓨터에서 명령을 실행할 수 있습니다.",
    "audit.reach.tunnel.title": "터널이 열려 있습니다: 인터넷에서 이 컴퓨터에 접근할 수 있습니다",
    "audit.reach.tunnel.meaning":
      "{address}에는 페어링한 기기만 들어올 수 있습니다(현재 {devices}대). 각 기기는 터미널을 포함해 여기서 할 수 있는 모든 일을 할 수 있습니다.",
    "audit.reach.public_allowed.title": "인터넷에서 온 요청에 로그인 없이 응답합니다",
    "audit.reach.public_allowed.meaning":
      "refuse_public_without_login이 꺼져 있습니다. 터널이나 프록시가 여기로 이어지면 주소를 아는 사람은 누구나 이 컴퓨터에서 명령을 실행할 수 있습니다.",
    "audit.accounts.open_registration.title":
      "페이지를 열 수 있는 사람은 누구나 계정을 만들 수 있습니다",
    "audit.accounts.open_registration.meaning":
      "가입이 열려 있습니다. 초대 링크를 쓰면 누가 들어올지 직접 정할 수 있습니다.",
    "audit.approvals.off.title": "새 세션에서 creature가 바꾸기 전에 묻지 않습니다",
    "audit.approvals.off.meaning": "묻지 않고 파일을 바꾸고 명령을 실행합니다.",
    "audit.creatures.free.title": "묻지 않고 바꾸는 실행 중인 creature",
    "audit.creatures.free.meaning": "묻지 않고 파일을 바꾸고 명령을 실행합니다.",
    "audit.approvals.remembered.title": "항상 허용한 도구",
    "audit.approvals.remembered.meaning": "이 세션들에서는 이 도구에 대해 더 이상 묻지 않습니다.",
    "audit.packages.full_access.title":
      "설치된 패키지는 KohakuTerrarium이 할 수 있는 모든 일을 할 수 있습니다",
    "audit.packages.full_access.meaning":
      "코드가 제한 없이 실행되며 키와 파일도 쓸 수 있습니다. 믿을 수 있는 것만 남겨 두세요.",
    "audit.packages.untried.title": "이 버전에서 시험하지 않은 패키지",
    "audit.packages.untried.meaning":
      "만든 사람이 이 KohakuTerrarium에서 아직 시험하지 않았습니다. 그대로 잘 될 수도 있습니다. 이상하면 먼저 업데이트하세요.",
    "audit.sandbox.commands.title": "이 컴퓨터에서는 샌드박스가 명령을 제한하지 못합니다",
    "audit.sandbox.commands.meaning":
      "명령을 가둘 수 있는 것은 macOS와 최신 Linux뿐입니다. 여기서는 파일과 웹 도구는 확인하지만 셸 명령이 하는 일은 확인하지 못합니다.",
    "audit.browser.own_servers.title": "KohakuTerrarium 자체를 열 수 있는 브라우저",
    "audit.browser.own_servers.meaning":
      "creature가 방문한 웹 페이지가 KohakuTerrarium을 조작할 수 있습니다. 브라우저 플러그인 옵션에서 allow_host_api를 끌 수 있습니다.",
  },
  de: {
    "audit.section": "Prüfen",
    "audit.desc":
      "Was dieses KohakuTerrarium offen lässt. Es wird nur angezeigt, nichts wird gesperrt.",
    "audit.fresh": "{n} Dinge wurden seit dem letzten Blick geöffnet",
    "audit.noneForOthers": "Für andere ist nichts offen.",
    "audit.level.others": "Andere können das nutzen",
    "audit.level.owner": "Betrifft nur dich",
    "audit.more": "{n} weitere",
    "audit.silent": "{node} hat nicht geantwortet; darüber ist nichts bekannt.",
    "audit.failed": "Die Liste konnte nicht gelesen werden.",
    "audit.fix.remote": "Einstellungen öffnen",
    "audit.fix.guide": "Anmeldung einrichten",
    "audit.fix.invite_only": "Nur mit Einladung",
    "audit.fix.ask": "Vorher fragen",
    "audit.fix.library": "Liste öffnen",
    "audit.fix.session": "Sitzung öffnen",
    "audit.fix.forget": "Wieder fragen",
    "audit.reach.no_login.title": "Andere Computer können KohakuTerrarium ohne Anmeldung öffnen",
    "audit.reach.no_login.meaning":
      "Es lauscht auf {address}. Wer diese Adresse erreicht, kann auf diesem Computer Befehle ausführen.",
    "audit.reach.tunnel.title":
      "Ein Tunnel ist offen: Dieser Computer ist aus dem Internet erreichbar",
    "audit.reach.tunnel.meaning":
      "Unter {address} kommen nur gekoppelte Geräte herein (bisher {devices}). Jedes davon kann alles, was du hier kannst, auch das Terminal benutzen.",
    "audit.reach.public_allowed.title":
      "Anfragen aus dem Internet werden ohne Anmeldung beantwortet",
    "audit.reach.public_allowed.meaning":
      "refuse_public_without_login ist aus. Führt ein Tunnel oder ein Proxy hierher, kann jeder, der die Adresse findet, auf diesem Computer Befehle ausführen.",
    "audit.accounts.open_registration.title": "Wer die Seite öffnen kann, kann ein Konto anlegen",
    "audit.accounts.open_registration.meaning":
      "Die Registrierung ist offen. Mit einem Einladungslink entscheidest du, wer dazukommt.",
    "audit.approvals.off.title": "Neue Sitzungen fragen nicht, bevor Creatures etwas ändern",
    "audit.approvals.off.meaning":
      "Dateien werden geändert und Befehle ausgeführt, ohne dich zu fragen.",
    "audit.creatures.free.title": "Laufende Creatures, die ohne Rückfrage ändern",
    "audit.creatures.free.meaning":
      "Sie ändern Dateien und führen Befehle aus, ohne dich zu fragen.",
    "audit.approvals.remembered.title": "Werkzeuge, die du immer erlaubst",
    "audit.approvals.remembered.meaning":
      "In diesen Sitzungen wird zu dem Werkzeug nicht mehr gefragt.",
    "audit.packages.full_access.title":
      "Installierte Pakete können alles, was KohakuTerrarium kann",
    "audit.packages.full_access.meaning":
      "Ihr Code läuft ohne Grenzen, auch mit deinen Schlüsseln und Dateien. Behalte nur die, denen du vertraust.",
    "audit.packages.untried.title": "Pakete, die mit dieser Version nicht erprobt sind",
    "audit.packages.untried.meaning":
      "Ihre Autoren haben sie mit diesem KohakuTerrarium noch nicht erprobt. Vielleicht laufen sie trotzdem; wenn etwas nicht stimmt, suche zuerst nach einem Update.",
    "audit.sandbox.commands.title": "Die Sandbox hält auf diesem Computer keine Befehle zurück",
    "audit.sandbox.commands.meaning":
      "Nur macOS und neuere Linux-Versionen können einen Befehl einsperren. Hier prüft die Sandbox die Datei- und Webwerkzeuge, aber nicht, was ein Shell-Befehl tut.",
    "audit.browser.own_servers.title": "Browser, die KohakuTerrarium selbst öffnen dürfen",
    "audit.browser.own_servers.meaning":
      "Eine Webseite, die die Creature besucht, könnte dann KohakuTerrarium steuern. Schalte allow_host_api in den Optionen des Browser-Plugins aus.",
  },
}
