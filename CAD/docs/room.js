// Shared white room for the 3D views: a CLOSED box (floor, 4 walls, ceiling) with soft AO at the edges, real soft
// shadows from one key light, and soft environment reflections. Y is up (viewer space).
//   const room = makeRoom(THREE, scene, renderer, {center, size, floorY, dims});
//   room.shadowsDirty()             // shadows render once; call after any caster moves or changes
//   room.update(cam)               // call every frame (hides the floor only if the camera is somehow below it)
//   room.clampCamera(cam, controls) // call every frame after controls.update(): keeps the camera inside the room
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';

export function makeRoom(THREE, scene, renderer, {center, size, floorY, dims = [size * 0.8, size * 0.34], half = size * 3.5, height = size * 3.2} = {}) {
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate = false; renderer.shadowMap.needsUpdate = true;   // static room: shadow re-rendered only on shadowsDirty()
  scene.background = new THREE.Color(0xecebe8);
  const pmrem = new THREE.PMREMGenerator(renderer), envScene = new RoomEnvironment();
  scene.environment = pmrem.fromScene(envScene, 0.04).texture; pmrem.dispose(); envScene.dispose?.();
  scene.environmentIntensity = 0.5;

  const key = new THREE.DirectionalLight(0xfff8ee, 1.6);
  key.position.copy(center).add(new THREE.Vector3(-1.0, 0.8, 0.25).multiplyScalar(size * 1.4)); key.target.position.copy(center);
  key.castShadow = true; key.shadow.mapSize.set(2048, 2048); key.shadow.bias = -0.0008; key.shadow.normalBias = 0.02 * size / 10; key.shadow.radius = 6;
  const e = size * 1.1;
  Object.assign(key.shadow.camera, {left: -e, right: e, top: e, bottom: -e, near: size * 0.2, far: size * 5});
  scene.add(key, key.target);
  scene.add(new THREE.HemisphereLight(0xffffff, 0xe6e4df, 0.28));
  const fill = new THREE.DirectionalLight(0xffffff, 0.2); fill.position.copy(center).add(new THREE.Vector3(1, 0.5, 0.6).multiplyScalar(size)); scene.add(fill);

  const grad = (stops, h = 256) => { const c = document.createElement('canvas'); c.width = 4; c.height = h; const g = c.getContext('2d');
    const gr = g.createLinearGradient(0, h, 0, 0); stops.forEach(([p, col]) => gr.addColorStop(p, col)); g.fillStyle = gr; g.fillRect(0, 0, 4, h);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; };
  // a little emissive keeps the walls from going dark on the side away from the key light
  const mat = (color, map) => new THREE.MeshStandardMaterial({color: map ? 0xffffff : color, map: map || null, roughness: 0.95, metalness: 0, envMapIntensity: 0.25,
    emissive: 0xffffff, emissiveMap: map || null, emissiveIntensity: map ? 0.32 : 0});
  const wallTex = grad([[0, '#cfcdc8'], [0.06, '#dedcd8'], [0.25, '#eceae7'], [0.8, '#f1f0ed'], [0.94, '#ebe9e5'], [1, '#dddbd6']]);   // AO at floor and ceiling edges
  const fy = (floorY ?? center.y - size * 0.2) - 0.6, W = half, H = height, cy = fy + H / 2;
  const plane = (w, h, m) => { const p = new THREE.Mesh(new THREE.PlaneGeometry(w, h), m); p.receiveShadow = true; scene.add(p); return p; };
  const floor = plane(2 * W, 2 * W, mat(0xe4e3df)); floor.rotation.x = -Math.PI / 2; floor.position.set(center.x, fy, center.z);
  const ceil = plane(2 * W, 2 * W, mat(0xf7f6f3)); ceil.material.emissive.set(0xf7f6f3); ceil.material.emissiveIntensity = 0.45;
  ceil.rotation.x = Math.PI / 2; ceil.position.set(center.x, fy + H, center.z);
  const walls = [[0, 0, -W, 0], [0, 0, W, Math.PI], [W, 0, 0, -Math.PI / 2], [-W, 0, 0, Math.PI / 2]].map(([dx, , dz, ry]) => {
    const w = plane(2 * W, H, mat(0xffffff, wallTex)); w.rotation.y = ry; w.position.set(center.x + dx, cy, center.z + dz); return w; });
  // soft contact AO under the device
  const bt = (() => { const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d');
    const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64); gr.addColorStop(0, 'rgba(0,0,0,.7)'); gr.addColorStop(0.45, 'rgba(0,0,0,.35)'); gr.addColorStop(0.8, 'rgba(0,0,0,.05)'); gr.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = gr; g.fillRect(0, 0, 128, 128); return new THREE.CanvasTexture(c); })();
  const blob = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({map: bt, transparent: true, depthWrite: false, toneMapped: false}));
  blob.rotation.x = -Math.PI / 2; blob.renderOrder = 1; blob.scale.set(dims[0] * 1.5, dims[1] * 1.9, 1); blob.position.set(center.x, fy + 0.3, center.z); scene.add(blob);

  const margin = size * 0.15;
  const box = new THREE.Box3(new THREE.Vector3(center.x - W + margin, fy + margin, center.z - W + margin), new THREE.Vector3(center.x + W - margin, fy + H - margin, center.z + W - margin));
  return {margin, floor, ceiling: ceil, walls, blob, key, box, floorY: fy, ceilingY: fy + H,
    shadowsDirty() { renderer.shadowMap.needsUpdate = true; },   // call whenever a shadow caster moves / appears / changes visibility
    update(cam) { floor.visible = blob.visible = cam.position.y > fy; },
    clampCamera(cam, ctl) {                         // keep camera + target inside the room; maxDistance stays short of the nearest surface
      if (ctl) { ctl.target.clamp(box.min, box.max);
        const t = ctl.target; ctl.maxDistance = Math.max(size * 0.5, Math.min(box.max.x - t.x, t.x - box.min.x, box.max.z - t.z, t.z - box.min.z, box.max.y - t.y) * 0.98); }
      cam.position.clamp(box.min, box.max);
    }};
}
