// Hover labels: name the piece of the outfit under the mouse, with a line on what it is.
import * as THREE from 'three';

const G = {
  kasa: ['kasa', '笠', 'Woven straw hat, wide enough to hide the face. Worn by travellers and masterless samurai.'],
  kosode: ['kosode', '小袖', 'Short-sleeved kimono, the everyday robe and ancestor of the modern kimono.'],
  juban: ['juban', '襦袢', 'Under-kimono worn next to the skin; it shows in the V of the collar.'],
  eri: ['eri', '襟', 'Collar band edging the kimono opening.'],
  hakama: ['hakama', '袴', 'Wide pleated trousers tied at the waist, here gathered and bound at the calf for the road.'],
  obi: ['obi', '帯', 'Sash wound around the waist. It closes the kimono and holds both swords.'],
  kyahan: ['kyahan', '脚絆', 'Cloth shin wraps that support the legs on long walks.'],
  tabi: ['tabi', '足袋', 'Split-toe socks, so the sandal thong sits between the toes.'],
  waraji: ['waraji', '草鞋', 'Rope-straw sandals. Cheap, light, and worn through in a few days on the road.'],
  mask: ['fukumen', '覆面', 'Cloth wrapped over the lower face and neck, against dust and recognition.'],
  hair: ['hair', '髪', 'Tied back beneath the hat.'],
  do: ['dō', '胴', 'Cuirass of lacquered lames, laced together around the torso.'],
  watagami: ['watagami', '綿嚙', 'Shoulder straps that hang the dō from the shoulders.'],
  kusazuri: ['kusazuri', '草摺', 'Hanging tassets of laced lames that guard the hips and thighs.'],
  sode: ['sode', '袖', 'Large shoulder guards of laced lames, hanging free over the upper arms.'],
  kote: ['kote', '籠手', 'Armoured sleeves: cloth with metal splints over the forearm and the back of the hand.'],
  suneate: ['suneate', '臑当', 'Shin guards of metal splints, tied over the kyahan.'],
  katana: ['katana', '刀', 'The long sword: curved, single-edged, worn edge-up through the obi.'],
  tsuka: ['tsuka · tsuba', '柄・鍔', 'The hilt, cord-wrapped, and the guard between hilt and blade.'],
  saya: ['saya', '鞘', 'Lacquered wooden scabbard.'],
  sageo: ['sageo', '下緒', 'Cord that ties the scabbard to the obi.'],
  wakizashi: ['wakizashi', '脇差', 'Short companion sword. With the katana it makes the daishō, the pair only samurai could wear.'],
  rags: ['torn cloth', '襤褸', 'Tattered strips of an old garment, left to the wind.'],
};
// mesh name (from the Blender outfit) -> entry; laces and fittings belong to the piece they hold together
const MESH = {
  Kasa: 'kasa', KasaCord: 'kasa', Kosode: 'kosode', Juban: 'juban', Eri: 'eri', Hakama: 'hakama', HakamaTies: 'hakama',
  Obi: 'obi', Sash0: 'obi', Sash1: 'obi', Kyahan: 'kyahan', Tabi: 'tabi', Waraji: 'waraji', Mask: 'mask', Hair: 'hair',
  Do: 'do', DoLacing: 'do', Watagami: 'watagami', Kusazuri: 'kusazuri', KusazuriLacing: 'kusazuri', Sode: 'sode',
  SodeLacing: 'sode', Kote: 'kote', KoteSplints: 'kote', Suneate: 'suneate', Katana_Blade: 'katana', Katana_Hilt: 'tsuka',
  Katana_Wrap: 'tsuka', Katana_Saya: 'saya', Sageo: 'sageo', Wakizashi_Hilt: 'wakizashi', Wakizashi_Wrap: 'wakizashi',
  Wakizashi_Saya: 'wakizashi', Strip0: 'rags', Strip1: 'rags', Strip2: 'rags',
};

// GPU picking: draw the figure into one pixel under the cursor with a flat id colour per mesh and read
// it back. A CPU raycast against the skinned meshes costs ~300 ms (every vertex re-skinned); this is one draw.
export function createGarmentHover(renderer, camera, tip) {
  const dom = renderer.domElement;
  const target = new THREE.WebGLRenderTarget(1, 1);
  const px = new Uint8Array(4);
  const clear = new THREE.Color();
  let root = null, meshes = [], hulls = [], pickMats = [], pending = false, dragging = false, last = 0, x = 0, y = 0;
  const hide = () => { tip.hidden = true; dom.style.cursor = ''; };

  dom.addEventListener('pointermove', (e) => {
    if (e.pointerType !== 'mouse') return;
    x = e.clientX; y = e.clientY;
    pending = !dragging;
    if (!tip.hidden) place();
  });
  dom.addEventListener('pointerdown', () => { dragging = true; hide(); });
  window.addEventListener('pointerup', () => { dragging = false; });
  dom.addEventListener('pointerleave', () => { pending = false; hide(); });

  function place() {
    const w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = `${Math.min(x + 18, innerWidth - w - 12)}px`;
    tip.style.top = `${Math.min(y + 18, innerHeight - h - 12)}px`;
  }

  function pick() {
    const mats = meshes.map((o) => o.material);
    meshes.forEach((o, i) => { o.material = pickMats[i]; });
    hulls.forEach((o) => { o.visible = false; });
    const alpha = renderer.getClearAlpha(); renderer.getClearColor(clear);
    const tone = renderer.toneMapping; renderer.toneMapping = THREE.NoToneMapping;
    camera.setViewOffset(innerWidth, innerHeight, Math.round(x), Math.round(y), 1, 1);
    renderer.setRenderTarget(target);
    renderer.setClearColor(0x000000, 1);
    renderer.clear();
    renderer.render(root, camera);
    renderer.readRenderTargetPixels(target, 0, 0, 1, 1, px);
    renderer.setRenderTarget(null);
    camera.clearViewOffset();
    renderer.setClearColor(clear, alpha); renderer.toneMapping = tone;
    hulls.forEach((o) => { o.visible = true; });
    meshes.forEach((o, i) => { o.material = mats[i]; });
    const id = px[0] | (px[1] << 8);
    return id ? meshes[id - 1] : null; // the body is drawn too, so skin in front of a garment hides its label
  }

  return {
    setTargets(r) {
      root = r;
      r.traverse((o) => {
        if (!o.isMesh) return;
        if (o.name.endsWith('_ink')) { hulls.push(o); return; }
        const id = meshes.push(o);
        pickMats.push(new THREE.MeshBasicMaterial({ color: new THREE.Color((id & 255) / 255, (id >> 8) / 255, 0), fog: false }));
      });
    },
    // called from the render loop before the main render: at most ~12 picks a second, only after the mouse moved
    update(now) {
      if (!pending || !root || now - last < 80) return;
      pending = false; last = now;
      const g = G[MESH[pick()?.name]];
      if (!g) return hide();
      tip.querySelector('.g-name').textContent = g[0];
      tip.querySelector('.g-kanji').textContent = g[1];
      tip.querySelector('.g-text').textContent = g[2];
      tip.hidden = false;
      dom.style.cursor = 'help';
      place();
    },
  };
}
