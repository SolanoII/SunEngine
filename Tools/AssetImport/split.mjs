// Divide una raccolta (piu' oggetti in un file: lapidi, statue, attrezzi) in un .glb per pezzo.
//   node split.mjs in.glb outdir/base     ->  outdir/base_1.glb, base_2.glb, ...  (stampa quanti)
// I pezzi sono i figli del primo nodo che ne ha piu' di uno, scendendo dalla scena.
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { prune } from '@gltf-transform/functions';
const [, , src, base] = process.argv;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const hasMesh = (n) => { let h = false; n.traverse((c) => { if (c.getMesh()) h = true; }); return h; };
function parts(doc) {
  const scene = doc.getRoot().getDefaultScene() || doc.getRoot().listScenes()[0];
  let list = scene.listChildren().filter(hasMesh);
  while (list.length === 1 && !list[0].getMesh()) list = list[0].listChildren().filter(hasMesh);
  return list;
}
const n = parts(await io.read(src)).length;
for (let i = 0; i < n; ++i) {
  const doc = await io.read(src);
  const ps = parts(doc);
  ps.forEach((p, j) => { if (j !== i) p.dispose(); });
  await doc.transform(prune());
  await io.write(`${base}_${i + 1}.glb`, doc);
}
console.log(n);
