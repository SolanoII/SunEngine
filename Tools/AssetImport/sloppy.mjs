// Riduzione "a grana grossa" dei triangoli per le scansioni che simplify non riesce a ridurre (cuciture di UV
// dappertutto: macerie, statue, tubi scansionati). Sposta i vertici senza guardare le UV, quindi sui pezzi grandi
// la texture si deforma un po': e' l'ultima spiaggia.   node sloppy.mjs in.glb out.glb <triangoli>
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { MeshoptSimplifier } from 'meshoptimizer';
import { compactPrimitive } from '@gltf-transform/functions';
const [, , src, dst, target] = process.argv;
await MeshoptSimplifier.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const doc = await io.read(src);
const prims = doc.getRoot().listMeshes().flatMap((m) => m.listPrimitives()).filter((p) => p.getIndices() && p.getIndices().getCount() >= 3 && p.getMode() === 4);
const total = prims.reduce((s, p) => s + p.getIndices().getCount() / 3, 0);
const ratio = Math.min(1, parseInt(target, 10) / total);
for (const p of prims) {
  if (p.getIndices().listParents().filter((x) => x.propertyType === 'Primitive').length > 1) p.setIndices(p.getIndices().clone());
  const pos = p.getAttribute('POSITION');
  const idx = new Uint32Array(p.getIndices().getArray());
  const want = Math.max(3, Math.floor((idx.length / 3) * ratio) * 3);
  if (want >= idx.length) continue;
  const [out] = MeshoptSimplifier.simplifySloppy(idx, new Float32Array(pos.getArray()), 3, null, Math.min(want, idx.length), 1e-1);
  p.getIndices().setArray(pos.getCount() > 65535 ? out : new Uint16Array(out));
  compactPrimitive(p);   // via i vertici rimasti senza triangoli
}
await io.write(dst, doc);
