// Tinta grimdark: toglie saturazione e luce ai colori di base (texture baseColor e baseColorFactor) di un .glb, cosi'
// fusti rossi, bombole e casse verdi non stonano con il campo di battaglia spento.
//   node grim.mjs in.glb out.glb [saturazione=0.45] [luminosita'=0.85]
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import sharp from 'sharp';
const [, , src, dst, satArg, briArg] = process.argv;
const sat = satArg !== undefined ? parseFloat(satArg) : 0.45;
const bri = briArg !== undefined ? parseFloat(briArg) : 0.85;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const doc = await io.read(src);
const done = new Set();
for (const mat of doc.getRoot().listMaterials()) {
  const f = mat.getBaseColorFactor();
  const g = 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2];
  mat.setBaseColorFactor([0, 1, 2].map((i) => (g + (f[i] - g) * sat) * bri).concat([f[3]]));
  const tex = mat.getBaseColorTexture();
  if (!tex || done.has(tex)) continue;
  done.add(tex);
  const img = tex.getImage();
  if (!img) continue;
  const mime = tex.getMimeType();
  // la luminosita' e' gia' nel fattore: alla texture si toglie solo il colore
  let p = sharp(Buffer.from(img)).modulate({ saturation: sat });
  p = mime === 'image/png' ? p.png({ compressionLevel: 9 }) : mime === 'image/webp' ? p.webp({ quality: 88 }) : p.jpeg({ quality: 88 });
  tex.setImage(new Uint8Array(await p.toBuffer()));
}
await io.write(dst, doc);
