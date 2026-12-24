# AQUA ETERNAL 永恆之藍 ── 3D 珠寶商品攝影場景

![商品全景](preview/01_HERO.jpg)

祖母綠式切割海藍寶、鉑金四爪項鍊、深藍絲絨珠寶盒、水面與深海藍攝影棚，全部由 Blender Python 建成**可編輯的真實尺寸 3D 模型**。上圖為雲端 CPU 低取樣預覽，正式畫質請用自己的顯示卡渲染。

## 一鍵執行

1. 安裝 [Blender](https://www.blender.org/download/)：**5.2 LTS 或 5.3**（最低 4.5 LTS）。
2. 把整個 `AQUA_ETERNAL_V1` 資料夾解壓縮到電腦（不要直接在 ZIP 裡執行）。
3. 雙擊啟動檔：**Windows** `AQUA_ETERNAL_WINDOWS.bat`　／　**Mac** `AQUA_ETERNAL_MAC.command`

| 選單 | 內容 | 成品位置 |
|---|---|---|
| 1 開啟 3D 場景 | 切換鏡位、360° 觀看、編輯 | `AQUA_ETERNAL_V1.blend` |
| 2 快速預覽 | 五個鏡位 1280×720 | `output/preview` |
| 3 正式渲染（直接按 Enter） | 五個鏡位 4K、16-bit PNG | `output/final` |
| 4 360° 環繞 | 120 張 1080p＋可拖曳旋轉的網頁 | `output/360/view360.html` |
| 5 重建場景 | 套用新參數，原檔自動備份 | |

顯示卡會自動選用（RTX → OptiX、Mac → Metal）。已完成且場景沒改過的圖會略過，360° 中斷後再執行會接續。

**第一次被系統擋下時**
- Windows「已保護您的電腦」：按「其他資訊」→「仍要執行」。
- Mac「無法打開」：開啟「終端機」，輸入 `bash` 加一個空格，把 `AQUA_ETERNAL_MAC.command` 拖進視窗按 Enter。

## 五個鏡位

| 寶石微距 | 45度 |
|---|---|
| ![寶石微距](preview/02_MACRO.jpg) | ![45度](preview/03_45DEG.jpg) |
| **側面** | **珠寶盒特寫** |
| ![側面](preview/04_SIDE.jpg) | ![珠寶盒特寫](preview/05_BOX.jpg) |

## 在 Blender 裡操作

用選單 1 開啟，右側「AQUA ETERNAL」面板（沒看到就按 `N`）可以：

- **切換鏡位**：按按鈕，或拖曳時間軸 1–5 格。
- **360° 觀看**：按「360環繞」再按「播放」；或按住滑鼠中鍵自由旋轉視角。
- **即時渲染**：在視窗內直接看真實光影（絲絨纖維只在正式渲染時生成）。
- **鏡頭環繞、燈光環繞、盒蓋開合、景深、光圈**：直接拖曳數值。

改完按 `Ctrl+S`（Mac 為 `⌘S`）存檔，再執行選單 3，就會用你改過的場景渲染。

### 動畫用控制器

| 控制器 | 動作 |
|---|---|
| `CTRL_PRODUCT` | 旋轉 Z：整條項鍊 360°（101–220 格已設定好，首尾無縫） |
| `CTRL_PENDANT` | 旋轉：吊墜輕微擺動 |
| `CTRL_LID` | 旋轉 X：−110° 全開 → 0° 闔上 |
| `CTRL_BOX` | 珠寶盒位置與角度 |
| `CTRL_CAMERA_ORBIT` | 旋轉 Z：任一鏡位繞商品環行 |
| `CTRL_LIGHTS` | 旋轉 Z：燈光掃過商品 |

水面漣漪在 `AE_Water` 的修改器面板調整，101 格起自動流動。

## 改參數

用文字編輯器打開 `aqua_eternal.py`，修改最上方的 `CFG`，存檔後執行選單 5。

| 參數 | 意義 |
|---|---|
| `gem_length`、`gem_width` | 寶石尺寸（mm） |
| `gem_transmit` | 海藍寶顏色：光走 10 mm 後剩下的紅、綠、藍比例，紅越低越藍 |
| `gem_fire` | 色散火光 0–1（需 5.3；取樣要加數倍，海藍寶天然火光很弱，預設關閉） |
| `necklace_len`、`lid_open` | 項鍊總長（mm）、盒蓋角度 |
| `brand_en`、`brand_zh` | LOGO 文字 |
| `ripple_h`、`ripple_len` | 漣漪高度、波長（mm） |
| `pile_density` | 絲絨密度，顯示卡記憶體不足時調低 |

- **換徽章**：用自己的單色 SVG 取代 `assets/logo/emblem.svg`。
- **換字型**：放進 `assets/fonts`，改 `font_en`、`font_zh` 檔名。內附中文字型只收錄約 80 個珠寶常用字。
- **畫質**：`QUALITY` 內可改解析度、取樣上限、雜訊門檻。
- 改過造型後可檢查模型：`blender -b AQUA_ETERNAL_V1.blend -P tests/verify_scene.py`

## 常見問題

- **第一次渲染停在 Loading render kernels**：顯示卡正在編譯核心，只有第一次會這樣。
- **顯示「渲染裝置：CPU」**：更新顯示卡驅動程式後重開。
- **找不到 Blender**：依畫面提示把 Blender 拖進視窗，之後會記住。
- **直接雙擊 .blend 沒有面板**：面板由選單 1 載入；鏡位仍可用時間軸 1–5 格切換。

指令範例（單拍寶石微距、指定解析度與取樣）：

```
blender -b --factory-startup -P aqua_eternal.py -- still --cams 2 --res 1920x1080 --samples 512
```

## 檔案

```
aqua_eternal.py               主程式（建模、材質、燈光、攝影機、渲染）
AQUA_ETERNAL_WINDOWS.bat      Windows 啟動檔（呼叫 tools/launcher.ps1）
AQUA_ETERNAL_MAC.command      Mac 啟動檔
assets/logo                   徽章 SVG、品牌 LOGO（SVG／透明 PNG）
assets/fonts                  Cinzel、Noto Serif TC 子集（SIL OFL，可商用）
assets/view360_template.html  360° 網頁樣板
tests/verify_scene.py         模型檢查
```
