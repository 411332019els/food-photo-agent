# Discord Bot 設定步驟

這份文件教你在 Discord Developer Portal 建立 bot、打開必要設定、拿到 bot token，再把 bot 邀進你自己的 Server。

> 請先完成 [discord-server-setup.md](discord-server-setup.md)，你要先有自己的 Server。
> Developer Portal **只有英文介面**，以下按鈕名稱照畫面上的英文寫。

---

> ## 🚨 先讀這段：bot token 是密碼
>
> 等一下拿到的 **bot token**（一長串英數字）等於這個 bot 的**帳號＋密碼**。拿到 token 的人可以假冒你的 bot，讀它看得到的所有訊息、亂發訊息。
>
> - ❌ **絕對不能貼給任何人**，包括同學、老師、助教
> - ❌ **絕對不能貼進和 Claude 的對話**（包括這個 Claude Code 視窗）
> - ❌ **絕對不能 commit 進 git**，也不能放上 GitHub
> - ❌ 不要截圖、不要貼到 LINE 或 Discord
> - ✅ **只能放在**專案資料夾裡的 `.env` 檔（已列在 `.gitignore`，不會被 commit）
>
> 不小心外流了怎麼辦？馬上照第三節的步驟按 **Reset Token** 重新產生，舊的 token 會立刻失效。

---

## 一、建立 application 和 bot

1. 用瀏覽器打開 https://discord.com/developers/applications ，用你的 Discord 帳號登入。
2. 點右上角藍色的 **「New Application」**。
3. 「NAME」輸入 bot 的名字，例如 `食物熱量小幫手`。這就是之後頻道裡顯示的 bot 名字。
4. 勾選下方的同意條款方框，點 **「Create」**。
5. 進到這個 application 的設定頁。左邊有一排選單：General Information、Installation、OAuth2、**Bot**…

現在的 Discord 會自動幫每個 application 建好 bot，不用另外按「Add Bot」。

---

## 二、打開 Message Content Intent（一定要做）

1. 左邊選單點 **「Bot」**。
2. 往下捲，找到 **「Privileged Gateway Intents」** 這一區，裡面有三個開關。
3. 把 **「MESSAGE CONTENT INTENT」** 打開（開關變藍色）。另外兩個（PRESENCE、SERVER MEMBERS）**不用開**。
4. 畫面最下面跳出一條提示，點綠色的 **「Save Changes」**。**沒按這個不會存**。

### 為什麼一定要開？
Discord 預設**不讓 bot 看到訊息內容**。沒開這個設定時，bot 收到的訊息：
- **文字是空的**：看不到同學在照片旁打的「只吃了一半」。需求第 4 題要求把文字當提示，這就做不到了
- **附件也是空的**：根本拿不到照片，整個 agent 都不會動

所以這個開關沒開，agent 會完全沒反應，而且不會報錯，很難發現。

> 你的 bot 只加入少於 100 個 Server，不需要 Discord 審核，直接打開就能用。

---

## 三、拿到 bot token

1. 一樣在左邊 **「Bot」** 頁，最上面「TOKEN」那一區，點 **「Reset Token」**。
2. 跳出確認視窗，點 **「Yes, do it!」**。
3. 如果你的帳號有開雙重驗證，會要你輸入**驗證碼**或**密碼**，照著輸入。
4. 畫面出現一長串 token，**只會顯示這一次**。點旁邊的 **「Copy」**。
5. **馬上**照下面第四節把它貼進 `.env`，不要貼到其他任何地方。

離開這個頁面之後就看不到 token 了。忘了或弄丟的話，再按一次 Reset Token 產生新的即可，舊的會失效。

---

## 四、把 token 存進 `.env`（Windows）

1. 打開 **記事本**（開始功能表搜尋「記事本」）。
2. 輸入以下四行（跟專案裡的 `.env.example` 一樣）。前兩行 `=` 後面換成你的 token 和第一份文件拿到的頻道 ID，**等號兩邊不要有空白、不要加引號**；後兩行照抄：
   ```
   DISCORD_TOKEN=這裡按Ctrl+V貼上token
   CHANNEL_ID=這裡貼上頻道ID數字
   CLAUDE_MODEL=haiku
   DATA_DIR=./data
   ```
3. 點上方選單 **「檔案」→「另存新檔」**。
4. 存檔視窗裡：
   - 位置選到 **`C:\projects\food-photo-agent`**（專案資料夾本身，不是 `docs`）
   - **「存檔類型」改成「所有檔案 (\*.\*)」** ← 這步很重要，不改的話會存成 `.env.txt`，程式讀不到
   - 「檔案名稱」輸入 **`.env`**
   - 「編碼」選 **UTF-8**
   - 點 **「存檔」**

### 確認存對了
1. 打開檔案總管，到 `C:\projects\food-photo-agent`。
2. 上方點 **「檢視」→「顯示」→ 勾選「副檔名」**，才看得到完整檔名。
3. 應該看到一個叫 **`.env`** 的檔案，而**不是** `.env.txt`。如果是 `.env.txt`，在檔案上按右鍵 →「重新命名」，把 `.txt` 刪掉。
4. 確認它不會被 commit：在 Claude Code 裡請 Claude 執行 `git status`（或自己在專案資料夾的終端機執行），清單裡**不應該出現 `.env`**。

---

## 五、（建議）把 bot 設成私人，只有你能邀請

預設狀態下，**任何拿到邀請連結的人**都能把你的 bot 加進他們的 Server，消耗你的資源。建議關掉：

1. 左邊選單點 **「Installation」**。
2. 「Install Link」那一欄的下拉選單，改成 **「None」**，點 **「Save Changes」**。
   - 這步要先做，不然下一步會出現錯誤訊息「Private application cannot have a default authorization link」
3. 左邊選單點 **「Bot」**，找到 **「PUBLIC BOT」**，把開關**關掉**，點 **「Save Changes」**。

關掉之後，只有你自己（application 的擁有者）能把 bot 邀進 Server。

---

## 六、產生邀請連結，把 bot 邀進你的 Server

### 6-1. 產生連結
1. 左邊選單點 **「OAuth2」**。
2. 往下捲到 **「OAuth2 URL Generator」**。
3. 「SCOPES」那一大片勾選框裡，只勾 **`bot`**。
4. 勾完後，下面會多出 **「BOT PERMISSIONS」**。只勾以下 4 個：

   | 要勾的權限 | 位置（欄） | agent 用來做什麼 |
   |-----------|-----------|-----------------|
   | **View Channels** | GENERAL PERMISSIONS | 看得到 `# food-log` 頻道 |
   | **Send Messages** | TEXT PERMISSIONS | 回覆結果 |
   | **Read Message History** | TEXT PERMISSIONS | 用「回覆那則訊息」的方式回覆 |
   | **Add Reactions** | TEXT PERMISSIONS | 在訊息加上 ⏳ |

   > ❌ **不要勾 Administrator**。bot 只需要這 4 個權限，給太多的話，token 外流時損害會更大。

5. 最下面「INTEGRATION TYPE」選 **「Guild Install」**。
6. 最下面「GENERATED URL」，點右邊的 **「Copy」**。

> 這條邀請連結**不是機密**，裡面沒有 token。不過它只是給你自己用的，不需要給同學。

### 6-2. 用連結邀請 bot
1. 開一個新的瀏覽器分頁，**貼上剛複製的連結**，按 Enter。
2. 「ADD TO SERVER」下拉選單，選你在第一份文件建立的 Server（例如 `食物紀錄小組`）。
   - 下拉選單沒有你的 Server？代表你不是那個 Server 的擁有者／管理員，請確認登入的是同一個 Discord 帳號。
3. 點 **「Continue（繼續）」**。
4. 確認畫面會列出剛剛勾的 4 個權限，點 **「Authorize（授權）」**。
5. 可能會跳出「我不是機器人」驗證，照著點。
6. 看到「Authorized」就成功了。

### 6-3. 確認 bot 已經在 Server 裡
1. 回到 Discord App，打開你的 Server。
2. 看**右邊的成員清單**（沒看到的話，點右上角的 👥 人像圖示），應該會看到你的 bot，名字旁邊有 **「APP」** 標籤。
3. 這時 bot 會顯示**離線**（灰色），這是正常的。等之後啟動 agent 程式，它才會變成上線（綠色）。

---

## 完成後你會有

- [ ] 一個 Discord application / bot
- [ ] **MESSAGE CONTENT INTENT 已打開**並按了 Save Changes
- [ ] bot token 已經存進 `C:\projects\food-photo-agent\.env`，**沒有貼到其他任何地方**
- [ ] `.env` 裡也有 `CHANNEL_ID`
- [ ] `git status` 看不到 `.env`
- [ ] bot 已加入你的 Server（成員清單裡有，目前顯示離線）

---

## 常見問題

**Q：bot 上線了，但傳照片完全沒反應？**
最常見的原因是 Message Content Intent 沒開，或開了但沒按 Save Changes。回第二節檢查。

**Q：我不小心把 token 貼出去了（對話、LINE、GitHub…）？**
1. 馬上回 Developer Portal →「Bot」→ **Reset Token** → 產生新的
2. 用新的 token 更新 `.env`
3. 如果是 commit 進 git，光刪掉檔案沒用，舊 token 還在 git 歷史裡。不過只要第 1 步重設過，舊 token 就已經失效了

**Q：`# food-log` 後來改成私人頻道，bot 就沒反應了？**
私人頻道要手動讓 bot 進去：對 `# food-log` 按右鍵 →「編輯頻道（Edit Channel）」→「權限（Permissions）」→「新增成員或身分組（Add members or roles）」→ 選你的 bot → 確認它有 View Channels、Send Messages、Read Message History、Add Reactions。
