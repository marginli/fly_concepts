#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""條目：纖維版 LPU（A1_fib）三份資料的成果網頁，用 iframe 嵌入。

網頁本身（約 187 MB，含每區全部局部神經元骨架）複製在本條目的 lpu/ 資料夾。
產生步驟（實驗室主機 ~/claude_linux/CMU_research/skeleton/）：
  1. bash run_all.sh 80 fw75 fc75          # 計算（F1 份額 → F4 併區 → F5 A1 管線 → F6 反覆切分 → F7 讀法 A）
  2. cd web && ~/anaconda3/bin/python3 build/export_data.py  （只更新一套用 --only 代號；export_all_ln、export_orig 也有 --only；整份重跑會洗掉 rl80）
  3. ~/anaconda3/bin/python3 build/export_all_ln.py --procs 6
  3b. ~/anaconda3/bin/python3 build/export_orig.py   # 原腦區外形與「最終區 ↔ 原腦區」重疊比例（腦區對應分頁、原腦區上色）
  4. python3 build/inject.py               # 把 build/rules.html、about.html 填進 site/index.html
  5. rsync -a web/site/ <本條目>/lpu/       # 複製進本條目，再在 fly_concepts 跑 ./publish.sh
2026-12-18 依使用者要求移除七套 MaleCNS 160 區分區（rls160、rln160a、rln160b、rlh160a、rlh160b、160、ds160）：
  刪掉 lpu/lnall/<代號>_r10、_r20、lpu/meshes/<代號>.bin、orig_<代號>.bin，並從 lpu/data/a1syn.json、orig.json 拿掉；
  只被這些分區用到的 lpu/neurons/*.bin（7,649 個）也刪掉。條目從 521 MB 降到 195 MB。
  之後若從實驗室主機重新 rsync，要排除這七套，否則會加回來（rsync -a 不會刪也會再複製進來）。
這支程式不產生任何檔案。"""
print(__doc__)
