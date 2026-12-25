# 骨架、匯出、換裝規格、檢查

> 上游专项参考。先读[本库接入](../procedures/characters/dollkit.md)与[验收](../acceptance/dollkit.md)。命令从本 Skill 的 scripts/dollkit 运行，输出到独立任务目录。修复只在副本执行。

## 骨架

- 全部部件用同一副骨架、同一個骨頭順序。這是換裝系統能把任何部件掛上去的前提，`check.py` 會驗證。
- 身體用人形慣用名：Hips、Spine、Chest、Neck、Head、LeftShoulder、LeftUpperArm、LeftLowerArm、LeftHand、手指、LeftUpperLeg、LeftLowerLeg、LeftFoot、LeftToes，右側 Right 開頭。引擎可以自動對應。
- 會飄的東西另做骨鏈（`Skeleton.chain`，kind 是 sway）：側髮、後髮、馬尾、披風、裙子一圈 8 條、飾帶、蝴蝶結。引擎接彈簧骨就會動。做法與節數見 `motion.md`。
- 姿勢照原圖，通常是 A 字。不要為了綁骨改成 T 字，衣服的皺褶是照原姿勢垂的。

## 權重

- 每點最多 4 根骨頭，總和為 1，`Weights.done()` 會處理。
- **身體、衣服、裡布從同一支函式算**，不要各寫各的，否則一動就穿模。
- 接縫兩側的權重要一樣：手臂和手、衣身和袖子、褲管和褲管。
- 沿著骨鏈用高度分段混合（`chain`）；四肢先用 `nearest` 起頭，再針對肘、膝、腋下調整。
- 腋下最難。範例的做法：袖攏那一圈是手臂和軀幹各半，往手臂方向漸漸變成全手臂，往軀幹方向漸漸變成零。接近領口的地方不要給手臂，否則抬手會把領子扯歪。
- 只看「離手臂骨頭多近」的自動權重，會把垂在手臂下的披風、衣襬也算給手臂，手一抬就被帶起來。用部件和高度限制它。
- 頭部以上（臉、頭髮、眼鏡、帽子）整件給 Head，除非是會飄的部分。
- 五官各有骨頭時，掛在 Head 底下。

## 部件規格 manifest.json

`Doll.item(id, label, slot, objects, hides, worn)`：

- `slot`：同一個欄位一次只能穿一件。
- `hidesWhenWorn`：穿上時要關掉的物件，例如手套關掉手、短靴關掉腳。
- `wornByDefault`：`worn=False` 的是備用件，有自己的 GLB，但不在整身檔裡。
- 內搭屬於素體，只在外衣脫下時顯示。
- 表情也放進規格：眼睛是切換物件，嘴巴是換貼圖。

引擎端的做法：載入素體的骨架，把每件 GLB 的網格綁到同名的骨頭，再依 `hidesWhenWorn` 關掉被蓋住的物件。遊戲裡可以合併成較少的繪製次數，但可編輯檔一定保留分件。

## 檢查

```bash
bash run.sh check.py 輸出資料夾 --layers "Cape>Shirt,Skirt>Petticoat,Shirt>Body" --poses poses.json
```

- 骨頭順序、權重、貼圖、壞法線、`manifest.json` 的路徑。
- `--layers` 外層>裡層：每個姿勢下，外層有沒有點跑進裡層。頭髮的根部、貼著皮膚的髮束邊緣本來就會埋進去，看位置判斷。裡布的材質名稱要含 `Lining` 或 `Inner`，才會被排除；忘了排除會算出一堆假的，或把真的蓋過去。
- `poses.json` 至少放手臂抬起、手臂往前、彎腰、手肘彎曲、抬腿。
- `--model 輕量版.glb` 改查別的檔。
- 有 Node 的話，再用 Khronos 的 `gltf-validator` 驗一次。
- 最後重新打開 `.blend`、重新匯入 GLB 與 FBX 各算一張圖。檔案存得出來不代表貼圖有打包。

`compare.py` 和 `turntable.py` 預設用 Cycles 低取樣，不需要顯示卡，一組圖約數秒到半分鐘。要給人看的圖加 `--samples 64`。
