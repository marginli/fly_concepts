# -*- coding: utf-8 -*-
"""把判斷圖轉成網頁用的 JPG，並剪出展示影片。demo.html 是手寫的。
用法：python3 make.py <判斷圖資料夾>（需要 Pillow 與 ffmpeg；原始影像不在這個 repo 裡）"""
import os, subprocess, sys
from PIL import Image
S = sys.argv[1]; D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "img")
for n in ("cross_raw cross_col cross_w ang_2_0 ang_3_0 weak_raw weak_col cont_raw cont_col sec_cont branch_raw branch_col branch_w "
          "far_raw far_col sec_far far_w61 far_w79p far79_raw far79_colp raw_slab lab_slab").split():
    im = Image.open(f"{S}/{n}.png").convert("RGB")
    if im.width == 1330: im = im.resize((900, 900), Image.LANCZOS)
    im.save(f"{D}/{n}.jpg", quality=88)
# 只取前 13.6 秒：原始影像、分開後的上色
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{S}/golgi_20s.mp4", "-t", "13.6", "-an", "-c:v", "libx264", "-crf", "25",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", f"{D}/spin.mp4"], check=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "10", "-i", f"{D}/spin.mp4", "-frames:v", "1", f"{D}/poster.jpg"], check=True)
