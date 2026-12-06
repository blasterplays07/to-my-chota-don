import json
import math
import os
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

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

# 1. Clean organic GrabCut cutout
gc_mask = np.full((H, W), cv2.GC_PR_BGD, dtype=np.uint8)
gc_mask[ny < 0.105] = cv2.GC_BGD
# Smooth natural crown dome envelope for upper head (excludes dark vertical curtain pleats above hair)
outside_crown = (ny < 0.285) & ((((nx - 0.415) / 0.222) ** 2 + ((ny - 0.288) / 0.182) ** 2) > 1.0)
gc_mask[outside_crown] = cv2.GC_BGD
gc_mask[nx < 0.075] = cv2.GC_BGD
gc_mask[nx > 0.90] = cv2.GC_BGD
gc_mask[(((nx - 0.05) / 0.16) ** 2 + ((ny - 0.08) / 0.28) ** 2) < 1.0] = cv2.GC_BGD
gc_mask[(ny < 0.56) & (nx > 0.69)] = cv2.GC_BGD
gc_mask[(ny < 0.22) & (nx > 0.57)] = cv2.GC_BGD
gc_mask[(nx > 0.66) & (ny < 0.55 + (nx - 0.66) * 1.40)] = cv2.GC_BGD
green_vines = (h_ch >= 28) & (h_ch <= 85) & (s_ch > 42) & (ny < 0.62) & (nx > 0.53)
gc_mask[green_vines] = cv2.GC_BGD
white_bar_left = ((nx < 0.155) & (s_ch < 40) & (v_ch > 155)) | ((nx < 0.21) & (ny < 0.72) & (v_ch > 92))
gc_mask[white_bar_left] = cv2.GC_BGD

pr_fg = (
    ((((nx - 0.41) / 0.30) ** 2 + ((ny - 0.46) / 0.37) ** 2) < 1.0) |
    ((ny >= 0.56) & (nx >= 0.12) & (nx <= 0.89) & (ny >= 0.54 + np.maximum(0, nx - 0.65) * 1.40))
)
gc_mask[pr_fg & (gc_mask != cv2.GC_BGD)] = cv2.GC_PR_FGD

face_seed = (((nx - 0.48) / 0.115) ** 2 + ((ny - 0.35) / 0.145) ** 2) < 1.0
hair_crown = (((nx - 0.40) / 0.12) ** 2 + ((ny - 0.17) / 0.045) ** 2) < 1.0
hair_wave = (((nx - 0.25) / 0.10) ** 2 + ((ny - 0.54) / 0.22) ** 2) < 1.0
kurti_body = (nx > 0.26) & (nx < 0.78) & (ny > 0.66) & (ny < 0.99) & (ny > 0.62 + np.maximum(0, nx - 0.65) * 1.50)
gc_mask[face_seed | hair_crown | hair_wave | kurti_body] = cv2.GC_FGD

bgdModel = np.zeros((1, 65), np.float64)
fgdModel = np.zeros((1, 65), np.float64)
cv2.grabCut(bgr, gc_mask, None, bgdModel, fgdModel, 8, cv2.GC_INIT_WITH_MASK)

fg_s = np.where((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
fg_s[green_vines | white_bar_left | outside_crown] = 0

num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(fg_s, connectivity=8)
if num_labels > 1:
    largest = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
    fg_s = np.where(labels == largest, 255, 0).astype(np.uint8)

fg_s = cv2.morphologyEx(fg_s, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
fg_s = cv2.morphologyEx(fg_s, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
fg_mask = cv2.GaussianBlur(fg_s, (11, 11), 0)
fg_bin = fg_mask > 110

# 2. ZERO-CLIPPING WARM PORTRAIT COLOR GRADING (no greenish-gray clipped highlights!)
# Smooth subtle skin polish (bilateral filter keeps eyes/lips/eyebrows razor-sharp while smoothing noisy skin)
smooth_bgr = cv2.bilateralFilter(bgr, d=7, sigmaColor=32, sigmaSpace=32)
smooth_rgb = cv2.cvtColor(smooth_bgr, cv2.COLOR_BGR2RGB).astype(np.float32)

# Gentle unsharp mask strictly for eyes/brows/smile clarity (no harsh ringing)
blur_rgb = cv2.GaussianBlur(smooth_rgb, (0, 0), 1.8)
clean_rgb = np.clip(smooth_rgb * 1.18 - blur_rgb * 0.18, 0, 255)

# Proportional luminance lift (preserves exact warm peach-gold hue without clipping red first!)
norm = clean_rgb / 255.0
# Soft gamma lift (0.90) lifts midtones gently while keeping highlights rich & warm
lifted = np.power(np.clip(norm, 0, 1), 0.90) * 255.0
# Tiny warm golden balance so skin looks radiant & natural
vivid_rgb = np.clip(lifted * np.array([1.02, 1.00, 0.96]), 0, 255)

FACE_CENTER = [0.46, 0.375]
EYE_ANGLE_DEG = -18.0
EYE_ANGLE_RAD = math.radians(EYE_ANGLE_DEG)
COS_A = math.cos(-EYE_ANGLE_RAD)
SIN_A = math.sin(-EYE_ANGLE_RAD)

EYE_L = {"cx": 0.450, "cy": 0.348, "rx": 0.042, "ry": 0.020, "angle": EYE_ANGLE_DEG}
EYE_R = {"cx": 0.568, "cy": 0.308, "rx": 0.032, "ry": 0.018, "angle": EYE_ANGLE_DEG}

face_oval = (((nx - 0.48) / 0.16) ** 2 + ((ny - 0.36) / 0.19) ** 2) < 1.0
hair_mask = fg_bin & (nx < 0.64) & (v_ch < 105) & (~face_oval)
hair_mask = cv2.morphologyEx(hair_mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)) > 0
hair_eroded = cv2.erode(hair_mask.astype(np.uint8), np.ones((11, 11), np.uint8)) > 0
hair_edge_mask = hair_mask & (~hair_eroded)

SRC_W = 820
SRC_H = 835
COLS = 228
ROWS = 148
PHRASE = "BESTSISTER"

raw_cells = []
cell_colors = []
is_face_cell = []

for row in range(ROWS):
    y0 = int(row * H / ROWS)
    y1 = max(y0 + 1, int((row + 1) * H / ROWS))
    cy_n = (row + 0.5) / ROWS

    for col in range(COLS):
        x0 = int(col * W / COLS)
        x1 = max(x0 + 1, int((col + 1) * W / COLS))
        cx_n = (col + 0.5) / COLS

        alpha_cell = fg_mask[y0:y1, x0:x1].mean() / 255.0
        if alpha_cell < 0.38:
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
            dist_from_crown = max(0.0, (cy_n - 0.18) / 0.62)
            hw_val = np.clip(0.05 + 0.95 * (dist_from_crown ** 1.25), 0.05, 1.0)
            hw_int = int(round(hw_val * 100))
            hs_int = int((col // 5) % 16)
            hz_int = 0 if cy_n < 0.25 else (3 if cy_n > 0.56 else 1)
            u_or_edge = 1 if hair_edge_mask[y0:y1, x0:x1].mean() > 0.25 else 0
        elif face_oval[y0:y1, x0:x1].mean() > 0.40:
            reg = R_FACE
        else:
            reg = R_BODY

        if reg == R_HAIR:
            c_rgb = np.clip(c_rgb * 1.15 + np.array([18.0, 14.0, 12.0]), 0, 255)
        elif reg == R_BODY:
            # Slightly soften ultra-bright white kurti highlights so her face stays the luminous focal point!
            c_rgb = np.clip(c_rgb * 0.88, 0, 255)

        c_rgb = c_rgb * min(1.0, alpha_cell * 1.15)
        lum_int = max(10, int(round(0.299 * c_rgb[0] + 0.587 * c_rgb[1] + 0.114 * c_rgb[2])))
        raw_cells.append([col, row, 0, lum_int, reg, hw_int, hs_int, hz_int, u_or_edge, v_int])
        cell_colors.append(c_rgb)
        is_face_cell.append(reg in (R_FACE, R_EYE_L, R_EYE_R))

Z = np.array(cell_colors, dtype=np.float32)
face_mask_arr = np.array(is_face_cell, dtype=bool)
criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1.0)

_, face_lbls, face_centers = cv2.kmeans(Z[face_mask_arr], 40, None, criteria, 4, cv2.KMEANS_PP_CENTERS)
_, body_lbls, body_centers = cv2.kmeans(Z[~face_mask_arr], 40, None, criteria, 4, cv2.KMEANS_PP_CENTERS)

centers = np.vstack([face_centers, body_centers])
centers = np.clip(np.round(centers), 0, 255).astype(int)
palette_hex = [f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}" for c in centers]

f_idx = 0
b_idx = 0
for i in range(len(raw_cells)):
    if face_mask_arr[i]:
        raw_cells[i][2] = int(face_lbls[f_idx][0])
        f_idx += 1
    else:
        raw_cells[i][2] = int(40 + body_lbls[b_idx][0])
        b_idx += 1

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
    f.write("// Auto-generated Living Color ASCII Portrait data (For Pushti — Radiant Portrait)\n")
    f.write("window.PORTRAIT_DATA = " + json.dumps(data, separators=(",", ":")) + ";\n")

# Render verification preview WITH the velvety 34% color-tinted backing behind each crisp letter!
pw, ph = 820, 835
img = Image.new("RGB", (pw, ph), (2, 14, 18))
draw = ImageDraw.Draw(img)
cell_w = pw / COLS
cell_h = ph / ROWS
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", max(5, int(round(cell_h * 1.15))))
WORD_KERN = [-0.14, -0.08, -0.04, -0.02, 0.18, 0.12, 0.08, 0.04, 0.00, -0.04]

# Pass 1: Velvety dark-tinted self-color backing (eliminates checkerboard noise & greenish gaps!)
for c in raw_cells:
    col, row, cidx = c[0], c[1], c[2]
    r, g, b = centers[cidx]
    back_col = (int(r * 0.34), int(g * 0.34), int(b * 0.34))
    cx = (col + 0.5) * cell_w
    cy = (row + 0.5) * cell_h
    draw.rectangle([cx - cell_w * 0.72, cy - cell_h * 0.72, cx + cell_w * 0.72, cy + cell_h * 0.72], fill=back_col)

# Pass 2: Crisp 100% unclipped "BEST SISTER" letters on top!
for c in raw_cells:
    col, row, cidx = c[0], c[1], c[2]
    pIdx = (col + row * 3) % len(PHRASE)
    ch = PHRASE[pIdx]
    r, g, b = centers[cidx]
    x = (col + 0.5 + WORD_KERN[pIdx]) * cell_w
    y = (row + 0.5) * cell_h
    draw.text((x - cell_w * 0.4, y - cell_h * 0.5), ch, fill=(int(r), int(g), int(b)), font=font)

zoom = img.crop((int(pw * 0.16), int(ph * 0.08), int(pw * 0.78), int(ph * 0.64))).resize((550, 550), Image.LANCZOS)
side = np.hstack([np.array(img.resize((550, 550))), np.array(zoom)])
out = "/working_dir/c_b70c22e8f34dcfdf/artifacts/file_generation/ttl=63d/intermediate/pushti_v5_crown_check.png"
Image.fromarray(side).save(out)
print("Saved radiant verification preview:", out)
