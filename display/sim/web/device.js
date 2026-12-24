// Face of housing v3, drawn to scale from the CAD numbers (mm, CAD frame: +x right, +y up; SVG y = -y).
// The LCD canvas and the power button are HTML elements laid over the SVG at the same coordinates.

export const CASE = { x0: -102.5, x1: 102.5, y0: -38.7, y1: 35.86, r: 32 };       // 205 x 74.56, R32 ends
export const GLASS = { x0: -52.71, x1: 52.71, y0: -35.94, y1: 31.13 };           // = bevel edge at the lid top
export const WIN = { x0: -51.21, x1: 51.21, y0: -34.44, y1: 29.63 };             // lid window (1.5 mm 45 deg bevel)
export const ACTIVE = { x0: -48.16, x1: 47.38, y0: -26.85, y1: 27.51 };          // 95.54 x 54.36 mm of pixels
export const BTN = { x: 81, y: 16, head: 13.9, pocket: 14.6, dish: 28 };
const REST = { x: -81, y: 16, dish: 28 };
const SCREWS = [[-94, 14], [-94, -18], [96, 12], [96.5, -4]];                    // M3 countersunk, flush
export const W_MM = CASE.x1 - CASE.x0;
export const H_MM = CASE.y1 - CASE.y0;
export const ACT_W = ACTIVE.x1 - ACTIVE.x0;
export const ACT_H = ACTIVE.y1 - ACTIVE.y0;

const sy = (y) => -y;
const f = (n) => +n.toFixed(3);
const rect = (r, a = '') => `<rect x="${f(r.x0)}" y="${f(sy(r.y1))}" width="${f(r.x1 - r.x0)}" height="${f(r.y1 - r.y0)}" ${a}/>`;
const poly = (pts, a = '') => `<polygon points="${pts.map(([x, y]) => `${f(x)},${f(sy(y))}`).join(' ')}" ${a}/>`;
const circ = (x, y, r, a = '') => `<circle cx="${f(x)}" cy="${f(sy(y))}" r="${f(r)}" ${a}/>`;

function hexPts(x, y, r) {
  const p = [];
  for (let i = 0; i < 6; i++) { const a = Math.PI / 6 + i * Math.PI / 3; p.push([x + r * Math.cos(a), y + r * Math.sin(a)]); }
  return p;
}

export function buildCase(svg) {
  const C = CASE, G = GLASS, Wn = WIN, A = ACTIVE;
  svg.setAttribute('viewBox', `${C.x0} ${sy(C.y1)} ${W_MM} ${H_MM}`);
  svg.setAttribute('preserveAspectRatio', 'none');
  const caseRect = `x="${C.x0}" y="${sy(C.y1)}" width="${W_MM}" height="${H_MM}" rx="${C.r}" ry="${C.r}"`;
  const ledR = BTN.head / 2 - 0.75;
  svg.innerHTML = `
  <defs>
    <linearGradient id="petg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#3b3f46"/><stop offset=".42" stop-color="#2f3238"/><stop offset="1" stop-color="#24272c"/>
    </linearGradient>
    <radialGradient id="petgHi" cx=".32" cy="-.1" r=".9">
      <stop offset="0" stop-color="#fff" stop-opacity=".085"/><stop offset="1" stop-color="#fff" stop-opacity="0"/>
    </radialGradient>
    <filter id="grain" x="0" y="0" width="1" height="1">
      <feTurbulence type="fractalNoise" baseFrequency="1.6" numOctaves="2" seed="7" result="n"/>
      <feColorMatrix in="n" type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 .09 0"/>
    </filter>
    <clipPath id="caseClip"><rect ${caseRect}/></clipPath>
    <linearGradient id="dish" x1=".12" y1=".08" x2=".88" y2=".92">
      <stop offset="0" stop-color="#1c1f23"/><stop offset=".5" stop-color="#2b2e34"/><stop offset="1" stop-color="#3a3e45"/>
    </linearGradient>
    <radialGradient id="metal" cx=".38" cy=".32" r=".78">
      <stop offset="0" stop-color="#f4f6f8"/><stop offset=".3" stop-color="#cfd4da"/><stop offset=".72" stop-color="#8f969e"/><stop offset="1" stop-color="#5b6168"/>
    </radialGradient>
    <radialGradient id="screw" cx=".38" cy=".32" r=".8">
      <stop offset="0" stop-color="#a7adb5"/><stop offset=".6" stop-color="#6a7078"/><stop offset="1" stop-color="#40444a"/>
    </radialGradient>
    <linearGradient id="sheen" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#fff" stop-opacity=".07"/><stop offset=".38" stop-color="#fff" stop-opacity="0"/>
      <stop offset=".62" stop-color="#fff" stop-opacity=".025"/><stop offset="1" stop-color="#fff" stop-opacity="0"/>
    </linearGradient>
    <filter id="shadow" x="-8%" y="-15%" width="116%" height="150%">
      <feGaussianBlur in="SourceAlpha" stdDeviation="3.6" result="b1"/><feOffset in="b1" dy="6.5" result="o1"/>
      <feComponentTransfer in="o1" result="s1"><feFuncA type="linear" slope=".6"/></feComponentTransfer>
      <feGaussianBlur in="SourceAlpha" stdDeviation="0.9" result="b2"/><feOffset in="b2" dy="1.5" result="o2"/>
      <feComponentTransfer in="o2" result="s2"><feFuncA type="linear" slope=".5"/></feComponentTransfer>
      <feMerge><feMergeNode in="s1"/><feMergeNode in="s2"/></feMerge>
    </filter>
    <filter id="ledGlow" x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation=".55" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <rect ${caseRect} fill="#000" filter="url(#shadow)"/>
  <rect ${caseRect} fill="url(#petg)"/>
  <rect ${caseRect} fill="url(#petgHi)"/>
  <rect ${caseRect} filter="url(#grain)" clip-path="url(#caseClip)" opacity=".9"/>
  <rect x="${C.x0 + 0.45}" y="${sy(C.y1) + 0.45}" width="${W_MM - 0.9}" height="${H_MM - 0.9}" rx="${C.r - 0.45}" fill="none" stroke="#fff" stroke-opacity=".08" stroke-width=".55"/>
  <rect ${caseRect} fill="none" stroke="#0c0d0f" stroke-width=".5"/>
  ${poly([[G.x0, G.y1], [G.x1, G.y1], [Wn.x1, Wn.y1], [Wn.x0, Wn.y1]], 'fill="#191b1f"')}
  ${poly([[G.x0, G.y0], [Wn.x0, Wn.y0], [Wn.x1, Wn.y0], [G.x1, G.y0]], 'fill="#454950"')}
  ${poly([[G.x0, G.y1], [Wn.x0, Wn.y1], [Wn.x0, Wn.y0], [G.x0, G.y0]], 'fill="#212428"')}
  ${poly([[G.x1, G.y1], [G.x1, G.y0], [Wn.x1, Wn.y0], [Wn.x1, Wn.y1]], 'fill="#3a3e45"')}
  ${rect(Wn, 'fill="#030405"')}
  <path fill-rule="evenodd" fill="url(#sheen)" d="M${Wn.x0} ${sy(Wn.y1)}H${Wn.x1}V${sy(Wn.y0)}H${Wn.x0}Z M${A.x0} ${sy(A.y1)}V${sy(A.y0)}H${A.x1}V${sy(A.y1)}Z"/>
  ${circ(REST.x, REST.y, REST.dish / 2, 'fill="url(#dish)"')}
  ${circ(REST.x, REST.y, REST.dish / 2 - 0.2, 'fill="none" stroke="#fff" stroke-opacity=".05" stroke-width=".35"')}
  ${circ(BTN.x, BTN.y, BTN.dish / 2, 'fill="url(#dish)"')}
  ${circ(BTN.x, BTN.y, BTN.dish / 2 - 0.2, 'fill="none" stroke="#fff" stroke-opacity=".05" stroke-width=".35"')}
  ${circ(BTN.x, BTN.y, BTN.pocket / 2, 'fill="#0a0b0d"')}
  ${circ(BTN.x, BTN.y, BTN.head / 2, 'fill="url(#metal)"')}
  ${[0.62, 0.48, 0.34, 0.2].map((t) => circ(BTN.x, BTN.y, (BTN.head / 2) * t, 'fill="none" stroke="#fff" stroke-opacity=".06" stroke-width=".12"')).join('')}
  ${circ(BTN.x, BTN.y, ledR, 'id="led" fill="none" stroke="#2bf07f" stroke-width=".62" filter="url(#ledGlow)"')}
  ${SCREWS.map(([x, y]) => circ(x, y, 3.0, 'fill="url(#screw)"') + circ(x, y, 3.0, 'fill="none" stroke="#000" stroke-opacity=".5" stroke-width=".18"') + poly(hexPts(x, y, 1.15), 'fill="#15171a"')).join('')}
  `;
}

export function setLed(svg, on) {
  const led = svg.querySelector('#led');
  if (!led) return;
  led.setAttribute('stroke', on ? '#2bf07f' : '#27332c');
  if (on) led.setAttribute('filter', 'url(#ledGlow)'); else led.removeAttribute('filter');
}

// Place the device, LCD and power button for a scale of kx, ky CSS px per mm.
export function layout(els, kx, ky) {
  const { device, lcdwrap, pwr } = els;
  device.style.width = `${W_MM * kx}px`;
  device.style.height = `${H_MM * ky}px`;
  lcdwrap.style.left = `${(ACTIVE.x0 - CASE.x0) * kx}px`;
  lcdwrap.style.top = `${(CASE.y1 - ACTIVE.y1) * ky}px`;
  lcdwrap.style.width = `${ACT_W * kx}px`;
  lcdwrap.style.height = `${ACT_H * ky}px`;
  const d = BTN.pocket * kx;
  pwr.style.width = pwr.style.height = `${d}px`;
  pwr.style.left = `${(BTN.x - CASE.x0) * kx - d / 2}px`;
  pwr.style.top = `${(CASE.y1 - BTN.y) * ky - d / 2}px`;
}
