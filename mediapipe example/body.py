"""Streamlit 人體姿勢辨識範例。

啟動方式：conda run -n iem_python streamlit run "mediapipe example/body.py"
"""

from pathlib import Path
import urllib.request

import cv2
import mediapipe as mp
import numpy as np
import streamlit as st


st.set_page_config(page_title="MediaPipe 人體骨架", layout="wide")
st.title("MediaPipe 人體骨架辨識")
st.write("載入一張圖片後，右側會顯示 MediaPipe 偵測到的人體骨架。")

# Streamlit 的檔案上傳按鈕會開啟系統檔案選擇對話方塊。
uploaded_file = st.file_uploader(
    "載入圖片",
    type=["jpg", "jpeg", "png", "bmp", "webp"],
    accept_multiple_files=False,
)

MODEL_PATH = Path(__file__).resolve().parent / "pose_landmarker_lite.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)

# PoseLandmarker 的 33 個姿勢關鍵點連線，使用新版 Tasks API 的 landmark 結果繪圖。
POSE_CONNECTIONS = [
    # 臉部
    (0, 1), (1, 2), (2, 3), (3, 7),
    (0, 4), (4, 5), (5, 6), (6, 8),
    # 軀幹
    (11, 12), (11, 23), (12, 24), (23, 24),
    # 左臂與左手
    (11, 13), (13, 15), (15, 17), (15, 19), (15, 21), (17, 19),
    # 右臂與右手
    (12, 14), (14, 16), (16, 18), (16, 20), (16, 22), (18, 20),
    # 左腿
    (23, 25), (25, 27), (27, 29), (29, 31), (27, 31),
    # 右腿
    (24, 26), (26, 28), (28, 30), (30, 32), (28, 32),
]


def ensure_pose_model():
    """模型只在第一次需要辨識時下載，並以暫存檔避免留下不完整檔案。"""
    if MODEL_PATH.is_file() and MODEL_PATH.stat().st_size > 0:
        return

    temporary_path = MODEL_PATH.with_suffix(".task.download")
    try:
        urllib.request.urlretrieve(MODEL_URL, temporary_path)
        temporary_path.replace(MODEL_PATH)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


@st.cache_resource(show_spinner=False)
def create_pose_landmarker(model_path):
    """建立並快取新版 MediaPipe PoseLandmarker。"""
    options = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=model_path),
        running_mode=mp.tasks.vision.RunningMode.IMAGE,
        num_poses=1,
        min_pose_detection_confidence=0.5,
        min_pose_presence_confidence=0.5,
        min_tracking_confidence=0.5,
    )
    return mp.tasks.vision.PoseLandmarker.create_from_options(options)


def draw_pose(image_bgr, pose_landmarks):
    """將姿勢骨架與關鍵點疊加在 BGR 圖片副本上。"""
    output = image_bgr.copy()
    height, width = output.shape[:2]

    for landmarks in pose_landmarks:
        points = []
        visible = []
        for landmark in landmarks:
            x = int(np.clip(landmark.x * width, 0, width - 1))
            y = int(np.clip(landmark.y * height, 0, height - 1))
            points.append((x, y))
            visibility = getattr(landmark, "visibility", None)
            visible.append(visibility is None or visibility >= 0.35)

        for start, end in POSE_CONNECTIONS:
            if visible[start] and visible[end]:
                cv2.line(output, points[start], points[end], (40, 220, 40), 3, cv2.LINE_AA)

        for index, (x, y) in enumerate(points):
            if visible[index]:
                cv2.circle(output, (x, y), 5, (30, 80, 255), -1, cv2.LINE_AA)

    return output


st.divider()
left_column, right_column = st.columns(2)
with left_column:
    st.subheader("原始圖片")
with right_column:
    st.subheader("人體骨架辨識結果")

if uploaded_file is None:
    with left_column:
        st.info("請按上方「載入圖片」選擇一張圖片。")
    with right_column:
        st.info("辨識後的人體骨架會顯示在這裡。")
else:
    image_bytes = np.frombuffer(uploaded_file.getvalue(), dtype=np.uint8)
    image_bgr = cv2.imdecode(image_bytes, cv2.IMREAD_COLOR)

    if image_bgr is None:
        with left_column:
            st.error("無法讀取這張圖片，請改選 JPG、PNG、BMP 或 WebP 圖片。")
        with right_column:
            st.info("尚未產生骨架辨識結果。")
    else:
        image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        with left_column:
            st.image(image_rgb, caption=uploaded_file.name, use_container_width=True)

        try:
            with st.spinner("正在載入人體姿勢模型並辨識圖片⋯"):
                ensure_pose_model()
                landmarker = create_pose_landmarker(str(MODEL_PATH))
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=image_rgb)
                results = landmarker.detect(mp_image)

            with right_column:
                if results.pose_landmarks:
                    output_bgr = draw_pose(image_bgr, results.pose_landmarks)
                    output_rgb = cv2.cvtColor(output_bgr, cv2.COLOR_BGR2RGB)
                    st.image(output_rgb, caption="已疊加人體骨架", use_container_width=True)
                    st.caption(f"偵測到 {len(results.pose_landmarks)} 個人體姿勢。")
                else:
                    st.image(image_rgb, caption="未偵測到人體，顯示原始圖片", use_container_width=True)
                    st.warning("未偵測到人體；請確認人物完整入鏡且光線充足。")
        except Exception as error:
            with right_column:
                st.image(image_rgb, caption="骨架辨識失敗，顯示原始圖片", use_container_width=True)
                st.error(f"載入模型或辨識圖片時發生錯誤：{error}")
