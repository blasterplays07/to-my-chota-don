import json
import math
import os
import cv2
import numpy as np

IMG_PATH = "/working_dir/c_b70c22e8f34dcfdf/user_uploaded_files/ttl=63d/user_uploaded/WhatsApp Image 2026-11-07 at 9.15.37 PM.jpeg"
OUT_JS = "artifacts/file_generation/ttl=63d/intermediate/pushti_repo/portrait-data.js"

R_HAIR  = 1
R_FACE  = 2
R_EYE_L = 3
R_EYE_R = 4
R_BINDI = 5
R_HAND  = 6
R_BODY  = 7
R_ROSE  = 8

bgr = cv2.imread(IMG_PATH)
H, W = bgr.shape[:2]
rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
h_ch, s_ch, v_ch = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

yy, xx = np.mgrid[0:H, 0:W]
nx = xx / W
ny = yy / H

# Clean GrabCut segmentation with sloped shoulder boundary & zero curtain rectangles
gc_mask = np.full((H, W), cv2.GC_PR_BGD, dtype=np.uint8)
gc_mask[ny < 0.105] = cv2.GC_BGD
gc_mask[nx < 0.08] = cv2.GC_BGD
gc_mask[nx > 0.89] = cv2.GC_BGD
gc_mask[(ny < 0.44) & (nx < 0.17)] = cv2.GC_BGD
gc_mask[(ny < 0.25) & (nx < 0.27)] = cv2.GC_BGD
gc_mask[(ny < 0.58) & (nx > 0.68)] = cv2.GC_BGD
gc_mask[(ny < 0.24) & (nx > 0.56)] = cv2.GC_BGD
# Sloped right shoulder exclusion above her curved shoulder/back
gc_mask[(nx > 0.65) & (ny < 0.57 + (nx - 0.65) * 1.45)] = cv2.GC_BGD
# Hanging green vines
green_vines = (h_ch >= 28) & (h_ch <= 85) & (s_ch > 42) & (ny < 0.62) & (nx > 0.54)
gc_mask[green_vines] = cv2.GC_BGD
# Bottom-left window bar
gc_mask[(ny > 0.78) & (nx < 0.14) & (v_ch > 130)] = cv2.GC_BGD

pr_fg = (
    ((((nx - 0.40) / 0.28) ** 2 + ((ny - 0.45) / 0.34) ** 2) < 1.0) |
    ((ny >= 0.57) & (nx >= 0.15) & (nx <= 0.88) & (ny >= 0.55 + np.maximum(0, nx - 0.64) * 1.45))
)
gc_mask[pr_fg & (gc_mask != cv2.GC_BGD)] = cv2.GC_PR_FGD

face_seed = (((nx - 0.48) / 0.115) ** 2 + ((ny - 0.35) / 0.145) ** 2) < 1.0
hair_left = (((nx - 0.27) / 0.10) ** 2 + ((ny - 0.52) / 0.20) ** 2) < 1.0
hair_top = (((nx - 0.42) / 0.11) ** 2 + ((ny - 0.165) / 0.045) ** 2) < 1.0
kurti_body = (nx > 0.28) & (nx < 0.78) & (ny > 0.66) & (ny < 0.99) & (ny > 0.62 + np.maximum(0, nx - 0.64) * 1.55)
gc_mask[face_seed | hair_left | hair_top | kurti_body] = cv2.GC_FGD

bgdModel = np.zeros((1, 65), np.float64)
fgdModel = np.zeros((1, 65), np.float64)
cv2.grabCut(bgr, gc_mask, None, bgdModel, fgdModel, 7, cv2.GC_INIT_WITH_MASK)

fg_s = np.where((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
fg_s[green_vines] = 0

num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(fg_s, connectivity=8)
if num_labels > 1:
    largest = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
    fg_s = np.where(labels == largest, 255, 0).astype(np.uint8)

kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
fg_s = cv2.morphologyEx(fg_s, cv2.MORPH_CLOSE, kernel)
fg_mask = cv2.GaussianBlur(fg_s, (5, 5), 0)
fg_bin = fg_mask > 110

# Sharp vibrant color enhancement
rgb_f = rgb.astype(np.float32)
blur_rgb = cv2.GaussianBlur(rgb_f, (0, 0), 2.2)
sharp_rgb = np.clip(rgb_f * 1.42 - blur_rgb * 0.42, 0, 255).astype(np.uint8)
hsv_s = cv2.cvtColor(sharp_rgb, cv2.COLOR_RGB2HSV).astype(np.float32)
hsv_s[:, :, 1] = np.clip(hsv_s[:, :, 1] * 1.14, 0, 255)
hsv_s[:, :, 2] = np.clip(hsv_s[:, :, 2] * 1.07, 0, 255)
vivid_rgb = cv2.cvtColor(hsv_s.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)

# Verified landmarks on Pushti's new photo
FACE_CENTER = [0.46, 0.375]
EYE_ANGLE_DEG = -18.0
EYE_ANGLE_RAD = math.radians(EYE_ANGLE_DEG)
COS_A = math.cos(-EYE_ANGLE_RAD)
SIN_A = math.sin(-EYE_ANGLE_RAD)

EYE_L = {"cx": 0.450, "cy": 0.348, "rx": 0.042, "ry": 0.020, "angle": EYE_ANGLE_DEG}
EYE_R = {"cx": 0.568, "cy": 0.308, "rx": 0.032, "ry": 0.018, "angle": EYE_ANGLE_DEG}

face_oval = (((nx - 0.48) / 0.16) ** 2 + ((ny - 0.36) / 0.19) ** 2) < 1.0
hair_mask = fg_bin & (ny < 0.88) & (nx < 0.64) & (v_ch < 105) & (~face_oval)
hair_mask = cv2.morphologyEx(hair_mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)) > 0
hair_eroded = cv2.erode(hair_mask.astype(np.uint8), np.ones((11, 11), np.uint8)) > 0
hair_edge_mask = hair_mask & (~hair_eroded)

SRC_W = 820
SRC_H = 835
COLS = 220
ROWS = 140
PHRASE = "BESTSISTER"

raw_cells = []
cell_colors = []

for row in range(ROWS):
    y0 = int(row * H / ROWS)
    y1 = max(y0 + 1, int((row + 1) * H / ROWS))
    cy_n = (row + 0.5) / ROWS

    for col in range(COLS):
        x0 = int(col * W / COLS)
        x1 = max(x0 + 1, int((col + 1) * W / COLS))
        cx_n = (col + 0.5) / COLS

        alpha_cell = fg_mask[y0:y1, x0:x1].mean() / 255.0
        if alpha_cell < 0.36:
            continue

        c_rgb = vivid_rgb[y0:y1, x0:x1].mean(axis=(0, 1))

        reg = R_BODY
        hw_int = 0
        hs_int = 0
        hz_int = 0
        u_or_edge = 0
        v_int = 0

        dlx = cx_n - EYE_L["cx"]
        dly = cy_n - EYE_L["cy"]
        lu = (dlx * COS_A - dly * SIN_A) / EYE_L["rx"]
        lv = (dlx * SIN_A + dly * COS_A) / EYE_L["ry"]

        drx = cx_n - EYE_R["cx"]
        dry = cy_n - EYE_R["cy"]
        ru = (drx * COS_A - dry * SIN_A) / EYE_R["rx"]
        rv = (drx * SIN_A + dry * COS_A) / EYE_R["ry"]

        if (lu * lu + lv * lv) <= 1.0:
            reg = R_EYE_L
            u_or_edge = int(np.clip(lu * 100, -100, 100))
            v_int = int(np.clip(lv * 100, -100, 100))
        elif (ru * ru + rv * rv) <= 1.0:
            reg = R_EYE_R
            u_or_edge = int(np.clip(ru * 100, -100, 100))
            v_int = int(np.clip(rv * 100, -100, 100))
        elif hair_mask[y0:y1, x0:x1].mean() > 0.45:
            reg = R_HAIR
            dist_from_crown = max(0.0, (cy_n - 0.14) / 0.65)
            hw_val = np.clip(0.16 + 0.84 * (dist_from_crown ** 1.15), 0.14, 1.0)
            hw_int = int(round(hw_val * 100))
            hs_int = int((col // 5) % 16)
            hz_int = 0 if cy_n < 0.25 else (3 if cy_n > 0.56 else 1)
            u_or_edge = 1 if hair_edge_mask[y0:y1, x0:x1].mean() > 0.25 else 0
        elif face_oval[y0:y1, x0:x1].mean() > 0.40:
            reg = R_FACE
        else:
            reg = R_BODY

        if reg == R_HAIR:
            c_rgb = np.clip(c_rgb * 1.22 + np.array([26.0, 22.0, 20.0]), 0, 255)
        elif reg == R_FACE:
            c_rgb = np.clip(c_rgb * 1.04, 0, 255)

        c_rgb = c_rgb * min(1.0, alpha_cell * 1.2)
        lum_int = max(10, int(round(0.299 * c_rgb[0] + 0.587 * c_rgb[1] + 0.114 * c_rgb[2])))
        raw_cells.append([col, row, 0, lum_int, reg, hw_int, hs_int, hz_int, u_or_edge, v_int])
        cell_colors.append(c_rgb)

K = 80
Z = np.array(cell_colors, dtype=np.float32)
criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 25, 1.0)
_, labels_k, centers = cv2.kmeans(Z, K, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
centers = np.clip(np.round(centers), 0, 255).astype(int)
palette_hex = [f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}" for c in centers]

for i, lbl in enumerate(labels_k.flatten()):
    raw_cells[i][2] = int(lbl)

print(f"Generated {len(raw_cells)} color cells for Pushti v2 across {COLS}x{ROWS} grid.")

data = {
    "cols": COLS,
    "rows": ROWS,
    "srcW": SRC_W,
    "srcH": SRC_H,
    "phrase": PHRASE,
    "palette": palette_hex,
    "faceCenter": FACE_CENTER,
    "eyes": {"left": EYE_L, "right": EYE_R},
    "cells": raw_cells,
}
with open(OUT_JS, "w", encoding="utf-8") as f:
    f.write("// Auto-generated Living Color ASCII Portrait data (For Pushti — Emerald Aurora Edition)\n")
    f.write("window.PORTRAIT_DATA = " + json.dumps(data, separators=(",", ":")) + ";\n")
print("Wrote:", OUT_JS, f"({os.path.getsize(OUT_JS)/1024:.1f} KB)")
