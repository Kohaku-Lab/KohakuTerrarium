"""Why a place is not reached, in the languages of the terminal; the page has words of its
own (``locales/machines/worksAt.js``).

The translations are in the order of the other tables: zh-TW, zh-CN, ja, ko, de.
"""

WORDS = {
    "{host} shows another key than before. If you did not set it up anew, somebody may "
    "stand between; type the command below to read more": (
        "{host} 的金鑰和以前不一樣。如果不是你重灌過，可能有人從中攔截；輸入下面的指令看細節",
        "{host} 的密钥和以前不一样。如果不是你重装过，可能有人从中拦截；输入下面的命令看细节",
        "{host} のキーが以前と違います。入れ直していないなら、誰かが間にいるかもしれません。下のコマンドで詳しく分かります",
        "{host}의 키가 전과 다릅니다. 새로 설치하지 않았다면 누군가 중간에 있을 수 있습니다. 아래 명령으로 자세히 보세요",
        "{host} zeigt einen anderen Schlüssel als früher. Hast du es nicht neu aufgesetzt, steht vielleicht jemand dazwischen; der Befehl unten zeigt mehr",
    ),
    "Your computer does not know {host} yet. Type the command below once in a terminal "
    "and say yes to its key": (
        "這台電腦第一次連到 {host}。請在終端機輸入一次下面的指令，並對它的金鑰回答 yes",
        "这台电脑第一次连到 {host}。请在终端输入一次下面的命令，并对它的密钥回答 yes",
        "このコンピューターは {host} に初めてつながります。下のコマンドを一度ターミナルで実行し、キーに yes と答えてください",
        "이 컴퓨터는 {host}에 처음 연결합니다. 터미널에서 아래 명령을 한 번 입력하고 키에 yes라고 답하세요",
        "Dieser Computer kennt {host} noch nicht. Gib den Befehl unten einmal in ein Terminal ein und bestätige den Schlüssel mit yes",
    ),
    "Your key for {host} is locked. Type the command below in a terminal, or add the key "
    "to your SSH agent": (
        "你連 {host} 的金鑰還鎖著。請在終端機輸入下面的指令，或把金鑰交給 ssh-agent",
        "你连 {host} 的密钥还锁着。请在终端输入下面的命令，或把密钥交给 ssh-agent",
        "{host} 用のキーがロックされています。下のコマンドをターミナルで実行するか、キーを ssh-agent に加えてください",
        "{host}용 키가 잠겨 있습니다. 터미널에서 아래 명령을 입력하거나 키를 ssh-agent에 추가하세요",
        "Dein Schlüssel für {host} ist gesperrt. Gib den Befehl unten in ein Terminal ein oder lege den Schlüssel in deinen ssh-agent",
    ),
    "{host} does not let you in with a key. KT asks for no password: put your key there "
    "with the command below": (
        "用金鑰登不進 {host}。KT 不會問密碼：請用下面的指令把你的金鑰放過去",
        "用密钥登不进 {host}。KT 不会问密码：请用下面的命令把你的密钥放过去",
        "{host} にキーで入れません。KT はパスワードを尋ねません。下のコマンドで自分のキーを置いてください",
        "{host}에 키로 들어갈 수 없습니다. KT는 암호를 묻지 않습니다. 아래 명령으로 키를 넣으세요",
        "{host} lässt dich nicht mit einem Schlüssel hinein. KT fragt nach keinem Passwort: lege deinen Schlüssel mit dem Befehl unten dort ab",
    ),
    "There is no computer with the name {host}": (
        "找不到叫 {host} 的電腦",
        "找不到叫 {host} 的电脑",
        "{host} という名前のコンピューターはありません",
        "{host}라는 이름의 컴퓨터가 없습니다",
        "Es gibt keinen Computer namens {host}",
    ),
    "{host} does not answer": (
        "{host} 沒有回應",
        "{host} 没有回应",
        "{host} が応答しません",
        "{host}이(가) 응답하지 않습니다",
        "{host} antwortet nicht",
    ),
    "There is no ssh on the computer KT runs on": (
        "KT 所在的電腦沒有 ssh",
        "KT 所在的电脑没有 ssh",
        "KT が動いているコンピューターに ssh がありません",
        "KT가 실행되는 컴퓨터에 ssh가 없습니다",
        "Auf dem Computer, auf dem KT läuft, fehlt ssh",
    ),
    "There is no container {name}": (
        "沒有叫 {name} 的容器",
        "没有叫 {name} 的容器",
        "{name} というコンテナーはありません",
        "{name}라는 컨테이너가 없습니다",
        "Es gibt keinen Container {name}",
    ),
    "The container {name} does not run": (
        "容器 {name} 沒有在執行",
        "容器 {name} 没有在运行",
        "コンテナー {name} は動いていません",
        "컨테이너 {name}이(가) 실행 중이 아닙니다",
        "Der Container {name} läuft nicht",
    ),
    "Docker is not installed on this computer. Get it at https://docker.com": (
        "這台電腦沒有安裝 Docker。請到 https://docker.com 下載",
        "这台电脑没有安装 Docker。请到 https://docker.com 下载",
        "このコンピューターに Docker がありません。https://docker.com から入れてください",
        "이 컴퓨터에 Docker가 없습니다. https://docker.com에서 받으세요",
        "Docker ist auf diesem Computer nicht installiert. Es gibt es unter https://docker.com",
    ),
    "Docker does not run. Start Docker Desktop, or the docker service": (
        "Docker 沒有在執行。請開啟 Docker Desktop 或 docker 服務",
        "Docker 没有在运行。请打开 Docker Desktop 或 docker 服务",
        "Docker が動いていません。Docker Desktop か docker サービスを起動してください",
        "Docker가 실행 중이 아닙니다. Docker Desktop이나 docker 서비스를 켜세요",
        "Docker läuft nicht. Starte Docker Desktop oder den docker-Dienst",
    ),
    "{name} does not call KT now. Paste the line there again": (
        "{name} 現在沒有連到 KT。請在那邊重新貼上那一行",
        "{name} 现在没有连到 KT。请在那边重新粘贴那一行",
        "{name} は今 KT につながっていません。そこにもう一度行を貼り付けてください",
        "{name}은(는) 지금 KT에 연결되어 있지 않습니다. 그곳에 줄을 다시 붙여 넣으세요",
        "{name} ist gerade nicht mit KT verbunden. Füge die Zeile dort erneut ein",
    ),
    "The other computer runs {system}; a creature can work on Linux and macOS": (
        "那台電腦是 {system}；生物可以在 Linux 和 macOS 上工作",
        "那台电脑是 {system}；生物可以在 Linux 和 macOS 上工作",
        "そのコンピューターは {system} です。クリーチャーが作業できるのは Linux と macOS です",
        "그 컴퓨터는 {system}입니다. 크리처는 Linux와 macOS에서 작업할 수 있습니다",
        "Auf dem anderen Computer läuft {system}; eine Kreatur kann unter Linux und macOS arbeiten",
    ),
    "There is no Python 3.10 or newer there, and KT could not fetch one: {error}": (
        "那邊沒有 Python 3.10 以上的版本，KT 也抓不到：{error}",
        "那边没有 Python 3.10 以上的版本，KT 也下载不到：{error}",
        "そこに Python 3.10 以降がなく、KT も取得できませんでした：{error}",
        "그곳에 Python 3.10 이상이 없고 KT도 받지 못했습니다: {error}",
        "Dort fehlt Python 3.10 oder neuer, und KT konnte keines holen: {error}",
    ),
}
