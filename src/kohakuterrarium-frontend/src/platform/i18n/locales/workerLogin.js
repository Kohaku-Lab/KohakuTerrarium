/** Workers that join again when their user logs in. */
export default {
  en: {
    "cluster.login.header": "Starts at login",
    "cluster.login.choose": "Join again whenever you log in to that computer",
    "cluster.login.chosen":
      "It joins now and runs in the background, without a terminal. On Linux it ends when you log out; the command prints how to keep it running.",
    "cluster.login.linux":
      "This Linux machine cannot do that: its user has no systemd of their own, as in a container. With sudo, kt service install --client starts a worker with the computer.",
    "cluster.login.away": "Not connected: can be changed once it is back.",
    "cluster.login.gone": "Its files are gone. Switch it off and on again.",
  },
  "zh-TW": {
    "cluster.login.header": "登入後自動連回來",
    "cluster.login.choose": "每次登入那台電腦時，自己連回來",
    "cluster.login.chosen":
      "會立刻連上並在背景執行，不需要開著終端機。在 Linux 上，登出時它會結束；指令會印出讓它繼續執行的方法。",
    "cluster.login.linux":
      "這台 Linux 做不到：它的使用者沒有自己的 systemd，例如在容器裡。加上 sudo 的 kt service install --client 會讓工作節點隨電腦啟動。",
    "cluster.login.away": "目前沒有連線，連回來後才能更改。",
    "cluster.login.gone": "它的檔案不見了。關掉再打開一次就好。",
  },
  "zh-CN": {
    "cluster.login.header": "登录后自动连回来",
    "cluster.login.choose": "每次登录那台电脑时，自己连回来",
    "cluster.login.chosen":
      "会立刻连上并在后台运行，不需要开着终端。在 Linux 上，注销时它会结束；命令会打印让它继续运行的方法。",
    "cluster.login.linux":
      "这台 Linux 做不到：它的用户没有自己的 systemd，例如在容器里。加上 sudo 的 kt service install --client 会让 worker 随电脑启动。",
    "cluster.login.away": "目前没有连接，连回来后才能更改。",
    "cluster.login.gone": "它的文件不见了。关掉再打开一次就好。",
  },
  ja: {
    "cluster.login.header": "ログイン時に起動",
    "cluster.login.choose": "そのコンピューターにログインするたびに自動で接続する",
    "cluster.login.chosen":
      "すぐに接続し、ターミナルなしでバックグラウンドで動きます。Linux ではログアウトすると終了します。動かし続ける方法はコマンドが表示します。",
    "cluster.login.linux":
      "この Linux ではできません。コンテナの中のように、ユーザー自身の systemd がないためです。sudo を付けた kt service install --client なら、ワーカーをコンピューターと一緒に起動できます。",
    "cluster.login.away": "接続されていません。戻ると変更できます。",
    "cluster.login.gone": "ファイルがなくなっています。一度オフにしてからオンにしてください。",
  },
  ko: {
    "cluster.login.header": "로그인할 때 시작",
    "cluster.login.choose": "그 컴퓨터에 로그인할 때마다 스스로 다시 연결",
    "cluster.login.chosen":
      "바로 연결되고 터미널 없이 백그라운드에서 실행됩니다. Linux에서는 로그아웃하면 끝나며, 계속 실행하는 방법은 명령이 출력합니다.",
    "cluster.login.linux":
      "이 Linux에서는 할 수 없습니다. 컨테이너처럼 사용자 자신의 systemd가 없기 때문입니다. sudo를 붙인 kt service install --client는 워커를 컴퓨터와 함께 시작합니다.",
    "cluster.login.away": "연결되어 있지 않습니다. 다시 연결되면 바꿀 수 있습니다.",
    "cluster.login.gone": "파일이 없어졌습니다. 껐다가 다시 켜세요.",
  },
  de: {
    "cluster.login.header": "Startet bei Anmeldung",
    "cluster.login.choose": "Bei jeder Anmeldung an diesem Computer von selbst wieder verbinden",
    "cluster.login.chosen":
      "Er verbindet sich sofort und läuft im Hintergrund, ohne Terminal. Unter Linux endet er beim Abmelden; der Befehl zeigt, wie er weiterläuft.",
    "cluster.login.linux":
      "Dieser Linux-Rechner kann das nicht: Sein Benutzer hat kein eigenes systemd, wie in einem Container. Mit sudo startet kt service install --client einen Worker mit dem Computer.",
    "cluster.login.away": "Nicht verbunden: lässt sich ändern, sobald er zurück ist.",
    "cluster.login.gone": "Seine Dateien fehlen. Schalte es aus und wieder ein.",
  },
}
