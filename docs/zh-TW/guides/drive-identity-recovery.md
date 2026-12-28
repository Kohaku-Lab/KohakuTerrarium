---
title: 把 Drive 還給它的生物
summary: 停掉對話時 Drive 留下什麼，以及 Drive 找不到主人時怎麼還給它的生物。
tags:
  - guides
  - drive
  - sessions
---

# 把 Drive 還給它的生物

這一頁給 KT 開著 [Drive](goal.md)、卻發現有一個沒有任何生物在做的人：停掉對話時留下什麼，以及怎麼把這樣的 Drive 還給它的生物。

停掉對話時，KT 把整張圖卸下，但留著生物和圖的 ID、頻道，以及每個 Drive 的擁有者、範圍、指派和狀態。移除生物才是真的刪掉，它的 Drive 會變成沒有擁有者或沒有指派對象。接上對話時也會先接好 Drive 的儲存，接上之前在記憶體裡建的也算。

worker 上卸下失敗時，可以用同一個圖 ID 和對話路徑再試。逾時不代表 worker 還在跑：確認卸掉之前，它會保留休眠標記。主機和 worker 都要支援這個操作；太舊的 worker 回傳錯誤，不會改成一隻一隻移除生物。

本機上，移除成員之前就失敗的話，引擎讓 Drive 繼續，並把剛才在跑的生物重新啟動；你自己停掉的不啟動。連這也失敗，或同時圖改過，會直接告訴你；處理好後再停一次，或重開對話。被中斷的那一輪不重做，Drive 之後的事件仍然至少送一次。

<a id="失去擁有者的-drive"></a>

## 沒有擁有者的 Drive

接著做時，KT 不會猜沒有擁有者的 Drive 是誰的。只看名稱一樣不夠，尤其好幾隻生物用同一份設定時。修之前先從存下的對話和它的圖 manifest 確認舊 ID 和現在的 ID。

原始碼裡有一個工具，在對話停著時一次修一個 Drive。請從你裝進 Python 環境的那份原始碼跑。先停掉對話，確認沒有程式在用它的檔案。先看看會改什麼：

```sh
python scripts/repair_drive_identity.py --session /path/run.kohakutr \
  --drive-id DRIVE_ID --old-creature-id OLD_ID --creature-id CURRENT_ID
```

這一步什麼都不改。檢查擁有者、範圍、指派、狀態和 revision。換擁有者要另外指定：只有舊生物真的擁有這件事時，才在這一步和下一步都加 `--transfer-owner`。確認後，對剛才看到的 revision 執行：

```sh
python scripts/repair_drive_identity.py --session /path/run.kohakutr \
  --drive-id DRIVE_ID --old-creature-id OLD_ID --creature-id CURRENT_ID \
  --transfer-owner --expected-revision REVISION --apply
```

它先鎖住對話，把兩個資料庫備份到 `drive-repair-backups/`，一次改好所有身分欄位、擋掉過時事件並留下紀錄。狀態、原因和建立者不變。已經修好的再跑一次不會有任何改變。

卡住或暫停的 Drive 修完還是一樣。讓它繼續前先看上次做到哪：可能做了一部分。這個工具不啟動引擎，也不執行 Drive。

已結束的 Drive、不存在的目標、互相矛盾的範圍和指派，以及舊生物還在的情況都會拒絕。沒有 manifest 的舊對話，請先用**一份複本**接著做並關掉 Drive；再停掉它讓現在的 manifest 存下來，重新確認。證據不夠，或範圍和指派對不起來時，別動它，留給人看。不要只憑名稱就讓卡住或沒有擁有者的 Drive 繼續。

要改回去時讓對話停著，從同一個備份資料夾還原兩個檔案。有程式開著任一資料庫時不要換掉它。
