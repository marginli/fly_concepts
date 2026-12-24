# fly_concepts 果蠅概念圖庫

網址：https://marginli.github.io/fly_concepts/ （repo marginli/fly_concepts，公開；使用者同意什麼都可以放）

## 使用者怎麼用
工作中說「加一個條目：……」→ 做一頁、推上網。說「刪掉條目 X」→ `./remove_entry.sh <編號>`。沒刪的條目永久保留。

網頁刪除（2026-11-03）：每個條目頁底部有「刪除這個條目」連結，開預填標題「刪除條目 <編號>」的 issue；`.github/workflows/delete-entry.yml` 只對 marginli 開的 issue 動作（刪資料夾、build.py、推送、關 issue）。`rebuild.yml`：github.com 上直接改 entries/ 時自動重建。因為 GitHub 端會自己推送，`publish.sh` 一開始先 `git pull --rebase --autostash`；手動 git 操作前也要先 pull。

## 加條目流程
1. 問清楚（或從要求判斷）要用哪一份資料：**每次都要指定**（MaleCNS／FlyWire／hemibrain／BANC），使用者沒說就問。
2. 建 `entries/YYYYMMDD-<英文短名>/`，內含：
   - `make.py`：產生 scene.json（3D）或 png（平面圖）；共用工具在 `lib/flylib.py`（MaleCNS 腦區外形、骨架、scene 格式）。參考 `entries/20261103-mb-kc/make.py`。
   - `meta.json`：title、date、dataset、tags、summary、scene（有 3D）、figs（有平面圖）。格式見 build.py 開頭。
   - `desc.html`：白話短說明（半頁內），外行讀得懂。
3. 說明文字交付前跑 cold-read skill：一個新冷讀者、一到兩輪，到沒有「看不懂」。
4. 本機測試：`python3 -m http.server` ＋ playwright（`executable_path=/usr/bin/google-chrome`、headless=False、DISPLAY=:20、swiftshader）截圖看 3D 有沒有出來。
5. `./publish.sh "add <編號>"`。GitHub Pages 約 1–2 分鐘後更新。

## 注意
- 用語：antennal lobe 一律寫「嗅葉」、mushroom body 一律寫「蕈狀體」（不用觸角葉、蘑菇體）。
- 座標：A1 管線 µm 框（同 brain_division）。MaleCNS up=−y、front=−z。其他資料庫要加 loader 時先確認與哪個框對齊，不同框的東西不要放同一個 scene。
- 檔案大小：單一 scene.json 盡量 < 10 MB（骨架用 keep_every 抽點、mesh 限面數）；GitHub 單檔上限 100 MB。
- MaleCNS 標籤體積的 z 原點是 −191（不是管線框的 −175），flylib 的 LABEL_ORIGIN 已處理；判斷骨架點在哪區用 mcns_region_at()。說明裡寫的「經過哪區」要先用它核對。
- 參考物（全腦輪廓）用 `ref=True`，鏡頭取景不算它。
- three.js 由 jsdelivr 載入 three@0.160.0（importmap 在 build.py）。
- 點雲可逐點上色：`points_item(..., colors=N×3 RGB)`（viewer 用 vertexColors），例如突觸密度；範例 entries/20261103-pb-lpu-200/make.py。
- 3D 視窗右上角可加色條：`write_scene(..., legend={"title","colors","ticks","note"})`。縮放範圍與 near/far 由 viewer 依場景大小自動設（2026-11-03 修：原本縮太遠會超過 far 而全白）。
- 滾輪縮放由 viewer 自己處理：每次約 12%，200 毫秒內連續的滾輪事件只算一次（有些滑鼠／遠端桌面一格送多個事件）；另有「放大／縮小」按鈕。three.js 內建的會除以 (devicePixelRatio|0)，瀏覽器縮放 <100% 時一格到底（2026-11-03 修）。build.py 給 viewer.js、scene.json 加 ?v=<viewer 雜湊>，改 viewer 後瀏覽器會抓新版。

## 互動 DEMO 條目（meta.json 的 embed）
- `"embed": {"src": "demo.html", "height": N}` 用 iframe 嵌入；demo 若在 iframe 內 `parent.postMessage({demoH: 高度}, "*")`，條目頁會自動把 iframe 調成那個高度（範例見 `entries/20261110-six-actions/demo.html` 開頭的 script）。
- 回報高度**不可用 `document.documentElement.scrollHeight`**：它至少等於 iframe 目前高度，外層又加 4 px，兩邊互相觸發 resize，框會一直變長（2026-11-20 otf-learning 踩過）。要量內容容器的底（例：`.wrap.getBoundingClientRect().bottom`＋body 邊距），且高度沒變就不送。
- `"desc_wide": true`：下方說明欄和上方同寬（預設限 760px）。
- `"full_width": true`：整頁不限寬（預設 1100px），欄寬隨視窗大小變，DEMO 在 iframe 內也不限寬。
- `"desc_collapse": true`：說明欄除第一節外，每節包成可收合的 details（預設收合）。

## 神經元畫板（entries/20261127-neuron-board，2026-11-27）
使用者說「畫某某神經元」「在畫板加……」→ 不另開條目，在畫板加一個畫面：
1. 確認資料集（mcns／fw／banc，沒說就問）。
2. `cd entries/20261127-neuron-board && python3 draw.py --ds fw --neurons "MBON01,MBON02" --side R [--max-per-type 5] [--regions auto|none|A,B] [--title …] [--id …] [--note …]`。產生 `views/<id>.json` 並加到 `views.json` 最前面；`--remove <id>` 刪畫面。
3. `python3 build.py`、本機截圖看一下、`./publish.sh "neuron-board: add <id>"`。
- 共用讀取工具 `lib/flyds.py`：三份資料的腦區標籤、註記（型別→編號）、骨架、腦區外形（快取在 `~/.cache/fly_concepts`）。
- 座標各自獨立：mcns 上 −y 前 −z；fw（FC12 框，標籤用 thre/t8 加寬版）上 +y 前 +z，左右與另兩份相反；banc（原生 µm）上 +z 前 −y（11-27 用萼／葉／嗅葉／GNG 重心確認；先前寫的 −y／−z 是錯的）。
- MaleCNS 腦 80 區；腹神經索 24 區 11-30 起另有 flyds.mcns_vnc_mesh／mcns_cns_region_names（見下方迴路畫板），畫板 draw.py 還沒用；BANC 有腦 75＋腹神經索 26 區。
- 骨架點數全部合計上限 15 萬（draw.py 的 MAX_PTS），APL 單顆畫面約 0.5–1.7 MB。
- 突觸：`--show fibre,pre,post`（syn＝pre,post；預設 fibre）。pre＝輸出點紅、post＝輸入點藍（固定色），有畫突觸時纖維改用不含紅藍的色盤。合計上限 12 萬點（MAX_SYN，超過隨機抽樣，表上列全部數量）。APL 纖維＋突觸約 3.5 MB。
- 突觸索引 `lib/build_syn_index.py` 建在 /mnt/sda1/work1/fly_concepts_syn/<ds>/（依神經元排序；mcns 由 syn-points 換管線框、fw 由 syn_w5 用 t1 仿射、banc 由 parquet ×(16,16,45) nm）；讀取 `flyds.synapses(ds, id, end)`。fw、banc 的 pre 原始是一個連結一列，讀取時同位置去重。
- 上下游（11-27）：`--partners up,down`（也可 pre／post／both；up＝送訊號給它的上游綠、down＝下游橙，主角改黑）、`--partner-top 10`、`--partner-min 5`、`--partner-type "^ORN_"`（型別正規式；總數仍列全部）。連結數來自 `flyds.partners()`／`flyds.EDGES`：mcns connectome-weights traced-only、fw proofread_connections_783（依腦區分列，加總）、banc edgelist_simple_v3；每次查詢 < 3 秒。views.json 的 `partners` 欄由 demo.html 的 partnersHtml() 顯示。`--partner-top 0`＝全部（連結對象另有一份 15 萬點上限、均勻抽點；超過 30 顆時面板同型別合成一項，demo 只列前 30 顆）。`--syn-partner-type "^ORN_"`：只畫和該型別相接的突觸點（pre 留接收方至少一顆符合的、去重；post 留送出方符合的），來源 `flyds.synapse_pairs()`（mcns syn-partners traced-only 約 15 秒、fw syn_w5、banc parquet 約 1 分鐘），表上括號列全部數量。BANC edgelist 的總數比突觸點少（APL 上游 16,574 vs 輸入點 23,736），未查原因。
- 篩掉某型別（11-30）：`--partner-type "^(?!ORN_)" --partner-type-desc "ORN 以外（含沒有型別的）"`；desc 存在 partners[d].filt_desc，頁面用它代替規則運算式。連結對象點數超過 MAX_PTS×1.2 時，draw.py 用 prune_twigs 逐步剪掉短於 1、2、4…32 µm 的末端小枝（LN 分支多，光靠 keep_every 降不下來；10515 ORN 以外 634 顆：剪到 8 µm，15.8→6.6 MB）。
- 出處（11-30）：`--partner-origin` 依進腦神經（flyds.nerves：mcns entryNerve、fw nerve；banc 無）把連結對象分「觸角（AN）／上顎鬚（MxLbN）」×只上游／只下游／兩邊都是，六組各一固定色（ORIGIN_SPLIT_COLORS：觸角綠藍青、上顎鬚橙洋紅紫，組內不調深淺），並畫黃色斷端（觸角取最前端點、上顎鬚取最下端點；MaleCNS 觸角 ORN 在嗅葉前表面就斷，上顎鬚的斷在腦下方神經束、高低不一）。views.json 存 `partner_origin`，demo 顯示出處表＋頭部正面示意 SVG（HEAD_SVG）。
- 選單（11-30）：左欄清單改成上方兩層下拉（神經元＝同一組主角 id 的畫面歸一組，畫面名去掉開頭的資料集＋神經元名）＋搜尋框（URL 參數 q）；刪除＝「從選單刪除這個畫面」，「已刪除（N）」彈出框逐一還原。版面變兩欄（3D＋文字／面板）。
- 骨架來源（11-30 查）：mcns 用 swc_pipe（CMU_research/A1_maleCNS/mcns/m3_skeleton.py：原始 skeletons-swc 換管線框、以離 somaLocation 最近的節點為根、重取樣約 4–5 µm、半徑歸零）；沒有剪 soma 或主幹，soma 只剩根節點一點、不畫球。
- 版面（11-30）：demo.html 桌機固定一個螢幕高，三欄（清單／3D＋下方文字／面板）各自捲動、overscroll-behavior:contain；demo 送 demoH:"screen"，build.py 把 iframe 設成 calc(100vh - 8px)；寬度 ≤820px 改回上下排、照內容高度。
- 上下游都畫時（11-30）：draw.py 把連結對象拆成「只在上游（綠）／只在下游（橙）／兩邊都是（紫，每顆只畫一次，標「上 a／下 b」）」三組，views.json 存 `partner_split`，demo 顯示重疊數。11-30 前畫的 mcns-10515-partners 仍是舊的上／下兩組。
- 感覺／非感覺（11-30）：非出處模式的上下游畫面，三組各再分感覺（superclass 含 "sensory"）與非感覺，六色固定：綠/青、橙/洋紅、紫/藍（`SENS_COLORS`），`partner_split` 多 `*_sens` 欄。出處模式（ORN）不分。

## 神經元迴路畫板（entries/20261130-neuron-loops，2026-11-30）
使用者說「畫這些迴路」「把 N 節點的迴路畫上去」→ 在這個條目加畫面，不另開條目：
1. 迴路來自 `~/claude_yilan/MB/neuron_loop`（`scripts/find_loops.py 門檻 data [sensory] [最大節點數]` 產生 `data/loops_k{K}_thr{THR}{_sensory}{_kMAX}.parquet`）。
2. `cd entries/20261130-neuron-loops && python3 draw_loop.py --thr 150 --k 8 --sensory --kmax 10 --all`（或 `--rank 1,3`）；`--remove <id>`。一次掃 syn-partners 取每條迴路連結的突觸（約 1 分鐘）。11-30 起共用檔：纖維存 `neurons/<編號>.json`、輪廓存 `shared/outline.json`，`views/<id>.json` 只存引用（seg_src、src＋idx）與突觸點，demo.html 讀進來組成 scene 再用 Blob URL 交給 mount；每畫面約 25 KB（原本 0.75 MB，221 個畫面從 170 MB 降到 6.6 MB）。12-01 加 5 節點 264 個、4 節點 114 個、3 節點 36 個，共 635 個畫面。
3. 畫面：每顆神經元一色（COLORS 15 色）、連結突觸點（畫在接收端位置、用送出端顏色）、腦＋腹神經索輪廓；demo 有迴路示意圖（方塊＝感覺神經元）與表格；預設視角 `mount(..., {initial: "上面腦在上"})`（viewer 11-30 加 opts.initial，其他條目不受影響）。
- MaleCNS 腹神經索：`flyds.mcns_vnc_mesh()`（malecns-vnc-neuropil-roi-v0 1024 nm 解碼、管線 µm＝原生 µm＋frame shift，骨架 88% 落在內、位移 0 最好）、`flyds.mcns_cns_region_names(pts)`（腦 80 區優先，其次腹神經索 24 區）。左右已核對（LegNp(T1)(R) 與 AL_R 同側）。

## 離心路徑畫板（entries/20261202-cfn-paths，2026-12-02）
使用者在 `~/claude_yilan/MB/centrifugal_neuron/paths/cfn_paths.xlsx`「路徑」工作表加列（編號、名稱、神經元 bodyId 用 → 分隔、備註）→ `cd entries/20261202-cfn-paths && python3 draw_paths.py`（掃 syn-partners 約 1 分鐘；會重算並覆寫 xlsx 的「自動」欄，原檔備份 .bak.xlsx；xlsx 刪掉的列網頁也拿掉）→ `python3 build.py` → `./publish.sh "cfn-paths: …"`。
- 離心突觸依 MB/centrifugal_neuron 報告定義 1–3（data_chain/back_pairs70_minA5.parquet，看 (送出, 接收, 腦區)）；% 分母＝送出方全身輸出（data_def3/def3_counts_minA5.parquet out_all）。
- 程式架構照迴路畫板（neurons/ 共用纖維、shared/outline.json）；大點＝離心突觸、小淡點＝同段其他突觸。draw_paths.py 只畫 MaleCNS 的列。
- 12-13 加 FlyWire／BANC：xlsx「路徑」工作表多一欄「資料集」（空白＝MaleCNS；FlyWire、BANC）。這兩種列由 `python3 draw_paths_ds.py [--only …]` 畫（BANC 每顆送出方掃一次突觸表約 1 分鐘）；兩支程式都保留對方在 views.json 的項目，依 xlsx 順序排。數字取自 MB/centrifugal_neuron_flywire/data、MB/centrifugal_neuron_banc/data（pairs、back_pairs70、def3_counts、post_pairs）；點位置用 flyds.synapse_pairs，大點／小點依點所在腦區判定（只比基本名）；部位只有最後一段（骨架切法），views.json 有 ds、comp_src="skeleton"，demo.html 的 skelTxt() 改寫說明；纖維 neurons/<ds>_<id>.json、腦區 shared/regions_<ds>.json、輪廓 shared/outline_<ds>.json。P37–P39（三份都有的路徑，挑法 MB/centrifugal_neuron_banc/scripts/common_paths.py）各有 MaleCNS、-FW、-BANC 三個畫面。
- 12-02 加：xlsx 自動欄「感覺路徑（自動）」由 draw_paths.py 的 pathways() 判定（各段離心突觸所在站，在同一路徑能逐段往前；聽覺與機械合一類），網頁標題與選單標【路徑】。
- 「N 段離心路徑裡突觸數／% 最多」的挑法（P1–P10）：只用定義 3 主名單、每段指定一站（MB/centrifugal_neuron/scripts/chain_station.py 的 E 表，per (b,a,路徑,站)），站逐段往前；依最弱段排名、並列取合計最大；% 分母＝送出方全身輸出；「每段至少 5 個」版另列（P7、P8）。
- 12-02 加「加總 % 樹」：xlsx 工作表「加總樹」（編號、名稱、起點、感覺路徑、段數、每層最多）→ `python3 draw_trees.py`（約 5–10 分鐘；樹計算在 MB/centrifugal_neuron/scripts/sum_tree.py：build_tree 依起點自己的最大 X 二分、每層挑收最多的 cap 顆；pick_root 找全體最大 X、並列取起點交棒最高）。views.json 裡 kind="tree"；demo 選單分兩組（optgroup），樹用 treeDiagram()。draw_paths.py 重寫 views.json 時原樣保留 tree 項目（排在路徑後面）；draw_trees.py 只動 tree 項目。
- 12-09 加 MaleCNS 腦區底圖：`regions.py` 產生 shared/regions.json（腦 80 區、1500 面、opacity 0.12；預設只開該畫面離心突觸點所在的腦區（regions.group(groups) 用 mcns_region_at 判定），其他 visible:false，demo.html 讀 src 項目時保留 visible:false、左右同名同色，2.5 MB），draw_paths.py／draw_trees.py 每個畫面最後一組都是 regions.group()；`python3 regions.py` 可補到既有畫面（已有就略過）。改透明度要先刪 shared/regions.json 再重跑。0.12 太濃會蓋住神經元。
- 12-09 viewer.js：mesh／任何條目若有 `tip` 欄，滑鼠移上去（未按鍵時）顯示該文字；用射線取最前面、目前可見的那個。沒有 tip 的條目不受影響。離心路徑畫板的 regions.json 每區都有 tip（代號＋英文全名＋常用中文＋左右，regions.py 的 FULL）。
- 12-09 離心路徑畫板加「離心突觸落在接收方的部位」：draw_paths.edge_comp() 用 (x,y,z,接收方) 對 syn-points 的 compartment（快取 ~/.cache/fly_concepts/cfn_comp_cache.json，新邊才掃，約 30 秒）；views.json 的 segs[i].comp、tree edges[i].comp＝{ax,de,ot}（路徑：這一對所有離心突觸；樹：只算該段指定站）。demo 摘要列整條路徑比例＋「感覺神經元整顆當軸突」版本，說明 COMP_NOTE 冷讀 3 輪。

## 神經元型別簡介（entries/20261209-cell-types，2026-12-09）
- MaleCNS v1.0 全部 11,751 型資料卡：`python3 make_cards.py`（約 1 分鐘；掃 syn-points primary、connectome-weights traced-only、body-neurotransmitters）→ data/index.json＋data/cards_000–239.json（約 9 MB）。
- 文獻簡介：intros/*.json（{型別: intro, refs[cite,doi,what], lit_level, note}），合併成 data/intros.json；寫作規則 intros/BRIEF.md，冷讀意見 COLDREAD1/2.md。12-09 先做離心路徑畫板用到的 72 型（21 有專門研究、51 只有命名），冷讀 8 輪；48 個 DOI 都用 Crossref 查過。
- 新增型別簡介：照 BRIEF.md 派代理查文獻 → 合併 → Crossref 核 DOI → 冷讀 → build。
- 連結方式：`../20261209-cell-types/?t=<型別>`（build.py 12-09 起把條目頁網址參數轉給 DEMO iframe）。離心路徑畫板表格的型別名已連過來（nmLink）。
- demo.html 有「名詞小辭典」（GLOSS），改說法時簡介與辭典要一致。

## 放電模擬（entries/20261216-firing-sim，2026-12-16）
使用者說「在放電模擬加一頁／加一個模擬」→ 不另開條目，在這個條目加畫面（views.json 一項＋views/<id>.json）：
1. 模擬在 bf_port（/home/wanju/work/from_desktopTC/back_firing_port_20261118/extracted/bf_port）跑：`doublestable/code/gus_grid.py`（左右味覺 8×8 強度、每組 10 隻、輸入 1.5 秒取最後 1 秒；環境變數 WSCALE、ZERO（1＝0.50 倍模型的歸零）、POST（撤掉後觀察秒數，記錄持續隻數）、OUTF；約 3–9 分鐘）。**12-16 起現行＝原始 MaleCNS 不歸零、全部連結 ×0.30**（`WSCALE=0.30 ZERO=0 POST=5 OUTF=gus_grid_w030_rates.npz`；×0.35 在右 400＋左 20／100 撤掉後停不下來，×0.30 全部 64 組乾淨）。最早的 0.50 倍歸零版（gus-w050）已從網頁拿掉。
2. `make.py`（用 bf_port 的 .venv：`.../bf_port/MB_simulation/.venv/bin/python make.py`）把細胞放電合成「型別×側」節點（側＝somaSide，沒有才用 rootSide；MaleCNS 的 rootSide 只有感覺神經元有）、模型實際的連結（歸零後，≥5 突觸，依上游傳遞物質分興奮／抑制）、層＝從味覺沿興奮連結（≥5）BFS 步數（同型左右取小）。型別層級 gus-w030 約 2,000 節點、2.9 MB。
3. demo.html：canvas 畫，同色線合成一條路徑一次畫（逐條畫 29 萬條太慢）；篩選改變時 refilter() 重算可見連結。新模擬若輸入不是左右兩條滑桿，要改 demo 的控制列。
4. 本機截圖：scratchpad 的 uv venv 裝 playwright，用系統 chrome headless。
5. 12-16 使用者要「同一類型畫一個節點」→ 加大類層級畫面（現為 gus-w030-super，預設，排第一）：味覺每側合成一個、其他依 superclass×側，37 節點；make.py 的 VIEWS 列出各畫面與分組（type／super）。節點存 r（全部平均）、ra（放電者平均）、f（放電比例），demo「顏色」選單切換；N<300 視為小圖：節點大小依顆數、線有箭頭和粗細、標籤常駐、連結預設 ≥1000。型別層級畫面（gus-w030）在選單第二項。圓圈內只寫編號（由上到下、由左到右），右欄有編號對照表；名稱畫在連結線下面。

## LPU 之間的感覺流量（entries/20261224-lpu-sense-flow，2026-12-24）
- 獨立 demo.html（自己的 three.js 場景，不用 viewer.js），讀 data.json（節點、連結的五種感覺流量）、mesh.json（51 站外形＋腦輪廓）、ln.json（每站 LN 骨架）。座標＝MaleCNS 原生 µm（董人龍小格地圖的框），顯示時上＝−y、前＝−z。
- `make.py` 要用 `/home/wanju/work/centrifugal_neuron/.venv/bin/python`（需要 scikit-image、fast-simplification，12-24 用 uv 裝進去），約 2 分鐘；讀 centrifugal_neuron 的 data_lpu_step2、data_lpu_mod（不重算感覺組成）。
- 流量＝(神經元在 A 的輸入 ÷ 在全部站＋腹神經索的輸入) × 在 B 的輸出 × 神經元的感覺組成；感覺入口＝感覺神經元在各站的輸出。入口位置是示意（正面平面上固定角度；嗅覺放嗅葉正前方）。
- 滑桿挑「連結」（兩站之間不分方向，依兩方向合計排序），挑中的連結兩個方向都畫成並排的兩條管子（12-24 改；原本依單一方向挑，反方向常落選）。
- 守恆版流量（每顆神經元送出的量不超過收到的量）只有規則草案、尚未採用：centrifugal_neuron/plans/lpu_flow_conserved_draft.md；使用者回答草案裡 4 題之前不要算、不要改頁面。
- 左欄三種畫法（實體／半透明＋LN／只畫參考點，參考點＝站的小格重心，也是路徑端點）。LN 先依纖維長度抽稀到每顆 ≤ 400 點，每站 ≤ 6,000 點。
- hub（15 站，data.json 節點 label=="hub"）：實體半透明（HUB_OP 0.6）加世界座標斜線紋（onBeforeCompile discard）；參考點用方塊；左欄「畫 hub」取消時 hub 與進出 hub 的路徑都不畫（shown()）。
- LN 骨架是 ~/fly_data/male_cns/skeletons_jrc2018u（JRC2018U 框），用 1,500 顆 LN 的突觸點擬合仿射＋局部修正換到原生 µm（未參與的 300 顆：中位數 2.0 µm）。
