#!/bin/bash
# AQUA ETERNAL 永恆之藍 ── macOS 一鍵啟動（雙擊即可）
# 也可帶參數略過選單：open / preview / final / 360 / rebuild
cd "$(dirname "$0")" || exit 1
ROOT="$PWD"
SCRIPT="$ROOT/aqua_eternal.py"
BLEND="$ROOT/AQUA_ETERNAL_V1.blend"
MEMO="$ROOT/blender_path.txt"

version_of() { "$1" --version 2>/dev/null </dev/null | awk '/^Blender [0-9]/ {print $2; exit}'; }

# 可接受 Blender.app 或執行檔本身
resolve() {
  if [ -d "$1" ]; then printf '%s\n' "${1%/}/Contents/MacOS/Blender"; else printf '%s\n' "$1"; fi
}

find_blender() {
  local p
  for p in "$(head -n 1 "$MEMO" 2>/dev/null)" "$BLENDER"; do          # 自己指定的路徑優先
    [ -n "$p" ] && p="$(resolve "$p")" && [ -x "$p" ] && { printf '%s\n' "$p"; return; }
  done
  {
    ls -d /Applications/Blender*.app /Applications/*/Blender*.app "$HOME"/Applications/Blender*.app \
      "$HOME/Library/Application Support/Steam/steamapps/common/Blender/Blender.app" 2>/dev/null
    mdfind "kMDItemCFBundleIdentifier == 'org.blenderfoundation.blender'" 2>/dev/null | grep -vE '/\.Trash/|^/Volumes/'
  } | sort -u | while IFS= read -r app; do                              # 其餘挑版本最新的
    p="$(resolve "$app")"
    [ -x "$p" ] && printf '%s\t%s\n' "$(version_of "$p")" "$p"
  done | sort -t . -k1,1n -k2,2n -k3,3n | tail -n 1 | cut -f 2-
}

aqua() {  # 背景執行；caffeinate 讓長時間渲染時 Mac 不會睡眠
  local awake=()
  command -v caffeinate >/dev/null && awake=(caffeinate -i)
  "${awake[@]}" "$BIN" -b --factory-startup --python-exit-code 1 -P "$SCRIPT" -- "$@" && return 0
  echo "  執行失敗，原因請看上方訊息。"
  return 1
}

run() {
  case "$1" in
    open)
      [ -f "$BLEND" ] || aqua build || return 1
      open -n -a "${BIN%/Contents/MacOS/*}" --args "$BLEND" -P "$SCRIPT" -- open &&
        echo "  Blender 開啟中：右側 AQUA ETERNAL 面板可切換鏡位。" ;;
    preview) aqua still --quality preview && open "$ROOT/output/preview" ;;
    final)   aqua still --quality final && open "$ROOT/output/final" ;;
    360)     aqua turntable && open "$ROOT/output/360/view360.html" ;;
    rebuild) aqua build --rebuild ;;
    *)       echo "  沒有這個選項：$1（可用 open / preview / final / 360 / rebuild）"; return 1 ;;
  esac
}

BIN="$(find_blender)"
if [ -z "$BIN" ]; then
  echo
  echo "  找不到 Blender。請到 https://www.blender.org/download/ 安裝（免費），再重新執行。"
  echo "  若已安裝在其他位置：把 Blender.app 拖進這個視窗，按 Enter。"
  read -r -p "  直接按 Enter 則開啟下載網頁：" p
  p="${p//\\/}"; p="${p%"${p##*[![:space:]]}"}"                         # 去掉拖曳產生的跳脫字元與尾端空白
  if [ -n "$p" ] && [ -x "$(resolve "$p")" ]; then
    printf '%s\n' "$p" > "$MEMO"; BIN="$(resolve "$p")"
  else
    open "https://www.blender.org/download/"; exit 1
  fi
fi
VERSION="$(version_of "$BIN")"
if ! printf '%s\n' "$VERSION" | awk -F . '{exit !($1 > 4 || ($1 == 4 && $2 >= 5))}'; then
  echo "  目前的 Blender 是 ${VERSION:-未知版本}，本專案需要 4.5 以上（建議 5.2 LTS 或更新）：https://www.blender.org/download/"
  exit 1
fi

if [ -n "$1" ]; then run "$1"; exit; fi

while true; do
  cat <<MENU

  AQUA ETERNAL 永恆之藍    Blender $VERSION
  ────────────────────────────────────────
   1  開啟 3D 場景（切換鏡位、360° 觀看、編輯）
   2  快速預覽　五個鏡位 1280×720
   3  正式渲染　五個鏡位 4K
   4  360° 環繞　120 張＋網頁檢視器（可中斷後接續）
   5  重建場景　套用新參數，原檔自動備份
   0  離開
MENU
  read -r -p "  輸入數字後按 Enter（直接按 Enter = 3 正式渲染）：" pick || exit 0
  case "$pick" in
    1) run open ;; 2) run preview ;; 3|"") run final ;; 4) run 360 ;; 5) run rebuild ;; 0) exit 0 ;;
  esac
done
