// fly_concepts 共用 3D 檢視器：讀 scene.json（格式見 lib/flylib.py），畫腦區外形、神經元骨架、點雲。
// 用法：<div id="view"></div><div id="panel"></div>
//       <script type="module">import {mount} from "../../lib/viewer.js"; mount("scene.json");</script>
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

function css(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export async function mount(url, opts = {}) {
  const host = document.getElementById(opts.view || "view");
  const panel = document.getElementById(opts.panel || "panel");
  const scene = await (await fetch(url)).json();

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(window.devicePixelRatio);
  host.appendChild(renderer.domElement);
  const s3 = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(35, 1, 1, 20000);
  const ctl = new OrbitControls(cam, renderer.domElement);
  ctl.enableDamping = true;
  s3.add(new THREE.AmbientLight(0xffffff, 0.7));
  const dl = new THREE.DirectionalLight(0xffffff, 0.8);
  s3.add(dl);

  const box = new THREE.Box3();
  const objs = [];
  for (const g of scene.groups) {
    g._objs = [];
    for (const it of g.items) {
      let o;
      if (it.kind === "mesh") {
        const geo = new THREE.BufferGeometry();
        geo.setAttribute("position", new THREE.Float32BufferAttribute(it.v, 3));
        geo.setIndex(it.f);
        geo.computeVertexNormals();
        // it.c（選用，12-28）：每個頂點一組 RGB（0–1），例如同一個外形裡每一塊各一色；沒有就整個用 it.color
        if (it.c) geo.setAttribute("color", new THREE.Float32BufferAttribute(it.c, 3));
        o = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({
          color: it.c ? 0xffffff : it.color, vertexColors: !!it.c, transparent: it.opacity < 1, opacity: it.opacity,
          depthWrite: it.opacity >= 0.6, side: THREE.DoubleSide }));
      } else if (it.kind === "lines") {
        const pos = [];
        for (const s of it.seg) for (let k = 0; k + 5 < s.length; k += 3) pos.push(s[k], s[k + 1], s[k + 2], s[k + 3], s[k + 4], s[k + 5]);
        const geo = new THREE.BufferGeometry();
        geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
        o = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: it.color }));
      } else if (it.kind === "points") {
        const geo = new THREE.BufferGeometry();
        geo.setAttribute("position", new THREE.Float32BufferAttribute(it.p, 3));
        // it.c（選用）：每點一組 RGB（0–1），例如依數值上色的點雲；沒有就整組用 it.color
        if (it.c) geo.setAttribute("color", new THREE.Float32BufferAttribute(it.c, 3));
        o = new THREE.Points(geo, new THREE.PointsMaterial({ color: it.c ? 0xffffff : it.color, vertexColors: !!it.c,
          size: it.size, sizeAttenuation: true, transparent: it.opacity !== undefined, opacity: it.opacity ?? 1 }));
      }
      if (!o) continue;
      o.visible = it.visible !== false;
      if (it.tip) o.userData.tip = it.tip;
      o.geometry.computeBoundingBox();
      if (!it.ref) box.union(o.geometry.boundingBox);  // ref＝參考物（全腦輪廓等），不參與鏡頭取景
      if (it.ref) o.renderOrder = -1;
      s3.add(o); objs.push(o); g._objs.push([it, o]);
    }
  }

  // 12-09 滑鼠移到有 it.tip 的網格（例如腦區）上時顯示名稱；沒有 tip 的條目不受影響。
  const tipObjs = objs.filter((o) => o.userData.tip);
  if (tipObjs.length) {
    host.style.position = "relative";
    const tipEl = document.createElement("div");
    tipEl.style.cssText = "position:absolute;pointer-events:none;background:rgba(30,30,30,.85);color:#fff;font-size:13px;padding:3px 7px;border-radius:4px;white-space:nowrap;display:none;z-index:5";
    host.appendChild(tipEl);
    const rc = new THREE.Raycaster(), mp = new THREE.Vector2();
    let pend = null;
    renderer.domElement.addEventListener("pointermove", (e) => {
      if (e.buttons) { tipEl.style.display = "none"; return; }   // 拖曳旋轉時不顯示
      const r = renderer.domElement.getBoundingClientRect();
      pend = [e.clientX - r.left, e.clientY - r.top, r.width, r.height];
    });
    renderer.domElement.addEventListener("pointerleave", () => { pend = null; tipEl.style.display = "none"; });
    (function hov() {
      requestAnimationFrame(hov);
      if (!pend) return;
      const [x, y, w, h] = pend; pend = null;
      mp.set(x / w * 2 - 1, -y / h * 2 + 1); rc.setFromCamera(mp, cam);
      const hit = rc.intersectObjects(tipObjs.filter((o) => o.visible), false)[0];
      if (!hit) { tipEl.style.display = "none"; return; }
      tipEl.textContent = hit.object.userData.tip;
      tipEl.style.left = Math.min(x + 14, w - tipEl.offsetWidth - 4) + "px"; tipEl.style.top = (y + 14) + "px";
      tipEl.style.display = "block";
    })();
  }

  
  if (box.isEmpty()) for (const o of objs) box.union(o.geometry.boundingBox);
  const center = box.getCenter(new THREE.Vector3());
  const radius = box.getSize(new THREE.Vector3()).length() / 2 || 100;
  // 縮放範圍與可視距離跟著場景大小走：避免縮太遠超過最遠可視距離（畫面變空白）或鑽進物體裡
  ctl.minDistance = radius * 0.35;
  ctl.maxDistance = radius * 12;
  // 滾輪縮放自己處理：three.js 內建的會除以 (devicePixelRatio|0)，瀏覽器縮放 <100% 時變成除以 0，滾一格就到底。
  // 這裡每一格固定縮放約 12%（觸控板的小幅連續滾動依幅度按比例，單次最多一格）。
  ctl.enableZoom = false;
  window.__flyview = { cam, ctl };            // 除錯用：在主控台看鏡頭距離
  // 很短時間內連續來的滾輪事件只算一次：有些滑鼠／遠端桌面滾一格會送出好幾個事件，否則一格就縮到底。
  let lastWheel = 0;
  function zoomBy(sign) {
    const off = cam.position.clone().sub(ctl.target);
    const d = Math.min(Math.max(off.length() * Math.exp(sign * 0.12), ctl.minDistance), ctl.maxDistance);
    cam.position.copy(ctl.target).add(off.setLength(d));
    ctl.update();
  }
  renderer.domElement.addEventListener("wheel", (e) => {
    e.preventDefault();
    if (!e.deltaY) return;
    const now = performance.now();
    if (now - lastWheel < 200) return;       // 200 毫秒內最多縮放一次（每次約 12%）
    lastWheel = now;
    zoomBy(Math.sign(e.deltaY));             // 往下滾＝拉遠
  }, { passive: false });
  cam.near = radius / 300;
  cam.far = radius * 40;
  cam.updateProjectionMatrix();
  const up = new THREE.Vector3(...(scene.up || [0, 1, 0]));
  const front = new THREE.Vector3(...(scene.front || [0, 0, 1]));
  const side = new THREE.Vector3().crossVectors(up, front);
  function look(dir, upv) {
    cam.position.copy(center).addScaledVector(dir.clone().normalize(), radius * 3.2);
    cam.up.copy(upv);
    ctl.target.copy(center);
    cam.lookAt(center);
    ctl.update();
  }
  const views = { "正面": () => look(front, up), "側面": () => look(side, up), "上面": () => look(up, front.clone().negate()),
                  "放大": () => zoomBy(-1), "縮小": () => zoomBy(1) };
  if (opts.initial === "上面腦在上") look(up, front);   // 從背面往下看、腦在畫面上方（迴路畫板用）
  else (views[opts.initial] || views["正面"])();   // opts.initial：預設視角（正面／側面／上面）

  function resize() {
    const w = host.clientWidth, h = host.clientHeight;
    renderer.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix();
  }
  new ResizeObserver(resize).observe(host); resize();
  (function tick() { requestAnimationFrame(tick); ctl.update(); dl.position.copy(cam.position); renderer.render(s3, cam); })();

  // 色條（scene.legend，選用）：{title, colors:[hex…由低到高], ticks:[[位置0–1, 標籤]…], note}
  if (scene.legend) {
    const L = scene.legend;
    host.style.position = "relative";
    const box2 = document.createElement("div");
    box2.style.cssText = "position:absolute;right:10px;top:10px;background:rgba(255,255,255,.85);border-radius:6px;padding:6px 8px;font-size:12px;line-height:1.3;color:#222;pointer-events:none;max-width:170px";
    const grad = `linear-gradient(to top, ${L.colors.map((c, i) => `${c} ${(100 * i / (L.colors.length - 1)).toFixed(1)}%`).join(",")})`;
    let ticks = "";
    for (const [pos, lab] of L.ticks || []) ticks += `<div style="position:absolute;left:22px;bottom:${(pos * 100).toFixed(1)}%;transform:translateY(50%);white-space:nowrap">— ${lab}</div>`;
    box2.innerHTML = `<div style="font-weight:600;margin-bottom:4px">${L.title}</div>
      <div style="position:relative;height:150px;width:110px"><div style="position:absolute;left:0;top:0;bottom:0;width:16px;background:${grad};border:1px solid #888"></div>${ticks}</div>
      ${L.note ? `<div style="margin-top:4px;color:#555">${L.note}</div>` : ""}`;
    host.appendChild(box2);
  }

  // 控制面板：視角按鈕＋每組、每項的勾選
  if (panel) {
    const bar = document.createElement("div"); bar.className = "views";
    for (const [k, f] of Object.entries(views)) {
      const b = document.createElement("button"); b.textContent = k; b.onclick = f; bar.appendChild(b);
    }
    panel.appendChild(bar);
    for (const g of scene.groups) {
      const d = document.createElement("details"); d.open = g.items.length <= 12;
      const sm = document.createElement("summary");
      const gc = document.createElement("input"); gc.type = "checkbox";
      gc.checked = g._objs.some(([, o]) => o.visible);
      gc.onclick = (e) => { e.stopPropagation(); for (const [, o] of g._objs) o.visible = gc.checked; d.querySelectorAll("li input").forEach((c) => (c.checked = gc.checked)); };
      sm.append(gc, " " + g.name); d.appendChild(sm);
      const ul = document.createElement("ul");
      for (const [it, o] of g._objs) {
        const li = document.createElement("li"); const lb = document.createElement("label");
        const c = document.createElement("input"); c.type = "checkbox"; c.checked = o.visible;
        c.onchange = () => (o.visible = c.checked);
        const sw = document.createElement("span"); sw.className = "sw"; sw.style.background = it.color;
        lb.append(c, sw, " " + it.name); li.appendChild(lb); ul.appendChild(li);
      }
      d.appendChild(ul); panel.appendChild(d);
    }
  }
}
