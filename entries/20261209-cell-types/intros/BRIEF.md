# 任務：替果蠅神經元型別寫白話簡介（查證過的文獻）

輸入：同資料夾的 `<組名>.csv`，每列一個 MaleCNS v1.0（雄果蠅中樞神經連結體，Berg et al. 2025）的型別，含顆數、大類（superclass）、FlyWire／hemibrain 對應名稱、別名、受器、進腦神經。
輸出：同資料夾 `<組名>.json`，格式：
{"型別名": {"intro": "繁體中文簡介", "refs": [{"cite": "作者 年份, 期刊", "doi": "10.xxx", "what": "這篇支持簡介的哪一句"}], "lit_level": "有專門研究|只有命名或分類論文|沒有找到文獻", "note": "給審稿者的備註（可空）"}}

## 查證規則（最重要）
- 每一個關於功能、形態、發育、行為的說法，都要有你實際讀過（至少摘要）的論文支持，寫進 refs，doi 必須是真的。用 PubMed 工具（mcp__claude_ai_PubMed__search_articles、get_article_metadata、get_full_text_article）或 WebSearch／WebFetch 查。查不到就不寫，不可以憑記憶或推測補。
- 很多中央腦型別（例如 CB 開頭、WED／SAD／PS／PLP 加編號）只在大型連結體論文裡被命名（hemibrain Scheffer 2020、Schlegel 2024 FlyWire 型別、Dorkenwald 2024、MaleCNS Berg 2025、視葉 Nern 2025 等），沒有專門研究。這種情形 lit_level 寫「只有命名或分類論文」，intro 只寫它的命名來源與名字的意思（例如 WED＝wedge 楔形區的神經元），不要編功能。
- 名字的意思要照原論文的命名規則解釋（例如 MBON＝蕈狀體輸出神經元、LN＝局部神經元、JO＝Johnston 器官、ORN_DP1m＝投射到嗅葉 DP1m 小球的嗅覺受器神經元）。
- MaleCNS 的型別名稱可能和 FlyWire 或 hemibrain 不同（csv 有對應名稱），查文獻時用所有名稱查。
- 不要寫連結體數字（顆數、突觸數、腦區比例）：網頁的資料卡會自動顯示。也不要寫「離心」相關的內容。

## 寫法
- 2–5 句，外行讀者看得懂：術語第一次出現時用括號白話說明。用語：mushroom body 寫「蕈狀體」、antennal lobe 寫「嗅葉」。
- ASD-STE100 中文風格：短句、主動語態、一句一件事、術語固定。
- 只寫文獻說的，不引申。不確定的用「文獻推測」並註明出處。
- 每組完成後，把 json 寫好，最後回報：完成幾型、各 lit_level 的數目、哪些型別查不到。
