import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { weld, simplify, prune, dedup } from '@gltf-transform/functions';
import { MeshoptSimplifier } from 'meshoptimizer';
import fs from 'fs';
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const doc = await io.read(process.argv[2]);
const ratio = +process.argv[4] || 0.045;
await MeshoptSimplifier.ready;
await doc.transform(weld({}), simplify({ simplifier: MeshoptSimplifier, ratio, error: 0.002, lockBorder: true }), prune(), dedup());
const p = doc.getRoot().listMeshes()[0].listPrimitives()[0];
console.log('tris', p.getIndices().getCount() / 3, 'verts', p.getAttribute('POSITION').getCount());
// テクスチャを書き出す
const m = p.getMaterial();
for (const [k, t] of [['base', m.getBaseColorTexture()], ['normal', m.getNormalTexture()], ['mr', m.getMetallicRoughnessTexture()]]) if (t) { fs.writeFileSync(`tex_${k}.${t.getMimeType().split('/')[1]}`, Buffer.from(t.getImage())); console.log(k, t.getMimeType(), t.getSize()); }
await io.write(process.argv[3], doc);
