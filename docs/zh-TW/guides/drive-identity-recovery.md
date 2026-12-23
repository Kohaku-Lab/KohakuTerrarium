---
title: 工作階段停止後恢復 Drive 的身分
summary: 停止工作階段時 Drive 與 goal 會保留什麼，以及怎麼把失去擁有者的 goal 還給它的生物。
tags:
  - guides
  - drive
  - sessions
---

# 工作階段停止後恢復 Drive 的身分

停止 Studio 工作階段會卸載它的整張圖，並保留存下的生物 ID、圖 ID、頻道，以及 Drive 的擁有者、範圍、指派與生命週期狀態。明確移除生物則是刪除，依一般規則使 Drive 失去擁有者或指派。Studio 與 laboratory worker 接上工作階段時，也會先綁定 Drive 的儲存再回傳，包括接上之前在記憶體裡建立的記錄。

worker 上的卸載可以用同一個圖 ID 與存下的工作階段路徑重試。逾時不代表 worker 還在執行：休眠標記會留著，直到重試確認已卸載。控制端與 worker 都必須支援卸載操作；沒有這個操作的 worker 會回傳錯誤，不會退回逐隻移除生物的做法。

本機卸載在移除成員之前失敗時，引擎會恢復 Drive 管理，並重新啟動先前在執行的生物；明確停止的生物保持停止。恢復失敗或同時發生的拓樸改變會明確回報；處理那個失敗之後，再停止一次或明確重新啟動工作階段。被中斷的回合不會回復，Drive 的恢復保持至少一次的送達語意。

## 失去擁有者的 goal

恢復時不會猜測失去擁有者的 Drive 屬於哪隻生物。畫面上從擁有者到指派對象的箭頭不是身分變動的記錄。只有名稱相同並不夠，尤其是多隻生物共用一份設定時。修復之前，先從存下的工作階段與它的即時圖 manifest 確認舊的與目前的 ID。

儲存庫裡有一個離線、一次修復一個 Drive 的工具。從安裝在目前 Python 環境的 checkout 執行它。先停止工作階段，並確認沒有程序持有它的寫入鎖。預覽：

```sh
python scripts/repair_drive_identity.py --session /path/run.kohakutr \
  --drive-id DRIVE_ID --old-creature-id OLD_ID --creature-id CURRENT_ID
```

預覽是唯讀的。檢查擁有者、範圍、指派、狀態與 revision。轉移擁有者是另一件事：只有舊生物真的擁有這項承諾時，才在預覽與套用時都加上 `--transfer-owner`。套用剛才預覽的那個 revision：

```sh
python scripts/repair_drive_identity.py --session /path/run.kohakutr \
  --drive-id DRIVE_ID --old-creature-id OLD_ID --creature-id CURRENT_ID \
  --transfer-owner --expected-revision REVISION --apply
```

套用時會取得工作階段的寫入鎖，並把兩個 SQLite 資料庫（包括已提交的 WAL 資料）備份到 `drive-repair-backups/`。它在一個交易裡修改身分欄位，以新的生命週期 epoch 擋下過時的送達，並寫下稽核記錄。狀態與狀態原因、建立者與來源範圍都保留。對已完成的修復再執行一次，不會再改動記錄。

blocked 與 paused 的 goal 仍是 blocked 與 paused。用一般的 Drive 控制明確恢復之前，先檢查它們先前的嘗試：送達是至少一次，已接受的嘗試可能已經產生副作用。這個工具不會啟動引擎，也不會執行 goal。

已結束的 goal、不存在的目標、互相衝突的範圍／指派，以及舊生物仍然存在的對應，都會被拒絕。沒有 manifest 的舊工作階段必須先**以副本**恢復，並停用 Drive 送達；停止它，讓目前的 manifest 存下來，然後再確認一次對應。證據不足，或圖的範圍與指派不一致時，不要動那筆記錄，留待人工調查。不要只憑名稱就清除 blocked 的原因或啟用失去擁有者的 Drive。

要回復時，保持工作階段停止，並從同一個備份目錄還原兩個檔案。執行期打開任何一個資料庫時，不要替換它們。
