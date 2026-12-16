// Blender's AgX on the stage: Stage3D.create({toneMapping: 'agx'}) tone-maps with Blender's own AgX view and the kit's
// "AgX - Medium High Contrast" look (what blender/kit/render.py sets), sampled into a 33^3 table by scripts/agx_lut.py,
// so a Cycles clip and a stage shot of the same light read alike. three's AgXToneMapping is a different AgX (Filament's
// fit of the original): on the kit bench it lifted mid grey from 117.6 to 127.6 / 255 and greyed saturated colours.
//
// The table is a 2D texture (33 slices of blue side by side) read by two bilinear taps, so it works in every shader
// that includes three's tone-mapping chunk, GLSL ES 1 raw shaders too (no sampler3D). It is wired as three's
// CustomToneMapping; only the stage's output passes (OutputPass, the finish) give the uniform a value, so the stage
// never lets three tone-map a material straight to the canvas under it (src.js routes that frame through the finish).
import * as THREE from 'three';
import {N, LO, HI, DATA} from './agx_lut.js';

const GLSL = `
uniform sampler2D stageAgxLut;
vec3 CustomToneMapping( vec3 color ) {
  color *= toneMappingExposure;
  vec3 s = clamp( ( log2( max( color, vec3( ${Math.pow(2, LO).toExponential(8)} ) ) ) - ( ${LO.toFixed(4)} ) ) / ${(HI - LO).toFixed(4)}, 0.0, 1.0 ) * ${(N - 1).toFixed(1)};
  float b0 = floor( s.b ), b1 = min( b0 + 1.0, ${(N - 1).toFixed(1)} );
  vec2 uv = vec2( ( s.r + 0.5 ) / ${(N * N).toFixed(1)}, ( s.g + 0.5 ) / ${N.toFixed(1)} );
  vec3 d = mix( texture2D( stageAgxLut, uv + vec2( b0 / ${N.toFixed(1)}, 0.0 ) ).rgb,
                texture2D( stageAgxLut, uv + vec2( b1 / ${N.toFixed(1)}, 0.0 ) ).rgb, s.b - b0 );
  // the table holds Blender's display (sRGB-encoded) values; three encodes after tone mapping, so hand it back linear
  return mix( d / 12.92, pow( ( d + 0.055 ) / 1.055, vec3( 2.4 ) ), step( vec3( 0.04045 ), d ) );
}`;
const STUB = 'vec3 CustomToneMapping( vec3 color ) { return color; }';
if (!THREE.ShaderChunk.tonemapping_pars_fragment.includes(STUB)) throw new Error('stage3d agx: three\'s tone-mapping chunk changed; re-check agx.js');
THREE.ShaderChunk.tonemapping_pars_fragment = THREE.ShaderChunk.tonemapping_pars_fragment.replace(STUB, GLSL);

let lut = null;
// the table as a texture (made once per page): N*N x N texels, half float, filtered
export function agxLut() {
  if (lut) return lut;
  const bin = atob(DATA), u16 = new Uint16Array(N * N * N * 3), h = new Uint16Array(N * N * N * 4);
  for (let i = 0; i < u16.length; i++) u16[i] = bin.charCodeAt(2 * i) | (bin.charCodeAt(2 * i + 1) << 8);
  // data order r fastest, then g, then b; texel (x = r + N b, y = g)
  for (let b = 0; b < N; b++) for (let g = 0; g < N; g++) for (let r = 0; r < N; r++) {
    const src = 3 * (r + N * (g + N * b)), dst = 4 * (r + N * b + N * N * g);
    for (let c = 0; c < 3; c++) h[dst + c] = THREE.DataUtils.toHalfFloat(u16[src + c] / 65535);
    h[dst + 3] = THREE.DataUtils.toHalfFloat(1);
  }
  lut = new THREE.DataTexture(h, N * N, N, THREE.RGBAFormat, THREE.HalfFloatType);
  lut.minFilter = lut.magFilter = THREE.LinearFilter; lut.generateMipmaps = false;
  lut.wrapS = lut.wrapT = THREE.ClampToEdgeWrapping; lut.colorSpace = THREE.NoColorSpace; lut.needsUpdate = true;
  return lut;
}
