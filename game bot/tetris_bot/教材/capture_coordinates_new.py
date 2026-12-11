import ctypes
import sys
import time

# 強制統一 Windows DPI 座標系，確保量測與截圖位置完全一致
if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()

# Windows API 虛擬鍵碼
VK_CONTROL = 0x11
VK_LBUTTON = 0x01  # 改用滑鼠左鍵，避免觸發瀏覽器右鍵選單


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


user32 = ctypes.windll.user32


def is_key_pressed(vk_code: int) -> bool:
    return (user32.GetAsyncKeyState(vk_code) & 0x8000) != 0


def get_cursor_pos() -> tuple[int, int]:
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return (pt.x, pt.y)


def main():
    positions: list[tuple[int, int]] = []
    was_pressed = False

    print("=== 俄羅斯方塊座標量測工具 (免安裝套件版) ===", flush=True)
    print("操作方式：按住 Ctrl + 滑鼠左鍵 記錄座標", flush=True)
    print("建議依序點擊以下 4 個點：", flush=True)
    print("  第 1 點：盤面「內側」左上角", flush=True)
    print("  第 2 點：盤面「內側」右上角", flush=True)
    print("  第 3 點：NEXT 第一顆方塊的左上角", flush=True)
    print("  第 4 點：NEXT 第一顆方塊的右下角", flush=True)
    print("量完後，回到此視窗按 Ctrl + C 結束並產生設定碼。\n", flush=True)

    try:
        while True:
            combo_pressed = is_key_pressed(VK_CONTROL) and is_key_pressed(VK_LBUTTON)

            # 偵測按下的瞬間（防止按住不放時連續重複記錄）
            if combo_pressed and not was_pressed:
                pos = get_cursor_pos()
                positions.append(pos)
                print(f"已記錄第 {len(positions)} 點: {pos}", flush=True)

            was_pressed = combo_pressed
            time.sleep(0.02)

    except KeyboardInterrupt:
        print("\n量測結束，結果如下：\n", flush=True)
    finally:
        if len(positions) >= 4:
            # 自動將前兩點的 Y 軸取平均，避免手抖造成 1~2 像素的高低差
            avg_top_y = round((positions[0][1] + positions[1][1]) / 2)
            tl = (positions[0][0], avg_top_y)
            tr = (positions[1][0], avg_top_y)
            ntl = positions[2]
            nbr = positions[3]

            print("--- 請直接複製以下 4 行貼回機器人主程式 ---", flush=True)
            print(f"BOARD_TOP_LEFT = {tl}", flush=True)
            print(f"BOARD_TOP_RIGHT = {tr}", flush=True)
            print(f"NEXT_TOP_LEFT = {ntl}", flush=True)
            print(f"NEXT_BOTTOM_RIGHT = {nbr}", flush=True)
            print("------------------------------------------", flush=True)
        else:
            print(f"目前只記錄了 {len(positions)} 個點（需要 4 個點才能自動產生設定碼）：", flush=True)
            for idx, p in enumerate(positions, 1):
                print(f"  {idx}. {p}", flush=True)


if __name__ == "__main__":
    main()