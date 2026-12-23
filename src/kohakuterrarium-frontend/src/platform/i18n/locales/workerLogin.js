/** Workers that join again when their user logs in. */
export default {
  en: {
    "cluster.login.header": "Starts at login",
    "cluster.login.choose": "Join again whenever you log in to that computer",
    "cluster.login.chosen":
      "It joins now and runs in the background, without a terminal. On Linux, put sudo in front and run the enable command it prints; it then starts with the computer.",
    "cluster.login.linux":
      "On Linux, kt service install --client starts a worker with the computer.",
    "cluster.login.away": "Not connected: can be changed once it is back.",
    "cluster.login.gone": "Its files are gone. Switch it off and on again.",
  },
  "zh-TW": {
    "cluster.login.header": "登入後自動連回來",
    "cluster.login.choose": "每次登入那台電腦時，自己連回來",
    "cluster.login.chosen":
      "會立刻連上並在背景執行，不需要開著終端機。Linux 請在前面加 sudo，再執行它印出的啟用指令；之後會隨電腦啟動。",
    "cluster.login.linux": "在 Linux 上，kt service install --client 會讓工作節點隨電腦啟動。",
    "cluster.login.away": "目前沒有連線，連回來後才能更改。",
    "cluster.login.gone": "它的檔案不見了。關掉再打開一次就好。",
  },
  "zh-CN": {
    "cluster.login.header": "登录后自动连回来",
    "cluster.login.choose": "每次登录那台电脑时，自己连回来",
    "cluster.login.chosen":
      "会立刻连上并在后台运行，不需要开着终端。Linux 请在前面加 sudo，再运行它打印的启用命令；之后会随电脑启动。",
    "cluster.login.linux": "在 Linux 上，kt service install --client 会让 worker 随电脑启动。",
    "cluster.login.away": "目前没有连接，连回来后才能更改。",
    "cluster.login.gone": "它的文件不见了。关掉再打开一次就好。",
  },
  ja: {
    "cluster.login.header": "ログイン時に起動",
    "cluster.login.choose": "そのコンピューターにログインするたびに自動で接続する",
    "cluster.login.chosen":
      "すぐに接続し、ターミナルなしでバックグラウンドで動きます。Linux では先頭に sudo を付け、表示される有効化コマンドを実行してください。以後はコンピューターと一緒に起動します。",
    "cluster.login.linux":
      "Linux では kt service install --client でワーカーをコンピューターと一緒に起動できます。",
    "cluster.login.away": "接続されていません。戻ると変更できます。",
    "cluster.login.gone": "ファイルがなくなっています。一度オフにしてからオンにしてください。",
  },
  ko: {
    "cluster.login.header": "로그인할 때 시작",
    "cluster.login.choose": "그 컴퓨터에 로그인할 때마다 스스로 다시 연결",
    "cluster.login.chosen":
      "바로 연결되고 터미널 없이 백그라운드에서 실행됩니다. Linux에서는 앞에 sudo를 붙이고, 출력되는 활성화 명령을 실행하세요. 이후에는 컴퓨터와 함께 시작됩니다.",
    "cluster.login.linux":
      "Linux에서는 kt service install --client로 워커를 컴퓨터와 함께 시작할 수 있습니다.",
    "cluster.login.away": "연결되어 있지 않습니다. 다시 연결되면 바꿀 수 있습니다.",
    "cluster.login.gone": "파일이 없어졌습니다. 껐다가 다시 켜세요.",
  },
  de: {
    "cluster.login.header": "Startet bei Anmeldung",
    "cluster.login.choose": "Bei jeder Anmeldung an diesem Computer von selbst wieder verbinden",
    "cluster.login.chosen":
      "Er verbindet sich sofort und läuft im Hintergrund, ohne Terminal. Unter Linux setze sudo davor und führe den angezeigten enable-Befehl aus; dann startet er mit dem Computer.",
    "cluster.login.linux":
      "Unter Linux startet kt service install --client einen Worker mit dem Computer.",
    "cluster.login.away": "Nicht verbunden: lässt sich ändern, sobald er zurück ist.",
    "cluster.login.gone": "Seine Dateien fehlen. Schalte es aus und wieder ein.",
  },
}
