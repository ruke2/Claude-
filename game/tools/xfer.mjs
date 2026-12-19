// 今の馬（骨組み・アニメーション付き）の重みを、新しい馬の形に移す
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import fs from 'fs';
const [OLD, NEW, OUT] = process.argv.slice(2);
const buf = fs.readFileSync(OLD);
const gltf = await new Promise((res, rej) => new GLTFLoader().parse(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength), '', res, rej));
const scene = gltf.scene, clips = {}; gltf.animations.forEach(a => clips[a.name] = a);
const mixer = new THREE.AnimationMixer(scene); mixer.clipAction(clips['1 Ilde']).play(); mixer.update(0.01); scene.updateMatrixWorld(true);
let body = null; const srcMeshes = [];
scene.traverse(n => { if (n.isSkinnedMesh) { if (/Stallion_Horse/.test(n.name)) body = n; if (/Stallion_Horse|Stallion_Hair/.test(n.name)) srcMeshes.push(n); } });
const boneIdx = new Map(body.skeleton.bones.map((b, i) => [b.name, i]));
// 立ち姿勢（待機）の位置と重み
const src = []; const v = new THREE.Vector3();
for (const m of srcMeshes) {
  const P = m.geometry.attributes.position, J = m.geometry.attributes.skinIndex, Wt = m.geometry.attributes.skinWeight;
  for (let i = 0; i < P.count; i++) {
    v.fromBufferAttribute(P, i); m.boneTransform(i, v); v.applyMatrix4(m.matrixWorld);
    const js = [], ws = [];
    for (let k = 0; k < 4; k++) { const w = [Wt.getX(i), Wt.getY(i), Wt.getZ(i), Wt.getW(i)][k]; if (w > 0) { js.push(boneIdx.get(m.skeleton.bones[[J.getX(i), J.getY(i), J.getZ(i), J.getW(i)][k]].name)); ws.push(w); } }
    src.push({ p: v.clone(), js, ws, hair: m !== body });
  }
}
const box = new THREE.Box3(); src.forEach(s => box.expandByPoint(s.p));
console.log('old idle bbox', box.min.toArray().map(x => +x.toFixed(2)), box.max.toArray().map(x => +x.toFixed(2)));
// 目印：前脚・後脚の蹄の中心（z）、鼻先、尾の先、き甲の高さ
function marks(pts, front) { // front = +1 で前が +z
  let minY = Infinity, maxY = -Infinity, minZ = Infinity, maxZ = -Infinity; for (const p of pts) { minY = Math.min(minY, p.y); maxY = Math.max(maxY, p.y); minZ = Math.min(minZ, p.z); maxZ = Math.max(maxZ, p.z); }
  const H = maxY - minY, cz = (minZ + maxZ) / 2;
  const low = pts.filter(p => p.y < minY + H * 0.05);
  const fz = low.filter(p => (p.z - cz) * front > 0), hz = low.filter(p => (p.z - cz) * front <= 0);
  const avg = (a) => a.reduce((s, p) => s + p.z, 0) / a.length;
  const nose = front > 0 ? maxZ : minZ, tail = front > 0 ? minZ : maxZ;
  let minX = Infinity, maxX = -Infinity; for (const p of pts) if (p.y > minY + H * 0.4 && p.y < minY + H * 0.7 && Math.abs(p.z - (avg(fz) + avg(hz)) / 2) < H * 0.15) { minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x); }
  return { minY, maxY, H, front: avg(fz), hind: avg(hz), nose, tail, cx: (minX + maxX) / 2, hw: (maxX - minX) / 2 };
}
const oldPts = src.filter(s => !s.hair).map(s => s.p);
const MO = marks(oldPts, 1);
const rumpZ = MO.tail; { let mz = Infinity; src.forEach(s => mz = Math.min(mz, s.p.z)); MO.tail = mz; } // 尾の先は毛（尾）のメッシュも含めて
console.log('old marks', JSON.stringify(MO, (k, x) => typeof x === 'number' ? +x.toFixed(3) : x));
// 新しい馬
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const nd = await io.read(NEW); const np = nd.getRoot().listMeshes()[0].listPrimitives()[0];
const NP = np.getAttribute('POSITION').getArray(), NN = np.getAttribute('NORMAL').getArray(), NUV = np.getAttribute('TEXCOORD_0').getArray(), NI = np.getIndices().getArray();
const nv = NP.length / 3; const npts = []; for (let i = 0; i < nv; i++) npts.push(new THREE.Vector3(NP[i * 3], NP[i * 3 + 1], NP[i * 3 + 2]));
// 前の向き：耳（一番高い所）がある側
let top = npts[0]; for (const p of npts) if (p.y > top.y) top = p;
let mz0 = Infinity, mz1 = -Infinity; npts.forEach(p => { mz0 = Math.min(mz0, p.z); mz1 = Math.max(mz1, p.z); });
const nfront = top.z > (mz0 + mz1) / 2 ? 1 : -1;
const MN = marks(npts, nfront);
console.log('new front', nfront, 'marks', JSON.stringify(MN, (k, x) => typeof x === 'number' ? +x.toFixed(3) : x));
// 区分線形で z を合わせる（尾→後脚→前脚→鼻先）、y は地面と高さ、x は胴の幅
const zk = [[MN.tail, MO.tail], [MN.hind, MO.hind], [MN.front, MO.front], [MN.nose, MO.nose]].sort((a, b) => a[0] - b[0]);
const mapZ = (z) => { for (let i = 0; i < zk.length - 1; i++) { const [a0, b0] = zk[i], [a1, b1] = zk[i + 1]; if (z <= a1 || i === zk.length - 2) { const t = (z - a0) / (a1 - a0); return b0 + (b1 - b0) * t; } } };
const ky = MO.H / MN.H, kx = MO.hw / MN.hw;
const mapP = (p) => new THREE.Vector3((p.x - MN.cx) * kx * nfront + MO.cx, (p.y - MN.minY) * ky + MO.minY, mapZ(p.z));
const tgt = npts.map(mapP);
// 近い点を探すための格子
const cell = MO.H / 40, grid = new Map(), key = (x, y, z) => `${Math.floor(x / cell)},${Math.floor(y / cell)},${Math.floor(z / cell)}`;
src.forEach((s, i) => { const k = key(s.p.x, s.p.y, s.p.z); if (!grid.has(k)) grid.set(k, []); grid.get(k).push(i); });
function knn(p, K) {
  for (let r = 1; r < 12; r++) {
    const out = [];
    const cx = Math.floor(p.x / cell), cy = Math.floor(p.y / cell), cz = Math.floor(p.z / cell);
    for (let a = -r; a <= r; a++) for (let b = -r; b <= r; b++) for (let c = -r; c <= r; c++) { const g = grid.get(`${cx + a},${cy + b},${cz + c}`); if (g) for (const i of g) { const s = src[i];
      // 左右と前後の脚を取り違えないよう、脚の高さでは左右（x）の側がそろう点だけ
      if (p.y < MO.minY + MO.H * 0.5 && Math.abs(p.x - MO.cx) > MO.hw * 0.08 && Math.sign(s.p.x - MO.cx) !== Math.sign(p.x - MO.cx)) continue;
      // 尻より後ろ（尾）は、尾の毛の点だけから重みを取る
      if (p.z < rumpZ - MO.H * 0.01 && !s.hair) continue;
      out.push([s.p.distanceToSquared(p), i]); } }
    if (out.length >= K) { out.sort((x, y) => x[0] - y[0]); return out.slice(0, K); }
  }
  return [];
}
const J4 = new Uint16Array(nv * 4), W4 = new Float32Array(nv * 4);
for (let i = 0; i < nv; i++) {
  const nb = knn(tgt[i], 6), acc = new Map();
  nb.forEach(([d2, si], r) => { const w = 1 / (d2 + 1e-4 * MO.H * MO.H); const s = src[si]; s.js.forEach((j, k) => acc.set(j, (acc.get(j) || 0) + w * s.ws[k])); });
  const top4 = [...acc.entries()].sort((a, b) => b[1] - a[1]).slice(0, 4); const sum = top4.reduce((a, b) => a + b[1], 0) || 1;
  top4.forEach(([j, w], k) => { J4[i * 4 + k] = j; W4[i * 4 + k] = w / sum; });
  if (!top4.length) { J4[i * 4] = 0; W4[i * 4] = 1; }
}
// 待機姿勢の位置 → 骨組みの基準姿勢の位置（逆にスキニング）
const B = body.bindMatrix, Binv = body.bindMatrixInverse, Minv = body.matrixWorld.clone().invert();
const bm = body.skeleton.bones.map((b, i) => new THREE.Matrix4().multiplyMatrices(b.matrixWorld, body.skeleton.boneInverses[i]));
const B_i = B.clone().invert(), Binv_i = Binv.clone().invert();
console.log('B', B.elements.map(x=>+x.toFixed(2)).join(','), 'Binv', Binv.elements.map(x=>+x.toFixed(2)).join(','));
const OP = new Float32Array(nv * 3), ON = new Float32Array(nv * 3);
const S = new THREE.Matrix4(), T = new THREE.Matrix4(), n3 = new THREE.Matrix3(), nn = new THREE.Vector3();
for (let i = 0; i < nv; i++) {
  S.set(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0); const e = S.elements;
  for (let k = 0; k < 4; k++) { const w = W4[i * 4 + k]; if (!w) continue; const be = bm[J4[i * 4 + k]].elements; for (let q = 0; q < 16; q++) e[q] += be[q] * w; }
  // world = M * Binv * S * B * v  →  v = Binv * S^-1 * B * M^-1 * world
  T.copy(B_i).multiply(S.clone().invert()).multiply(Binv_i).multiply(Minv); // 逆行列は実際に計算する（bindMatrixInverse が bindMatrix の逆とは限らない）
  const p = tgt[i].clone().applyMatrix4(T); OP[i * 3] = p.x; OP[i * 3 + 1] = p.y; OP[i * 3 + 2] = p.z;
  // 法線：新しい形の向きを合わせてから、同じ変換の向きの部分で
  nn.set(NN[i * 3] * nfront / kx, NN[i * 3 + 1] / ky, NN[i * 3 + 2] * nfront).normalize(); // 拡大の補正（z はおおよそ）
  n3.getNormalMatrix(T); nn.applyMatrix3(n3).normalize(); ON[i * 3] = nn.x; ON[i * 3 + 1] = nn.y; ON[i * 3 + 2] = nn.z;
}
{ let err = 0; const F = new THREE.Matrix4(); for (let i = 0; i < nv; i += 97) { S.set(0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0); const e = S.elements; for (let k = 0; k < 4; k++) { const w = W4[i*4+k]; if (!w) continue; const be = bm[J4[i*4+k]].elements; for (let q = 0; q < 16; q++) e[q] += be[q]*w; }
  F.copy(body.matrixWorld).multiply(Binv).multiply(S).multiply(B); const p = new THREE.Vector3(OP[i*3],OP[i*3+1],OP[i*3+2]).applyMatrix4(F); err = Math.max(err, p.distanceTo(tgt[i])); } console.log('forward max err', err); const i0=1000; console.log('tgt', tgt[i0].toArray(), 'OP', [OP[i0*3],OP[i0*3+1],OP[i0*3+2]], 'J', [...J4.slice(i0*4,i0*4+4)], 'W', [...W4.slice(i0*4,i0*4+4)]); { S.set(0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0); const e=S.elements; for (let k=0;k<4;k++){const w=W4[i0*4+k]; if(!w) continue; const be=bm[J4[i0*4+k]].elements; for(let q=0;q<16;q++) e[q]+=be[q]*w;} console.log('S', S.elements.map(x=>+x.toFixed(4)), 'det', S.determinant()); const F=new THREE.Matrix4().copy(body.matrixWorld).multiply(S); console.log('fwd', new THREE.Vector3(OP[i0*3],OP[i0*3+1],OP[i0*3+2]).applyMatrix4(F).toArray()); const Ti=new THREE.Matrix4().copy(S).invert(); const Tm=new THREE.Matrix4().copy(Binv).multiply(Ti).multiply(B).multiply(Minv); const pp=tgt[i0].clone().applyMatrix4(Tm); console.log('recalc', pp.toArray(), 'fwd2', pp.clone().applyMatrix4(F).toArray()); console.log('Minv*M', new THREE.Matrix4().multiplyMatrices(Minv, body.matrixWorld).elements.map(x=>+x.toFixed(3)).join(',')); console.log('Sinv', Ti.elements.map(x=>+x.toFixed(4))); }
console.log('M', body.matrixWorld.elements.map(x=>+x.toFixed(3))); console.log('B', B.elements.map(x=>+x.toFixed(3))); }
// 法線は基準姿勢の形から作り直す（テクスチャの切れ目で分かれた点は、同じ位置どうしで平均する）
{
  const acc = new Float32Array(nv * 3); const I0 = NI;
  for (let t = 0; t < I0.length; t += 3) {
    const a = I0[t], b = I0[t + 1], c = I0[t + 2];
    const ax = OP[a*3], ay = OP[a*3+1], az = OP[a*3+2];
    const ux = OP[b*3]-ax, uy = OP[b*3+1]-ay, uz = OP[b*3+2]-az, vx = OP[c*3]-ax, vy = OP[c*3+1]-ay, vz = OP[c*3+2]-az;
    const nx = uy*vz - uz*vy, ny = uz*vx - ux*vz, nz = ux*vy - uy*vx; // 面積で重みづけ
    for (const k of [a, b, c]) { acc[k*3] += nx; acc[k*3+1] += ny; acc[k*3+2] += nz; }
  }
  const byPos = new Map(); for (let i = 0; i < nv; i++) { const k = `${OP[i*3].toFixed(4)},${OP[i*3+1].toFixed(4)},${OP[i*3+2].toFixed(4)}`; if (!byPos.has(k)) byPos.set(k, []); byPos.get(k).push(i); }
  for (const g of byPos.values()) { let x = 0, y = 0, z = 0; for (const i of g) { x += acc[i*3]; y += acc[i*3+1]; z += acc[i*3+2]; } const l = Math.hypot(x, y, z) || 1; for (const i of g) { ON[i*3] = x/l; ON[i*3+1] = y/l; ON[i*3+2] = z/l; } }
  // 元の法線と逆向きなら、三角形の向きに合わせて全部そろえる
  let dot = 0; for (let i = 0; i < nv; i += 13) dot += 1;
}
// 左右を反転した場合は三角形の向きも逆に
const IDX = new Uint32Array(NI); if (nfront < 0) for (let i = 0; i < IDX.length; i += 3) { const t = IDX[i + 1]; IDX[i + 1] = IDX[i + 2]; IDX[i + 2] = t; }
// 元の glb を開き、胴のメッシュを置き換える
const od = await io.read(OLD); const root = od.getRoot();
let bodyNode = null; for (const n of root.listNodes()) if (n.getMesh()) { if (/Stallion_Horse/.test(n.getName())) bodyNode = n; else { n.setMesh(null); n.setSkin(null); } }
const prim = bodyNode.getMesh().listPrimitives()[0];
const buf0 = root.listBuffers()[0];
const acc = (arr, type) => od.createAccessor().setArray(arr).setType(type).setBuffer(buf0);
prim.setAttribute('POSITION', acc(OP, 'VEC3')); prim.setAttribute('NORMAL', acc(ON, 'VEC3'));
prim.setAttribute('TEXCOORD_0', acc(new Float32Array(NUV), 'VEC2'));
prim.setAttribute('JOINTS_0', acc(J4, 'VEC4')); prim.setAttribute('WEIGHTS_0', acc(W4, 'VEC4'));
prim.setIndices(acc(IDX, 'SCALAR'));
const { prune } = await import('@gltf-transform/functions');
if (!process.env.NOPRUNE) await od.transform(prune({ keepAttributes: true }));
await io.write(OUT, od);
console.log('written', OUT, fs.statSync(OUT).size, 'verts', nv, 'tris', IDX.length / 3);
