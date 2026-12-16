// Applica le trasformazioni dei nodi ai vertici (il motore legge i vertici cosi' come sono) e mette l'origine al centro
// della base dell'oggetto (in mezzo in X e Z, a terra in Y): node bake.mjs in.glb out.glb [lay] [scale=s] [fit=m]
// "lay": l'oggetto e' modellato in piedi (attrezzi, granate, scudi) e lo si corica a terra (-90 gradi attorno a X)
// "scale=s": moltiplica le misure (modelli in centimetri: scale=0.01)
// "fit=m": porta il lato piu' lungo a m metri (modelli presi in giro con misure a caso)
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { transformMesh, getBounds } from '@gltf-transform/functions';
const [, , src, dst, ...opts] = process.argv;
const mode = opts.includes('lay') ? 'lay' : '';
const optNum = (k) => { const o = opts.find((x) => x.startsWith(k + '=')); return o ? parseFloat(o.slice(k.length + 1)) : 0; };
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const doc = await io.read(src);
const scene = doc.getRoot().getDefaultScene() || doc.getRoot().listScenes()[0];
for (const a of doc.getRoot().listAnimations()) a.dispose();   // i prop sono fermi: via le animazioni (sposterebbero i pezzi)
for (const s of doc.getRoot().listSkins()) s.dispose();
const done = new Set();
scene.traverse((node) => {
  const mesh = node.getMesh();
  if (!mesh) return;
  const m = node.getWorldMatrix();
  let target = mesh;
  if (done.has(mesh)) { target = mesh.clone(); node.setMesh(target); }   // mesh condivisa fra piu' nodi: una copia per nodo
  transformMesh(target, m);
  done.add(target);
});
for (const n of doc.getRoot().listNodes()) { n.setTranslation([0, 0, 0]); n.setRotation([0, 0, 0, 1]); n.setScale([1, 1, 1]); }
if (mode === 'lay') {
  const lay = [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1];   // colonne: X resta, Y va in -Z, Z va in Y
  for (const mesh of doc.getRoot().listMeshes()) transformMesh(mesh, lay);
}
let sc = optNum('scale') || 1;
if (sc !== 1) { const m = [sc, 0, 0, 0, 0, sc, 0, 0, 0, 0, sc, 0, 0, 0, 0, 1]; for (const mesh of doc.getRoot().listMeshes()) transformMesh(mesh, m); }
const fit = optNum('fit');
if (fit > 0) {
  const b0 = getBounds(scene);
  const f = fit / Math.max(b0.max[0] - b0.min[0], b0.max[1] - b0.min[1], b0.max[2] - b0.min[2]);
  const m = [f, 0, 0, 0, 0, f, 0, 0, 0, 0, f, 0, 0, 0, 0, 1];
  for (const mesh of doc.getRoot().listMeshes()) transformMesh(mesh, m);
}
const b = getBounds(scene);
const off = [-(b.min[0] + b.max[0]) / 2, -b.min[1], -(b.min[2] + b.max[2]) / 2];
const tm = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, off[0], off[1], off[2], 1];
for (const mesh of doc.getRoot().listMeshes()) transformMesh(mesh, tm);
await io.write(dst, doc);
