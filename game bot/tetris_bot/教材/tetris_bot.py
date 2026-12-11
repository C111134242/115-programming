"""
俄羅斯方塊 bot：穩定啟動基準版 + 右側四連消（Tetris）高分策略
使用方式 python 456.py --check 先檢查座標與辨識 NEXT
使用方式 python 456.py --play 讓 bot 自動玩遊戲
"""

import ctypes
import sys
import time
import pyautogui

pyautogui.PAUSE = 0.025      # 給瀏覽器 25 毫秒偵測按鍵（比原本 0.1 秒快 4 倍，又不會掉鍵）

# --- 高速衝分參數設定 ---
KEY_DELAY = 0.02             # 加上 PAUSE=0.025 後，每次按鍵實際間隔約 0.045 秒，穩健又快速
SETTLE_NO_CLEAR = 0.28       # 從 0.22 微調至 0.28 秒，省去每次重新檢查的時間
SETTLE_WITH_CLEAR = 0.42     # 有消行時等待 0.42 秒

# --- 學校電腦防卡頓（自適應調速）設定 ---
LAG_LEVEL = 0                # 0 = 正常高速模式；電腦卡頓時會自動微調升階（最高 3 階）
MAX_LAG_LEVEL = 3
MAX_SEARCH_SECONDS = 0.15    # 兩步前瞻搜尋的最長運算時間上限，避免老舊電腦算太久

def apply_lag_compensation():
    """偵測到電腦卡頓偏移時，自動微幅放慢按鍵與等待時間，提升穩定度。"""
    global LAG_LEVEL, KEY_DELAY, SETTLE_NO_CLEAR, SETTLE_WITH_CLEAR
    if LAG_LEVEL < MAX_LAG_LEVEL:
        LAG_LEVEL += 1
        pyautogui.PAUSE = 0.025 + LAG_LEVEL * 0.01       # 最高放寬到 0.055 秒
        KEY_DELAY = 0.02 + LAG_LEVEL * 0.01              # 最高放寬到 0.05 秒
        SETTLE_NO_CLEAR = 0.28 + LAG_LEVEL * 0.05        # 最高放寬到 0.43 秒
        SETTLE_WITH_CLEAR = 0.42 + LAG_LEVEL * 0.06      # 最高放寬到 0.60 秒
        print(
            f"[防卡頓保護] 偵測到環境延遲，自動微調緩衝（等級 {LAG_LEVEL}/{MAX_LAG_LEVEL}，"
            f"落地等待={SETTLE_NO_CLEAR:.2f}s）",
            flush=True,
        )

# 統一 Windows DPI 座標系，確保與截圖位置一致
if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()

# ==========================================
# 1. 【請填入你剛才量準的那 4 個座標】
# ==========================================
BOARD_TOP_LEFT = (573, 255)
BOARD_TOP_RIGHT = (887, 255)
NEXT_TOP_LEFT = (908, 314)
NEXT_BOTTOM_RIGHT = (972, 510)

# ==========================================
# 2. 還原先前穩定跑出 24,268 分的時間與辨識參數
# ==========================================
ROWS, COLS = 20, 10
START_DELAY = 5            # 切回遊戲並按下 Play 的準備時間
SETTLE_DELAY = 0.5         # 等落地和消行動畫
RETRY_DELAY = 0.2          # 盤面不一致時，隔多久再拍一次
RETRY_COUNT = 2            # 最多重新拍幾次（不含第一次）
KEY_DELAY = 0.05
EMPTY_MAX_SUM = 175        # 黑色是 (0, 0, 0)；容許截圖有少量雜訊
COLOR_DISTANCE = 45
MIN_COLOR_PIXELS = 10
TOP_ROWS_TO_IGNORE = 4     # 畫面上正在下落的新方塊，不算已落地方塊

SHAPES = {
    "I": [[1, 1, 1, 1]],
    "J": [[1, 0, 0], [1, 1, 1]],
    "L": [[0, 0, 1], [1, 1, 1]],
    "O": [[1, 1], [1, 1]],
    "S": [[0, 1, 1], [1, 1, 0]],
    "T": [[0, 1, 0], [1, 1, 1]],
    "Z": [[1, 1, 0], [0, 1, 1]],
}

COLORS = {
    "I": (0, 221, 242), "J": (0, 106, 254),
    "L": (254, 127, 0), "O": (255, 233, 2),
    "S": (8, 216, 10), "T": (171, 46, 204), "Z": (228, 33, 11),
}

START_COLS = {
    "I": [3, 5], "J": [3, 4, 3, 3], "L": [3, 4, 3, 3],
    "O": [4], "S": [3, 4], "T": [3, 4, 3, 3], "Z": [3, 4],
}


def check_settings():
    points = (BOARD_TOP_LEFT, BOARD_TOP_RIGHT, NEXT_TOP_LEFT, NEXT_BOTTOM_RIGHT)
    if any(p is None for p in points):
        raise ValueError("請先在程式開頭填好盤面與 NEXT 的四個座標。")
    if BOARD_TOP_RIGHT[0] <= BOARD_TOP_LEFT[0]:
        raise ValueError("盤面右上角必須在左上角的右邊。")
    if abs(BOARD_TOP_RIGHT[1] - BOARD_TOP_LEFT[1]) > 3:
        raise ValueError("盤面左右上角高度不同，請重新量測。")
    if (NEXT_BOTTOM_RIGHT[0] <= NEXT_TOP_LEFT[0]
            or NEXT_BOTTOM_RIGHT[1] <= NEXT_TOP_LEFT[1]):
        raise ValueError("NEXT 矩形的座標不正確。")


def cell_center(row, col):
    size = (BOARD_TOP_RIGHT[0] - BOARD_TOP_LEFT[0]) / COLS
    x = BOARD_TOP_LEFT[0] + (col + 0.5) * size
    y = BOARD_TOP_LEFT[1] + (row + 0.5) * size
    return round(x), round(y)


def read_board(image):
    board = []
    for row in range(ROWS):
        line = []
        for col in range(COLS):
            rgb = image.getpixel(cell_center(row, col))[:3]
            line.append(0 if sum(rgb) <= EMPTY_MAX_SUM else 1)
        board.append(line)
    return board


def read_next_three(image):
    """將 NEXT 區域垂直切成上、中、下三等份，一次辨識出未來 3 顆預覽方塊 [next1, next2, next3]。"""
    total_height = NEXT_BOTTOM_RIGHT[1] - NEXT_TOP_LEFT[1]
    slot_height = total_height / 3.0
    pieces = []
    all_votes = []

    for i in range(3):
        y1 = round(NEXT_TOP_LEFT[1] + i * slot_height)
        y2 = round(NEXT_TOP_LEFT[1] + (i + 1) * slot_height)
        votes = {name: 0 for name in COLORS}

        for y in range(y1, y2, 2):
            for x in range(NEXT_TOP_LEFT[0], NEXT_BOTTOM_RIGHT[0], 2):
                rgb = image.getpixel((x, y))[:3]
                for name, color in COLORS.items():
                    distance = sum((rgb[k] - color[k]) ** 2 for k in range(3))
                    if distance <= COLOR_DISTANCE ** 2:
                        votes[name] += 1
                        break

        winner = max(votes, key=votes.get)
        # 因為每格高度變為 1/3，像素門檻調整為 max(4, MIN_COLOR_PIXELS // 2)
        min_px = max(4, MIN_COLOR_PIXELS // 2)
        pieces.append(winner if votes[winner] >= min_px else None)
        all_votes.append(votes)

    return pieces, all_votes


def rotate(shape):
    return [list(row) for row in zip(*shape[::-1])]


def rotations(shape):
    result = []
    while shape not in result:
        result.append(shape)
        shape = rotate(shape)
    return result


def fits(board, shape, row, col):
    for r in range(len(shape)):
        for c in range(len(shape[0])):
            if shape[r][c]:
                y, x = row + r, col + c
                if y < 0 or y >= ROWS or x < 0 or x >= COLS or board[y][x]:
                    return False
    return True


def drop_row(board, shape, col):
    if not fits(board, shape, 0, col):
        return None
    row = 0
    while fits(board, shape, row + 1, col):
        row += 1
    return row


def place_and_clear(board, shape, row, col):
    new_board = [line[:] for line in board]
    for r in range(len(shape)):
        for c in range(len(shape[0])):
            if shape[r][c]:
                new_board[row + r][col + c] = 1
    remaining = [line for line in new_board if 0 in line]
    cleared = ROWS - len(remaining)
    return [[0] * COLS for _ in range(cleared)] + remaining, cleared


def get_column_heights(board):
    """計算每一欄（0~9）的方塊高度。"""
    heights = [0] * COLS
    for col in range(COLS):
        for row in range(ROWS):
            if board[row][col]:
                heights[col] = ROWS - row
                break
    return heights


def estimate_i_readiness(current, next_three, pieces_since_i):
    """
    綜合「手上方塊 + 未來 3 格預覽 + 7-Bag 距上次 I 方塊的顆數」，
    計算目前『I 方塊即將到來』的信心指數（0.0 ~ 1.0）。
    """
    visible_pieces = [current] + [p for p in next_three if p is not None]
    # 只要眼前這 4 顆（手上 + 預覽三格）裡面有 I，信心度直接拉滿到 1.0
    if "I" in visible_pieces:
        return 1.0

    # 7-Bag 規則下，兩顆 I 之間最多隔 12 顆（不包含已看到的這 4 顆，代表已累積 pieces_since_i + 3 顆無 I）
    unseen_streak = pieces_since_i + len([p for p in next_three if p is not None])
    if unseen_streak >= 9:
        return 0.85   # 已經很久沒出 I，下一袋極高機率馬上出現
    elif unseen_streak >= 6:
        return 0.55   # 出 I 機率中等偏高
    else:
        return 0.20   # 剛出過 I 不久，短期內出現 I 機率較低


def evaluate_board(board, cleared, i_readiness):
    """
    高效低水位 + 右側四連消（Right-Well）評估函數：
    - 嚴格保持 0~8 欄同一水平高度（不讓少數幾條線單獨凸起）
    - 疊滿 4 層後不再鼓勵繼續疊高，一旦 I 方塊到來立刻收割 4 行並把水位降回底部
    """
    heights = get_column_heights(board)
    work_heights = heights[:9]       # 左側 9 欄（0~8）工作區高度
    well_height = heights[9]         # 最右側第 9 欄高度

    max_work_height = max(work_heights)
    min_work_height = min(work_heights)
    total_work_height = sum(work_heights)

    # 1. 空洞數（Holes）與空洞上方被壓住的方塊數（Blockades）
    holes = 0
    blockades = 0
    for col in range(COLS):
        blocks_above = 0
        for row in range(ROWS):
            if board[row][col]:
                blocks_above += 1
            elif blocks_above > 0:
                holes += 1
                blockades += blocks_above

    # 2. 左側 9 欄相鄰高低差總和（Bumpiness）：拉高懲罰，強迫 9 欄齊平不凸出
    bumpiness = 0
    for col in range(8):
        bumpiness += abs(work_heights[col] - work_heights[col + 1])

    # 3. 動態安全水位：預覽三格有 I 時容許疊到 7 層（足夠等 I 進場），無 I 時超過 4 層就準備消行
    if i_readiness >= 0.8:
        safe_height_limit = 7
    elif i_readiness >= 0.5:
        safe_height_limit = 5
    else:
        safe_height_limit = 4

    need_clear = max_work_height > safe_height_limit

    if cleared == 4:
        clear_score = 2500       # 只要能四連消，給予壓倒性高分立刻收割
    elif cleared == 3:
        clear_score = 900 if need_clear else 150
    elif cleared == 2:
        clear_score = 500 if need_clear else -10
    elif cleared == 1:
        clear_score = 240 if need_clear else -100
    else:
        clear_score = 0

    # 4. 最右側第 9 欄保護：平時保持全空
    well_penalty = well_height * (260 if max_work_height >= 9 else 520)

    # 只要左 9 欄最低處達到 4 層即可獲得固定獎勵，不再因為「疊得更高」而給額外加分
    ready_bonus = 120 if (not need_clear and well_height == 0 and min_work_height >= 4) else 0

    # 超過安全水位的高度懲罰
    excess_height_penalty = max(0, max_work_height - safe_height_limit) * 180

    score = (
        clear_score
        + ready_bonus
        - 600 * holes               # 嚴禁製造空洞
        - 75 * blockades            # 避免埋洞
        - 50 * bumpiness            # 強迫第 0~8 欄維持水平，不讓少數幾欄單獨加高
        - 24 * total_work_height    # 抑制無意義疊高，鼓勵低水位循環
        - well_penalty              # 保護最右側第 9 欄
        - excess_height_penalty
    )

    return score

def choose_move(board, piece, next_three, pieces_since_i):
    """
    兩步前瞻搜尋（2-Ply Search）：
    真正模擬『放完 current 之後，接著放 next_1 的最佳結果』，
    避免只看眼前一步而把下一顆的路堵死。
    """
    i_readiness = estimate_i_readiness(piece, next_three, pieces_since_i)
    next_1 = next_three[0] if next_three else None

    first_moves = get_candidate_moves(board, piece)
    if not first_moves:
        return None

    # 先用單步評估挑出前 8 個最有潛力的第一步（兼顧棋力與學校電腦運算速度）
    scored_first = []
    for turns, col, row, after, cleared in first_moves:
        s1 = evaluate_board(after, cleared, i_readiness)
        scored_first.append((s1, turns, col, row, after, cleared))
    scored_first.sort(key=lambda x: x[0], reverse=True)
    top_first = scored_first[:8]

    # 如果讀不到下一顆，直接回傳第一步最佳解
    if next_1 is None:
        s1, turns, col, row, after, cleared = top_first[0]
        return (s1, turns, col, row, after, cleared)

    # 針對前 8 個候選第一步，真實模擬下一顆 next_1 的所有擺法
    next_i_readiness = estimate_i_readiness(next_1, next_three[1:], 0 if piece == "I" else pieces_since_i + 1)
    best = None

    search_start = time.time()   # 記錄開始搜尋時間

    for s1, turns, col, row, after, cleared in top_first:
        # 【防卡頓】若這台電腦運算較慢、已超過 0.15 秒，直接採用目前已找到的最佳解，不硬算完
        if best is not None and (time.time() - search_start) > MAX_SEARCH_SECONDS:
            break

        if any(any(line) for line in after[:TOP_ROWS_TO_IGNORE]):
            continue

        second_moves = get_candidate_moves(after, next_1)
        if not second_moves:
            # 放完這步會導致下一顆無路可走，給予重罰
            total_score = s1 - 5000
        else:
            best_s2 = max(
                evaluate_board(after2, cleared2, next_i_readiness)
                for _, _, _, after2, cleared2 in second_moves
            )
            # 總分 = 第一步消行即時收益 + 第二步結束後的最終盤面品質
            immediate_clear_bonus = 2500 if cleared == 4 else (cleared * 120)
            total_score = immediate_clear_bonus + best_s2

        if best is None or total_score > best[0]:
            best = (total_score, turns, col, row, after, cleared)

    # 若全部候選都接近頂端，退回單步最高分保命
    if best is None:
        s1, turns, col, row, after, cleared = top_first[0]
        return (s1, turns, col, row, after, cleared)

    return best

def send_move(piece, turns, col):
    """支援逆時針旋轉（按 Z 鍵）：轉 3 次改為逆時針轉 1 次，大幅減少按鍵耗時。"""
    if turns == 3:
        pyautogui.press("z")
        time.sleep(KEY_DELAY)
    else:
        for _ in range(turns):
            pyautogui.press("up")
            time.sleep(KEY_DELAY)

    distance = col - START_COLS[piece][turns]
    move_key = "right" if distance > 0 else "left"
    for _ in range(abs(distance)):
        pyautogui.press(move_key)
        time.sleep(KEY_DELAY)
    pyautogui.press("space")


def get_candidate_moves(board, piece):
    """列出某顆方塊在當前盤面下的所有合法落點與消行後狀態。"""
    candidates = []
    for turns, shape in enumerate(rotations(SHAPES[piece])):
        for col in range(COLS - len(shape[0]) + 1):
            row = drop_row(board, shape, col)
            if row is None:
                continue
            after, cleared = place_and_clear(board, shape, row, col)
            candidates.append((turns, col, row, after, cleared))
    return candidates


def show_board(board):
    print("   0123456789")
    for row, line in enumerate(board):
        print(f"{row:2} " + "".join("#" if cell else "." for cell in line))


def check_board(expected):
    actual = None
    for attempt in range(RETRY_COUNT + 1):
        actual = read_board(pyautogui.screenshot())
        if actual[TOP_ROWS_TO_IGNORE:] == expected[TOP_ROWS_TO_IGNORE:]:
            if attempt > 0:
                print(f"重新檢查第 {attempt} 次後，盤面一致，繼續。")
            return True, actual
        if attempt < RETRY_COUNT:
            print(f"盤面暫時不一致，等待 {RETRY_DELAY} 秒後重新檢查。")
            time.sleep(RETRY_DELAY)
    return False, actual


def countdown():
    print(f"{START_DELAY} 秒後讀取畫面，請切回遊戲並確認遊戲有鍵盤焦點。", flush=True)
    time.sleep(START_DELAY)


def inspect_screen():
    countdown()
    image = pyautogui.screenshot()
    show_board(read_board(image))
    pieces, all_votes = read_next_three(image)
    print(f"NEXT 3 顆辨識結果：{pieces}")
    for idx, v in enumerate(all_votes, 1):
        print(f"  第 {idx} 格票數：{v}")


def play():
    countdown()
    image = pyautogui.screenshot()
    board = read_board(image)
    if any(any(line) for line in board[TOP_ROWS_TO_IGNORE:]):
        print("盤面下方不是空的；請從新的遊戲開始，並檢查座標。")
        return

    next_three, _ = read_next_three(image)
    current = next_three[0]
    if current is None:
        print("無法辨識 NEXT 第一格，請先用 --check 確認三格框選座標。")
        return

    print(f"記住下一塊 {current}（預覽：{next_three}），讓第一塊直接落下。")
    pyautogui.press("space")
    time.sleep(SETTLE_WITH_CLEAR)

    board = read_board(pyautogui.screenshot())
    if sum(sum(line) for line in board[TOP_ROWS_TO_IGNORE:]) != 4:
        print("第一塊落地後未讀到四格，停止；請檢查焦點、座標和等待時間。")
        return
    board[:TOP_ROWS_TO_IGNORE] = [[0] * COLS for _ in range(TOP_ROWS_TO_IGNORE)]

    pieces_since_i = 0
    total_lines = 0
    tetris_count = 0
    game_start_time = time.time()   # 開始計算 150 秒（兩分半）限時賽

    while True:
        # 1. 檢查是否已滿兩分半（150 秒），時間到自動停止並輸出戰績
        elapsed = time.time() - game_start_time
        if elapsed >= 150.0:
            print(f"\n[兩分半時間到] 總計消除 {total_lines} 行，其中四連消（Tetris）共 {tetris_count} 次！", flush=True)
            return

        # 2. 【防卡頓 1】讀取 NEXT 3 格，若因網頁掉幀暫時沒認出，最多重試 4 次（共約 1 秒）
        next_three = [None, None, None]
        for _ in range(4):
            next_three, _ = read_next_three(pyautogui.screenshot())
            if next_three[0] is not None:
                break
            time.sleep(0.25)

        next_piece = next_three[0]
        if next_piece is None:
            print("連續多次無法辨識下一塊（遊戲已結束或畫面被遮擋），停止。", flush=True)
            return

        if current == "I":
            pieces_since_i = 0
        else:
            pieces_since_i += 1

        move = choose_move(board, current, next_three, pieces_since_i)
        if move is None:
            print("沒有可放的位置，停止。")
            return

        score, turns, col, row, expected, cleared = move
        if cleared > 0:
            total_lines += cleared
            if cleared == 4:
                tetris_count += 1

        print(
            f"[{elapsed:5.1f}s] {current}（預覽:{next_three}）："
            f"轉 {turns} 次，放第 {col} 欄，消 {cleared} 行（累計 {total_lines} 行）",
            flush=True,
        )

        send_move(current, turns, col)
        time.sleep(SETTLE_WITH_CLEAR if cleared > 0 else SETTLE_NO_CLEAR)

        if any(any(line) for line in expected[:TOP_ROWS_TO_IGNORE]):
            print("堆疊已接近頂端，無法安全排除下落中的方塊，停止。")
            return

        # 3. 【防卡頓 2】畫面比對與自我校正：若發生偏移，自動呼叫 apply_lag_compensation() 放慢一點點
        matches, actual = check_board(expected)
        if not matches:
            if sum(sum(r) for r in actual[TOP_ROWS_TO_IGNORE:]) == 0 and sum(sum(r) for r in expected[TOP_ROWS_TO_IGNORE:]) > 8:
                print("偵測到盤面異常清空（可能已結束），停止。", flush=True)
                return

            print("偵測到微小偏移，已自動以實際畫面重新同步盤面並繼續...", flush=True)
            apply_lag_compensation()
            actual[:TOP_ROWS_TO_IGNORE] = [[0] * COLS for _ in range(TOP_ROWS_TO_IGNORE)]
            board = actual
        else:
            board = expected

        current = next_piece

if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--check"]:
            check_settings()
            inspect_screen()
        elif sys.argv[1:] == ["--play"]:
            check_settings()
            play()
        else:
            print("用法：python 456.py --check 或 python 456.py --play")
    except (pyautogui.FailSafeException, KeyboardInterrupt):
        print("\n已停止。")
    except ValueError as error:
        print(f"設定有誤：{error}")