// stage3d — a lit 3D stage for a film page (SKILL.md step 6, the default for product films): real screens become
// physical panels with thickness, rounded edges and contact shadows under a studio light; a camera with optional depth
// of field; every frame a pure function of the state you pass to render() — no clock, no animation loop.
// Built into assets/html/stage3d.js (one classic script, works from file://) by `npm run build` in this folder's
// sibling script: scripts/build_stage3d.sh. Usage in a page:
//
//   <canvas id="c" width="1920" height="1080"></canvas>
//   <script src="stage3d.js"></script>
//   const st = Stage3D.create({canvas: document.getElementById('c'), background: '#0c0e12', dof: {aperture: 0.002}});
//   st.studio();                       // key + rim + fill + a room environment for reflections
//   st.floor({color: '#15181d'});      // a ground that takes soft shadows
//   const a = st.panel('screens/home.png', {width: 6.4, x: 0, y: 1.9, rotY: -0.25});
//   await st.ready();                  // images loaded
//   window.seek = (t) => { a.rotation.y = -0.25 + 0.1 * Stage3D.ease(t / 4);
//     st.render({pos: [0, 2.2, 9 - t], look: [0, 1.9, 0], fov: 32, focus: 9 - t}); };
//
// Screen <-> world, for a film that moves between a device's screen and the room (a push onto a button, a dive into a
// display, a 2D layer over the canvas): st.screenPoint(device, x, y) -> {pos, normal, right, up, px, size};
// st.frameRegion(device, {x, y, w, h}, {fill, fov, from}) -> a pose framing that layout region; st.cameraPath(keys) ->
// path(t), a smooth camera through poses; st.toScreen(worldPos) -> [x, y, depth] in the frame. Stage3D.rng(seed) for
// anything scattered (never Math.random).
//
// Units are scene metres; a 16:9 screen 6.4 wide is about a laptop display at the default camera. The panel's front
// face shows the image at its own aspect (height follows the image unless given). Colour is sRGB in, ACES out.
import * as THREE from 'three';
import {RoundedBoxGeometry} from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import {RoomEnvironment} from 'three/examples/jsm/environments/RoomEnvironment.js';
import {EffectComposer} from 'three/examples/jsm/postprocessing/EffectComposer.js';
import {RenderPass} from 'three/examples/jsm/postprocessing/RenderPass.js';
import {BokehPass} from 'three/examples/jsm/postprocessing/BokehPass.js';
import {OutputPass} from 'three/examples/jsm/postprocessing/OutputPass.js';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
import {HDRLoader} from 'three/examples/jsm/loaders/HDRLoader.js';
import {RectAreaLightUniformsLib} from 'three/examples/jsm/lights/RectAreaLightUniformsLib.js';
import {ExtrudeGeometry} from './extrude_r169.js';
import {makeFinish, DITHER_GLSL} from './finish.js';
import {agxLut} from './agx.js';
import {makeMotion, picture} from './blur.js';
import * as DEV from './devices.js';
import * as SCR from './screens.js';
import * as emit from './emit.js';
import {portal, reveal} from './portal.js';
import * as BOD from './bodies.js';
import * as RIG from './rigs.js';
import * as moves from './moves.js';
import * as MEAS from './measured.js';
import * as craft from './craft.js';
import * as STUDIO_ENV from './studio_env.js';
import RIGS from '../../../blender/kit/rigs.json';
import HDRIS from '../../../blender/kit/hdri/library.json';

// the three a page sees (Stage3D.THREE): the stage's own, with r169's ExtrudeGeometry (extrude_r169.js), so a film's
// extruded shapes keep their look on the newer three
const THREE_PAGE = {...THREE, ExtrudeGeometry};

// three r178 rewrote its blending equations (#31246): a non-premultiplied AdditiveBlending now adds alpha at full weight,
// premultiplied MultiplyBlending takes a new formula, and non-premultiplied Multiply / Subtractive are refused. An MRI
// film's additive glow over a transparent stage moved by up to 6/255. Before each frame the stage gives such materials
// r169's equations as custom blending, so films made on r169 look the same.
const F = THREE;
function keepR169Blending(scene) {
  scene.traverse((o) => {
    if (!o.material) return;
    for (const m of (Array.isArray(o.material) ? o.material : [o.material])) {
      const b = m.blending, pm = !!m.premultipliedAlpha;
      const f = b === F.AdditiveBlending && !pm ? [F.SrcAlphaFactor, F.OneFactor, F.SrcAlphaFactor, F.OneFactor]
        : b === F.MultiplyBlending ? (pm ? [F.ZeroFactor, F.SrcColorFactor, F.ZeroFactor, F.SrcAlphaFactor] : [F.ZeroFactor, F.SrcColorFactor, F.ZeroFactor, F.SrcColorFactor])
          : b === F.SubtractiveBlending && !pm ? [F.ZeroFactor, F.OneMinusSrcColorFactor, F.ZeroFactor, F.OneFactor] : null;
      if (!f) continue;
      m.blending = F.CustomBlending; m.blendEquation = m.blendEquationAlpha = F.AddEquation;
      [m.blendSrc, m.blendDst, m.blendSrcAlpha, m.blendDstAlpha] = f;
    }
  });
}

// THREE CULLS A MOVED INSTANCED MESH. An InstancedMesh's bounding sphere is taken once, from where its instances
// stood at its first frame, and three never takes it again: instances moved away from there are culled with the mesh
// while they are in view, and their shadows go with them (the QR film's K2 limit line was invisible until the page set
// frustumCulled = false, 2026-12-18; nothing warned). Before each frame the stage refits the bounds of every visible
// culled InstancedMesh whose matrices or count changed since: one pass over the matrices, no allocation per instance.
const fitted = new WeakMap();
function fitInstanceBounds(scene) {
  scene.traverseVisible((m) => {
    if (!m.isInstancedMesh || !m.frustumCulled || !m.geometry || !m.geometry.attributes.position) return;
    const key = m.instanceMatrix.version + ':' + m.count + ':' + m.geometry.id;
    if (m.boundingSphere && fitted.get(m) === key) return;
    const g = m.geometry; if (!g.boundingSphere) g.computeBoundingSphere();
    const c = g.boundingSphere.center, r = g.boundingSphere.radius, a = m.instanceMatrix.array, lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (let i = 0, o = 0; i < m.count; i++, o += 16) {
      const s = r * Math.sqrt(Math.max(a[o] * a[o] + a[o + 1] * a[o + 1] + a[o + 2] * a[o + 2], a[o + 4] * a[o + 4] + a[o + 5] * a[o + 5] + a[o + 6] * a[o + 6],
        a[o + 8] * a[o + 8] + a[o + 9] * a[o + 9] + a[o + 10] * a[o + 10]));
      for (let d = 0; d < 3; d++) { const p = a[o + d] * c.x + a[o + 4 + d] * c.y + a[o + 8 + d] * c.z + a[o + 12 + d];
        if (p - s < lo[d]) lo[d] = p - s; if (p + s > hi[d]) hi[d] = p + s; }
    }
    const S = m.boundingSphere || (m.boundingSphere = new THREE.Sphere());
    if (m.count > 0) S.set(new THREE.Vector3((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2), Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / 2);
    else S.makeEmpty();
    m.boundingBox = null;      // three's box (raycasts, Box3.expandByObject) is taken again from where they stand now
    fitted.set(m, key);
  });
}

// THE ENVIRONMENT'S DIFFUSE LIGHT FROM SPHERICAL HARMONICS. three lights a diffuse surface by the environment's
// roughest PMREM level, a Gaussian lobe narrower than the cosine one: on the kit bench the grey card got 20 % less
// light from the same probe than its exact (SH9) irradiance gives. With an environment, a LightProbe in the scene now
// IS that environment's diffuse irradiance (probe() puts one there; scaled by envMapIntensity like the map was) in
// place of the PMREM level, and is not added a second time; with no LightProbe nothing changes.
{
  const C = THREE.ShaderChunk, ENV = 'defined( USE_ENVMAP ) && defined( STANDARD ) && defined( ENVMAP_TYPE_CUBE_UV )';
  const ibl = '\t\tiblIrradiance += getIBLIrradiance( geometryNormal );';
  const lp = '\tirradiance += getLightProbeIrradiance( lightProbe, geometryNormal );';
  if (!C.lights_fragment_maps.includes(ibl) || !C.lights_fragment_begin.includes(lp)) throw new Error('stage3d: three\'s lighting chunks changed; re-check the light-probe patch');
  C.lights_fragment_maps = C.lights_fragment_maps.replace(ibl, '\t\t#if defined( USE_LIGHT_PROBES )\n'
    + '\t\tiblIrradiance += any( notEqual( lightProbe[ 0 ], vec3( 0.0 ) ) ) ? '
    + 'getLightProbeIrradiance( lightProbe, geometryNormal ) * envMapIntensity : getIBLIrradiance( geometryNormal );\n'
    + '\t\t#else\n' + ibl + '\n\t\t#endif');
  C.lights_fragment_begin = C.lights_fragment_begin.replace(lp, '\t#if !( ' + ENV + ' )\n' + lp + '\n\t#endif');
}
// ANISOTROPIC REFLECTIONS OF THE ENVIRONMENT AS A LINE OF ISOTROPIC ONES. three reflects the environment off an
// anisotropic surface along one normal bent towards the view (glTF's sample-viewer rule) and blurs it at the bitangent
// roughness: on the kit bench's brushed-steel cylinder (Cycles' alphas 0.085 round it, 0.028 along it) the bend pulled
// every column towards what lies behind the camera and flattened the streaks its neighbours make in it (its crop
// |diff| to Cycles 13.1 with three's rule, 10.5 with this; both with probe mirrors, 2026-12-16). Here the lobe is 8
// lookups at the bitangent roughness, their normals tilted along the tangent at the quantiles of GGX's slope
// distribution for the extra width sqrt(aT^2 - aB^2): the same reflection where aT = aB, the stretch where it is not.
{
  const C = THREE.ShaderChunk;
  const call = 'getIBLAnisotropyRadiance( geometryViewDir, geometryNormal, material.roughness, material.anisotropyB, material.anisotropy )';
  const at = 'vec3 getIBLAnisotropyRadiance(';
  if (!C.lights_fragment_maps.includes(call) || !C.envmap_physical_pars_fragment.includes(at)) throw new Error('stage3d: three\'s anisotropy chunks changed; re-check the anisotropic-reflection patch');
  C.lights_fragment_maps = C.lights_fragment_maps.replace(call, 'stageIBLAnisotropy( geometryViewDir, geometryNormal, material.roughness, material.anisotropyT, material.alphaT )');
  C.envmap_physical_pars_fragment = C.envmap_physical_pars_fragment.replace(at, `vec3 stageIBLAnisotropy( const in vec3 viewDir, const in vec3 normal, const in float roughness, const in vec3 tangent, const in float alphaT ) {
			float extra = sqrt( max( pow2( alphaT ) - pow2( pow2( roughness ) ), 0.0 ) );
			vec3 t = normalize( tangent - normal * dot( tangent, normal ) ), sum = vec3( 0.0 );
			// quantiles x = q / sqrt( 1 - q^2 ), q = 2u - 1 at u = ( i + 0.5 ) / 8, of the marginal GGX slope density (alpha 1)
			const float Q[ 4 ] = float[ 4 ]( 0.12599, 0.40452, 0.80064, 1.80739 );
			for ( int i = 0; i < 4; i ++ ) {
				sum += getIBLRadiance( viewDir, normalize( normal + t * ( extra * Q[ i ] ) ), roughness );
				sum += getIBLRadiance( viewDir, normalize( normal - t * ( extra * Q[ i ] ) ), roughness );
			}
			return sum / 8.0;
		}

		vec3 getIBLAnisotropyRadiance(`);
}

// AN AREA LIGHT'S TWO HALVES. areaLight() is a spot light moved over the soft box pass by pass (passes > 1: a real
// penumbra) for the shadowed DIFFUSE light, and a RectAreaLight (LTC, Heitz et al. 2016: the exact GGX integral over
// the rectangle) of the box's real width and height for the SPECULAR: chrome on the kit bench mirrored 64 dotted points
// (one per pass position) where Cycles shows the strip of the soft box. The shader knows an area light's spot by its
// decay, 2 + 2^-20 (AREA_DECAY: the falloff differs from 2's by d^1e-6; a light map marked it first, and cost every
// material a texture unit per light: the bench's leather ran out of its 16). render() refuses a rect light the stage
// did not make. LTC is isotropic: an anisotropic surface gets the soft box at its lobe's isotropic equal, sqrt(aT aB)
// (its environment light keeps the stretch); the spot's own stretched highlights left brushed steel without the strip
// reflections Cycles shows on it. The rect's light is shadowed by its spot's shadow (pass by pass, so by the share of
// the box a point sees), as Cycles shadows reflections: on a dark glossy ground the box's reflection is most of the
// light, and unshadowed it erased every cast shadow (the sci_dark rig on the kit bench, 2026-12-16). The k-th area spot
// three lights is paired with the k-th rect: shadow casters come first in three's order, so a frame refuses an area
// light without shadows made before one with them.
const AREA_DECAY = 2 + Math.pow(2, -20);
{
  const C = THREE.ShaderChunk;
  const fns = `
#define RE_Direct_AreaSpot RE_Direct_AreaSpot_Physical
void RE_Direct_AreaSpot_Physical( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight ) {
	vec3 irradiance = saturate( dot( geometryNormal, directLight.direction ) ) * directLight.color;
	#ifdef USE_SHEEN
		sheenSpecularDirect += irradiance * BRDF_Sheen( directLight.direction, geometryViewDir, geometryNormal, material.sheenColor, material.sheenRoughness );
	#endif
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
#if NUM_RECT_AREA_LIGHTS > 0
#define RE_Direct_AreaRect RE_Direct_AreaRect_Physical
vec3 stageLtc( const in vec3 n, const in vec3 v, const in vec3 p, const in float roughness, const in vec3 f0, const in float f90, const in vec3 rc[ 4 ] ) {
	vec2 uv = LTC_Uv( n, v, roughness );
	vec4 t1 = texture2D( ltc_1, uv ), t2 = texture2D( ltc_2, uv );
	mat3 mInv = mat3( vec3( t1.x, 0, t1.y ), vec3( 0, 1, 0 ), vec3( t1.z, 0, t1.w ) );
	return ( f0 * t2.x + ( f90 - f0 ) * t2.y ) * LTC_Evaluate( n, v, p, mInv, rc );
}
void RE_Direct_AreaRect_Physical( const in RectAreaLight rectAreaLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight ) {
	vec3 lp = rectAreaLight.position, hw = rectAreaLight.halfWidth, hh = rectAreaLight.halfHeight;
	vec3 rc[ 4 ];
	rc[ 0 ] = lp + hw - hh; rc[ 1 ] = lp - hw - hh; rc[ 2 ] = lp - hw + hh; rc[ 3 ] = lp + hw + hh;
	#ifdef USE_ANISOTROPY
		float roughness = sqrt( sqrt( material.alphaT * pow2( material.roughness ) ) );   // the lobe's isotropic equal
	#else
		float roughness = material.roughness;
	#endif
	reflectedLight.directSpecular += rectAreaLight.color * stageLtc( geometryNormal, geometryViewDir, geometryPosition, roughness, material.specularColor, 1.0, rc );
	#ifdef USE_CLEARCOAT
		clearcoatSpecularDirect += rectAreaLight.color * stageLtc( geometryClearcoatNormal, geometryViewDir, geometryPosition, material.clearcoatRoughness, material.clearcoatF0, material.clearcoatF90, rc );
	#endif
}
#endif
`;
  const begin = C.lights_fragment_begin, a = begin.indexOf('#if ( NUM_SPOT_LIGHTS > 0 )'), b = begin.indexOf('#if ( NUM_DIR_LIGHTS > 0 )');
  const call = 'RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );';
  const rect = 'RE_Direct_RectArea( rectAreaLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );';
  let spot = begin.slice(a, b);
  if (a < 0 || b < a || !spot.includes(call) || !begin.includes(rect)
      || !C.lights_physical_pars_fragment.includes('#define RE_Direct_RectArea\t\tRE_Direct_RectArea_Physical')) {
    throw new Error('stage3d: three\'s lighting chunks changed; re-check the area-light patch');
  }
  const shadow = 'directLight.color *= ( directLight.visible && receiveShadow ) ? getShadow( spotShadowMap[ i ], spotLightShadow.shadowMapSize, spotLightShadow.shadowIntensity, spotLightShadow.shadowBias, spotLightShadow.shadowRadius, vSpotLightCoord[ i ] ) : 1.0;';
  const pick = 'spotLight = spotLights[ i ];';
  if (!spot.includes(shadow) || !spot.includes(pick)) throw new Error('stage3d: three\'s spot-light loop changed; re-check the area-light patch');
  // each spot's shadow factor kept (stageSh, declared once: three unrolls a loop into one scope); an area spot's goes to
  // its rect (stageShadow[k], k counting area spots)
  spot = spot.replace(pick, pick + '\n\t\tstageSh = 1.0;').replace(shadow, 'stageSh' + shadow.slice(17) + '\n\t\tdirectLight.color *= stageSh;')
    .replace(call, '#ifdef RE_Direct_AreaSpot\n\t\tif ( abs( spotLight.decay - ' + AREA_DECAY.toFixed(20) + ' ) < 2e-7 ) {\n\t\tRE_Direct_AreaSpot'
    + call.slice(9) + '\n\t\t#if NUM_RECT_AREA_LIGHTS > 0\n\t\tif ( stageK < NUM_RECT_AREA_LIGHTS ) stageShadow[ stageK ] = stageSh;\n\t\tstageK ++;\n\t\t#endif\n\t\t}'
    + '\n\t\telse ' + call + '\n\t\t#else\n\t\t' + call + '\n\t\t#endif');
  C.lights_fragment_begin = ('float stageSh = 1.0;\n#if NUM_RECT_AREA_LIGHTS > 0\nfloat stageShadow[ NUM_RECT_AREA_LIGHTS ];\nfor ( int k = 0; k < NUM_RECT_AREA_LIGHTS; k ++ ) stageShadow[ k ] = 1.0;\nint stageK = 0;\n#endif\n'
    + begin.slice(0, a) + spot + begin.slice(b)).replace(rect,
    '#ifdef RE_Direct_AreaRect\n\t\trectAreaLight.color *= stageShadow[ i ];\n\t\tRE_Direct_AreaRect' + rect.slice(18) + '\n\t\t#else\n\t\t' + rect + '\n\t\t#endif');
  C.lights_physical_pars_fragment = C.lights_physical_pars_fragment.replace('#define RE_Direct_RectArea\t\tRE_Direct_RectArea_Physical',
    '#define RE_Direct_RectArea\t\tRE_Direct_RectArea_Physical\n' + fns);
}
// THE ENVIRONMENT, OCCLUDED (envPass in create()). The shader knows the environment-occlusion light by its shadow
// intensity, ENV_MARK (1 - 2^-20), and adds (shadow - 1) x its light to the DIFFUSE light only: nothing where nothing
// hides it, no specular, and not on a model with a baked atlas (the atlas is its diffuse occlusion; both darkened the
// kit bench's ColorChecker twice over: dE 0.39 -> 0.85).
const ENV_MARK = 1 - Math.pow(2, -20);
// under passes, the buffer behind glass is drawn at every GLASS_EVERY-th pass (see draw in create())
const GLASS_EVERY = 8;
{
  const C = THREE.ShaderChunk, begin = C.lights_fragment_begin;
  const a = begin.indexOf('#if ( NUM_DIR_LIGHTS > 0 ) && defined( RE_Direct )'), b = begin.indexOf('#endif', begin.indexOf('#pragma unroll_loop_end', a));
  let dir = a < 0 || b < a ? '' : begin.slice(a, b);
  const call = 'RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );';
  const pick = 'directionalLight = directionalLights[ i ];';
  const shadow = 'directLight.color *= ( directLight.visible && receiveShadow ) ? getShadow( directionalShadowMap[ i ], directionalLightShadow.shadowMapSize, directionalLightShadow.shadowIntensity, directionalLightShadow.shadowBias, directionalLightShadow.shadowRadius, vDirectionalShadowCoord[ i ] ) : 1.0;';
  if (!dir.includes(call) || !dir.includes(pick) || !dir.includes(shadow)) throw new Error('stage3d: three\'s directional-light loop changed; re-check the environment-occlusion patch');
  dir = dir.replace(pick, pick + '\n\t\tstageEnv = false;')
    .replace(shadow, shadow + '\n\t\tstageEnv = abs( directionalLightShadow.shadowIntensity - ' + ENV_MARK.toFixed(20) + ' ) < 2e-7;')
    .replace(call, 'if ( stageEnv ) {\n'
      + '\t\t#ifndef USE_AOMAP\n'
      + '\t\treflectedLight.indirectDiffuse += ( directLight.color - directionalLight.color ) * saturate( dot( geometryNormal, directLight.direction ) ) * BRDF_Lambert( material.diffuseColor )'
      + '\n\t\t#if defined( USE_ENVMAP ) && defined( STANDARD )\n\t\t* envMapIntensity\n\t\t#endif\n\t\t;\n\t\t#endif\n\t\t} else ' + call);
  C.lights_fragment_begin = 'bool stageEnv = false;\n' + begin.slice(0, a) + dir + begin.slice(b);
}
// GLASS WITH TWO SURFACES. three refracts once where the ray enters a volume and samples the frame at entry +
// thickness along that ray: a solid glass ball on the kit bench showed blurred rings, where Cycles shows the card behind
// it inverted and sharp. Here the ray crosses the part's own local sphere (its curvature radius from the screen
// derivatives, at least half the thickness; a flat face is a slab), refracts out again at the far surface and goes on
// half a thickness, where the frame is sampled. The frame holds no depth, so that distance is a guess, calibrated on
// the bench (a ball 0.1 m before the card: half a thickness gave Cycles' image size, a whole one shrank it to half).
// A glass panel shifts what is behind it; a ball inverts it, sharp where the frame is, as in Cycles.
{
  const C = THREE.ShaderChunk, a = C.transmission_pars_fragment.indexOf('\tvec3 getVolumeTransmissionRay('),
    b = C.transmission_pars_fragment.indexOf('\tfloat applyIorToRoughness(');
  if (a < 0 || b < a || !C.transmission_pars_fragment.includes('varying vec3 vWorldPosition;')) throw new Error('stage3d: three\'s transmission chunk changed; re-check the glass patch');
  C.transmission_pars_fragment = C.transmission_pars_fragment.slice(0, a) + `	vec3 getVolumeTransmissionRay( const in vec3 n, const in vec3 v, const in float thickness, const in float ior, const in mat4 modelMatrix ) {
		vec3 modelScale = vec3( length( modelMatrix[ 0 ].xyz ), length( modelMatrix[ 1 ].xyz ), length( modelMatrix[ 2 ].xyz ) );
		float T = thickness * ( modelScale.x + modelScale.y + modelScale.z ) / 3.0;
		vec3 N = normalize( n ), r1 = normalize( refract( - v, N, 1.0 / ior ) );
		float dn = length( dFdx( N ) ) + length( dFdy( N ) ), dp = length( dFdx( vWorldPosition ) ) + length( dFdy( vWorldPosition ) );
		float R = max( dp / max( dn, 1e-6 ), 0.5 * T );
		float c1 = max( - dot( r1, N ), 1e-3 );
		vec3 crossed = r1 * min( 2.0 * R * c1, T / c1 );
		vec3 n2 = normalize( crossed + N * R );
		vec3 r2 = refract( r1, - n2, ior );
		if ( dot( r2, r2 ) < 1e-6 ) r2 = reflect( r1, - n2 );
		return T > 0.0 ? crossed + normalize( r2 ) * 0.5 * T : vec3( 0.0 );
	}

` + C.transmission_pars_fragment.slice(b);
}
function checkLights(scene, areas) {
  // each rect takes the shadow of the area spot at its own index, and three puts shadow-casting spots first in its
  // uniforms: keep the rects in that order (shadowed first, each group in creation order), whatever order a page made
  // them in (the MRI baseline film makes a shadowless pulse light before its shadowed key, 2026-12-16)
  const want = areas.filter((x) => x.L.castShadow).concat(areas.filter((x) => !x.L.castShadow)).map((x) => x.R);
  const have = [];
  scene.traverse((o) => { if (o.isRectAreaLight && o.userData.stageArea) have.push(o); });
  if (want.some((R, i) => have[i] !== R)) for (const R of want) { const p = R.parent; p.remove(R); p.add(R); }
  scene.traverse((o) => {
    if (o.isRectAreaLight && !o.userData.stageArea) {
      throw new Error('Stage3D: a page\'s own RectAreaLight would light only reflections (the stage reads it as half of an area light); use st.areaLight({pos, aim, width, height, power})');
    }
  });
}

const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
const ease = (x) => { x = clamp01(x); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const easeOut = (x) => 1 - Math.pow(1 - clamp01(x), 3);
const lerp = (a, b, k) => a + (b - a) * k;
const lerp3 = (a, b, k) => [lerp(a[0], b[0], k), lerp(a[1], b[1], k), lerp(a[2], b[2], k)];

// every stage a page creates, so a page-level check (scripts/stage_contacts_qa.py) can ask each for its contacts
const stages = [];
const baseName = (src, fallback) => (typeof src === 'string' ? src.split('/').pop().replace(/\.[a-z0-9]+$/i, '') : fallback);

// the embedded studio HDRI (studio_env.js: RGBE, rows top-down) as an equirect texture, made once a page
let STUDIO_TEX = null;
function studioEnv() {
  if (STUDIO_TEX) return STUDIO_TEX;
  const bin = atob(STUDIO_ENV.RGBE), W = STUDIO_ENV.W, H = STUDIO_ENV.H, d = new Float32Array(W * H * 4);
  if (bin.length !== W * H * 4) throw new Error('Stage3D.studio: the embedded HDRI is ' + bin.length + ' bytes, not ' + W * H * 4);
  for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {
    const s = 4 * (j * W + i), o = 4 * ((H - 1 - j) * W + i), e = bin.charCodeAt(s + 3), f = e ? Math.pow(2, e - 136) : 0;
    d[o] = bin.charCodeAt(s) * f; d[o + 1] = bin.charCodeAt(s + 1) * f; d[o + 2] = bin.charCodeAt(s + 2) * f; d[o + 3] = 1;
  }
  const t = new THREE.DataTexture(d, W, H, THREE.RGBAFormat, THREE.FloatType);
  t.mapping = THREE.EquirectangularReflectionMapping; t.colorSpace = THREE.LinearSRGBColorSpace;
  t.magFilter = t.minFilter = THREE.LinearFilter; t.needsUpdate = true;
  STUDIO_TEX = t;
  return t;
}

function create(o) {
  o = o || {};
  const solids = [];   // panels and characters: what contacts() judges
  const canvas = o.canvas;
  const W = o.width || canvas.width || 1920, H = o.height || canvas.height || 1080;
  const renderer = new THREE.WebGLRenderer({canvas, antialias: true, preserveDrawingBuffer: true, alpha: !!o.transparent});
  // pixelRatio 2 renders the canvas at twice its size and the page shows it at W x H: supersampling, so small screen text
  // and characters' edges stay crisp in the capture (the canvas's CSS size must be W x H)
  const PR = o.pixelRatio || 1;
  renderer.setPixelRatio(PR);
  renderer.setSize(W, H, PR !== 1);   // at PR 2 the canvas keeps its W x H on the page (setSize writes its CSS size)
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  // ACES (default) is filmic and desaturates bright colours; 'neutral' keeps brand colours true (product films, a cast
  // of coloured characters, logos)
  // 'agx' is Blender's own AgX view with the kit's Medium High Contrast look (agx.js: a table sampled from Blender's
  // OCIO config), so a stage shot matches a Cycles clip of the same light, and highlights on white products do not clip
  renderer.toneMapping = o.toneMapping === 'neutral' ? THREE.NeutralToneMapping
    : o.toneMapping === 'agx' ? THREE.CustomToneMapping : THREE.ACESFilmicToneMapping;
  // an output pass that tone-maps: Blender's AgX reads its table from this uniform
  // dither (levels, peak; 0 = none): finish.js DITHER_GLSL, on the output pass and the finish alike
  const DITHER = o.dither == null ? 0 : o.dither, DSEED = new THREE.Vector2();
  // the dither's seed from the camera's pose (finish.js DITHER_GLSL): same pose, same noise; a moving camera, new noise
  const ditherSeed = () => {
    camera.updateMatrixWorld();
    let h = 2166136261;
    for (const v of [...camera.matrixWorld.elements, camera.fov]) h = Math.imul(h ^ (Math.round(v * 1e6) | 0), 16777619);
    DSEED.set((h >>> 0) % 2048, ((h >>> 0) >>> 11) % 2048);
  };
  if (!(DITHER >= 0 && DITHER <= 4)) throw new Error('Stage3D.create: dither is 0 to 4 levels');
  const toned = (pass) => {
    pass.uniforms.stageAgxLut = {value: agxLut()};
    if (DITHER) {
      const m = pass.material, fs = m.fragmentShader, end = fs.lastIndexOf('}');
      if (!/gl_FragColor = sRGBTransferOETF\( gl_FragColor \);\s*#endif\s*\}\s*$/.test(fs)) throw new Error('stage3d: three\'s OutputShader changed; re-check the dither');
      pass.uniforms.stageDither = {value: DITHER}; pass.uniforms.stageDitherSeed = {value: DSEED};
      const at = fs.indexOf('uniform sampler2D tDiffuse;');
      if (at < 0) throw new Error('stage3d: three\'s OutputShader changed; re-check the dither');
      m.fragmentShader = fs.slice(0, at) + DITHER_GLSL + fs.slice(at, end) + '\tgl_FragColor.rgb = stageDithered( gl_FragColor.rgb );\n}';
      m.needsUpdate = true;
    }
    return pass;
  };
  renderer.toneMappingExposure = o.exposure == null ? 1.0 : o.exposure;
  renderer.shadowMap.enabled = o.shadows !== false;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  if (!o.transparent) scene.background = new THREE.Color(o.background || '#0c0e12');
  if (o.fog) scene.fog = new THREE.Fog(o.fog.color || o.background || '#0c0e12', o.fog.near || 10, o.fog.far || 40);
  const camera = new THREE.PerspectiveCamera(o.fov || 35, W / H, 0.05, 200);
  camera.position.set(0, 2, 10);

  let composer = null, bokeh = null, dofOut = null, fin = null, spark = null, mo = null;
  if (o.dof) {
    // the composer renders into its own target: give it 4x MSAA, or depth of field silently drops the renderer's
    // antialiasing and every edge stairs (Grok Bot 2026-11-18: jagged, 'low resolution' Bots)
    composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(W * PR, H * PR, {samples: 4, type: THREE.HalfFloatType}));
    composer.setPixelRatio(PR);
    composer.setSize(W, H);
    composer.addPass(new RenderPass(scene, camera));
    bokeh = new BokehPass(scene, camera, {focus: 10, aperture: o.dof.aperture || 0.002, maxblur: o.dof.maxblur || 0.008});
    composer.addPass(bokeh);
    composer.addPass(dofOut = toned(new OutputPass()));
  }

  // OFFLINE ACCUMULATION (passes > 1): every frame is rendered `passes` times and averaged in a half-float buffer, each
  // pass with the area lights moved over their surfaces, the camera moved by a sub-pixel and (render({lens})) over its
  // lens. Soft area shadows, supersampled edges and true depth of field, at K x the raster cost: a film is captured
  // offline, so a frame may take seconds (64 passes at pixelRatio 2: the kit bench ~4 s on an M4, with glass and the
  // environment occluded).
  const K = o.passes || 1;
  if (K > 1 && o.dof) throw new Error('Stage3D.create: passes and dof together — under accumulation depth of field is the lens: render({lens: 0.02, focus})');
  const areas = [];
  let acc = null, world = null, probe = null, probeGen = null, probeRT = null, ltcReady = false;
  // AN AREA SPOT'S SHADOW OFFSETS, IN TEXELS OF ITS MAP AT THE POINT IT AIMS AT. They were fixed: 1 cm along the normal
  // and a depth bias of 0.0002, which a perspective map turns into bias d^2 / near metres along the ray (2 mm at 1 m,
  // 13 cm for the daylight_side sun at 8 m): thin parts and contacts lost their shadows (the 11 mm knot's, the chrome
  // ball's; shadows began a hand's width from the base). Now both are one texel's width at the aim (the map's frustum
  // there over its size; the normal offset 1.5 of them), 1.2 mm a texel for the fitted sun, 2.5 mm per metre for an
  // unfitted spot: the least that keeps curved bodies free of acne. Fitted again at every frame (a changed focus,
  // mapSize or position), unless the page set its own bias or normalBias.
  const fitShadow = (L) => {
    const S = L.shadow, f = L.userData.stageFit;
    if (f && (S.bias !== f[0] || S.normalBias !== f[1])) return;
    const d = L.position.distanceTo(L.target.position), c = S.camera;
    const t = 2 * d * Math.tan(L.angle * S.focus) / S.mapSize.x;
    S.normalBias = 1.5 * t;
    S.bias = -t * c.far * c.near / ((c.far - c.near) * d * d);    // t metres along the ray at d, in map depth
    L.userData.stageFit = [S.bias, S.normalBias];
  };
  // THE HDRI'S OWN KEY, CUT OUT (hdri({cutKey}), a rig light marked hdri_key). The stage's environment light is never
  // shadowed, so a sun in the HDRI lit the shadows of the placed sun in its place: daylight_side's shadows on the kit
  // bench were lighter than Cycles', which shadows the HDRI's sun like any light. The key's region as the library
  // measured it (blender/kit/hdri.py: the pixels joined to its brightest at half that or more, found within 2 degrees
  // of the measured centroid) takes the mean of the ring round it, the sky that stays; returns the irradiance removed
  // (linear RGB, facing the key, the file's units). A region far from the measured size means the wrong place: throws.
  const cutKey = (tex, key) => {
    const {width: W, height: H, data} = tex.image, half = data instanceof Uint16Array, F = THREE.DataUtils;
    if (data.length !== W * H * 4 || W !== 2 * H) throw new Error('stage3d.hdri: cutKey needs an equirect RGBA HDRI');
    const get = half ? (i) => F.fromHalfFloat(data[i]) : (i) => data[i];
    const put = half ? (i, v) => { data[i] = F.toHalfFloat(v); } : (i, v) => { data[i] = v; };
    const Y = (q) => 0.2126 * get(4 * q) + 0.7152 * get(4 * q + 1) + 0.0722 * get(4 * q + 2);
    const dw = (q) => Math.cos((0.5 - (Math.floor(q / W) + 0.5) / H) * Math.PI) * (Math.PI / H) * (2 * Math.PI / W);
    const c0 = Math.floor(key.azimuth_u / 360 * W), r0 = Math.floor((0.5 - key.elevation / 180) * H), win = Math.ceil(W / 180);
    let top = -1, peak = 0;
    for (let r = Math.max(0, r0 - win); r <= Math.min(H - 1, r0 + win); r++) {
      for (let c = c0 - win; c <= c0 + win; c++) { const q = r * W + ((c % W) + W) % W, y = Y(q); if (y > peak) { peak = y; top = q; } }
    }
    const near = (q) => { const r = Math.floor(q / W), c = q % W; return [r > 0 ? q - W : -1, r < H - 1 ? q + W : -1, r * W + (c + W - 1) % W, r * W + (c + 1) % W]; };
    const mark = new Uint8Array(W * H), region = [], stack = [top], ring = new Set();
    mark[top] = 1;
    while (stack.length) {
      const q = stack.pop(); region.push(q);
      for (const n of near(q)) {
        if (n < 0 || mark[n]) continue;
        if (Y(n) >= 0.5 * peak) { mark[n] = 1; stack.push(n); } else ring.add(n);
      }
    }
    const sky = [0, 1, 2].map((ch) => [...ring].reduce((a, q) => a + get(4 * q + ch), 0) / ring.size);
    let sr = 0; const e = [0, 0, 0];
    for (const q of region) { const w = dw(q); sr += w; for (let ch = 0; ch < 3; ch++) { e[ch] += (get(4 * q + ch) - sky[ch]) * w; put(4 * q + ch, sky[ch]); } }
    if (!(sr > key.solid_angle_sr / 3 && sr < key.solid_angle_sr * 3)) throw new Error('stage3d.hdri: the key found (' + sr.toExponential(2) + ' sr) is not the library\'s (' + key.solid_angle_sr + ' sr): wrong file or orientation');
    return e;
  };
  // probe's / rig's `mirrors`: objects or promises of objects (or of lists of them) -> a flat list of Object3Ds
  const mirrorsOf = async (ms) => {
    const out = (await Promise.all([].concat(ms || []))).flat();
    for (const m of out) if (!(m && m.isObject3D)) throw new Error('Stage3D.probe: each of mirrors is an object of the stage (a mesh, a glb() model or a part of one)');
    return out;
  };
  // probe's / rig's `reflect`: REFLECTION-ONLY objects (a studio's bounce cards and soft boxes as metal sees them; a
  // Cycles emitter with only glossy ray visibility). They stand in the scene itself, never seen by the camera, cast no
  // shadow and light nothing diffusely: they are drawn only into the probe's reflection (its PMREM) and the mirrors',
  // after the room's light (its SH irradiance) is taken without them. A polished metal on a dark ground mirrors only
  // the dark ground: chrome read near-black on sci_viz 0.2.0's preview (2026-12-16)
  const reflectOf = async (rs) => {
    const out = (await Promise.all([].concat(rs || []))).flat();
    for (const r of out) {
      if (!(r && r.isObject3D)) throw new Error('Stage3D.probe: each of reflect is an object of the stage (a card mesh)');
      if (r.parent !== scene) throw new Error('Stage3D.probe: each of reflect must stand in the scene itself, not inside a group: ' + (r.name || r.type));
      r.visible = false; r.traverse((x) => { x.castShadow = x.receiveShadow = false; });
    }
    return out;
  };
  if (K > 1) {
    const RW = Math.round(W * PR), RH = Math.round(H * PR);
    const one = new THREE.WebGLRenderTarget(RW, RH, {type: THREE.HalfFloatType});
    const sum = new THREE.WebGLRenderTarget(RW, RH, {type: THREE.HalfFloatType});
    const pin = new THREE.WebGLRenderTarget(RW, RH, {type: THREE.HalfFloatType});
    // add each pass at weight 1/K: one + one blending (three's AdditiveBlending multiplies by alpha: 1/K squared)
    const qm = new THREE.ShaderMaterial({uniforms: {t: {value: one.texture}, w: {value: 1 / K}},
      vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: 'uniform sampler2D t; uniform float w; varying vec2 vUv; void main() { gl_FragColor = texture2D(t, vUv) * w; }',
      blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor,
      blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor, depthTest: false, depthWrite: false, transparent: true});
    const qs = new THREE.Scene(); qs.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), qm));
    acc = {one, sum, pin, qs, qc: new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1), RW, RH};   // tone mapping + sRGB: the finish, once, at the end
  }
  const halton = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; };

  const pending = [];
  const loader = new THREE.TextureLoader();
  const texture = (src) => {
    if (src instanceof HTMLCanvasElement || src instanceof HTMLImageElement) {
      const t = new THREE.Texture(src); t.colorSpace = THREE.SRGBColorSpace; t.needsUpdate = true;
      t.anisotropy = renderer.capabilities.getMaxAnisotropy(); return Promise.resolve(t);
    }
    return new Promise((res, rej) => loader.load(src, (t) => {
      t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = renderer.capabilities.getMaxAnisotropy(); res(t);
    }, undefined, () => rej(new Error('stage3d: cannot load ' + src))));
  };

  const loadImage = (src) => (src instanceof HTMLImageElement && src.complete ? Promise.resolve(src) : new Promise((res, rej) => {
    const im = new Image(); im.onload = () => res(im); im.onerror = () => rej(new Error('stage3d: cannot load ' + src)); im.src = src.src || src; }));

  const place = (group, p, fallback) => {
    p = p || {}; group.name = p.name || fallback; if (!group.userData.kind) group.userData.kind = 'panel'; solids.push(group);
    group.position.set(p.x || 0, p.y || 0, p.z || 0); group.rotation.set(p.rotX || 0, p.rotY || 0, p.rotZ || 0); scene.add(group); return group; };
  const st = {
    THREE: THREE_PAGE, scene, camera, renderer,
    // a three-point studio: warm key from the upper left, cool rim from behind, soft fill; plus a room environment
    // so glossy edges and glass catch real reflections. Strengths scale the whole rig.
    // a real HDRI (a photographed studio or place) as the light and what every glossy surface reflects: the single
    // biggest step from 'CG' to 'photographed' (RoomEnvironment is a stand-in). The skill ships a CC0 studio:
    // blender/kit/hdri/studio_small_09_1k.hdr (copy it next to the page). rotation (radians about up) turns the
    // reflections; background: true shows it (blurred) behind the scene.
    hdri(url, h) {
      h = h || {};
      const p = (url && url.isTexture ? Promise.resolve(url) : new HDRLoader().loadAsync(url)).then((tex) => {
        tex.mapping = THREE.EquirectangularReflectionMapping;
        const cut = h.cutKey ? cutKey(tex, h.cutKey) : null;
        const pm = new THREE.PMREMGenerator(renderer);
        scene.environment = pm.fromEquirectangular(tex).texture;
        pm.dispose();
        scene.environmentIntensity = h.intensity == null ? 0.5 : h.intensity;
        scene.environmentRotation.set(0, h.rotation || 0, 0);
        // the probe (below) draws the HDRI behind the room it captures
        world = {env: scene.environment, tex, intensity: scene.environmentIntensity, rotation: h.rotation || 0,
          cut: cut && cut.map((v) => v * scene.environmentIntensity)};
        if (h.background) {
          scene.background = tex; scene.backgroundBlurriness = h.blur == null ? 0.25 : h.blur;
          scene.backgroundIntensity = scene.environmentIntensity; scene.backgroundRotation.set(0, h.rotation || 0, 0);
        }
      }, () => { throw new Error('stage3d.hdri: cannot load ' + url); });
      pending.push(p); return p;
    },
    // THE ROOM IN THE ENVIRONMENT. Cycles lights a product by the HDRI and by the room around it: the white sweep, lit
    // by the soft boxes, bounces light onto everything and is what chrome mirrors. The stage's environment is the bare
    // HDRI, so on the kit bench its grey card got 0.06 of environment light against Cycles' 0.13 and its chrome sphere
    // mirrored a dark studio. probe({at, room, bounces}) captures the `room` objects (the sweep, a floor: glb()/mesh, or
    // their promises), lit by the stage's lights and the HDRI, over the HDRI, from `at` (the subject's centre) and
    // makes that the environment: the lit room in every reflection (a PMREM) and on every diffuse surface (its exact
    // irradiance, SH9, as a LightProbe). `bounces` (default 3, Cycles' kit setting) captures again with the room lit
    // by the last capture: light between sweep and floor. Everything else is hidden from the probe (a subject would
    // mirror itself from the wrong place; its own occlusion is the baked atlas). Captured again at every render
    // (bounces x six 128 px views, a few ms), so a frame stays a function of the state. `mirrors` (objects, meshes of a
    // glb, or their promises): each gets its own reflection, the whole stage but itself captured from its centre (six
    // more views each). Hidden from the probe, props do not mirror each other, and a mirror-like metal next to others is
    // mostly its neighbours: Cycles' brushed-steel cylinder on the kit bench shows the dark stand, the chrome ball, the
    // knot and the props' shadows on the floor in vertical streaks, the probe a pale even tube (2026-12-16).
    probe(pr) {
      pr = pr || {};
      if (!pr.at || !pr.room) throw new Error('Stage3D.probe: give at [x, y, z] (the subject\'s centre) and room (the objects around it)');
      const at = new THREE.Vector3(...pr.at), bounces = pr.bounces == null ? 3 : pr.bounces;
      if (!(bounces >= 1 && bounces <= 6)) throw new Error('Stage3D.probe: bounces is 1 to 6');
      const before = pending.slice();      // the HDRI and lights given before it
      const p = Promise.all([].concat(pr.room)).then(async (room) => {
        await Promise.all(before);
        if (!world) throw new Error('Stage3D.probe: light the stage with hdri() first (the probe draws the HDRI behind the room)');
        probe = {at, room, bounces, mirrors: await mirrorsOf(pr.mirrors), reflect: await reflectOf(pr.reflect)};
      });
      pending.push(p); return p;
    },
    // a soft box like a Blender area light: `power` in watts (same watts, same light: the kit bench's direct light on
    // its grey card was 0.083 here, 0.081 in Cycles), `width` x `height` metres (or `size` for a square), `up` the
    // direction of its height side (default: the world's up, as seen from the light). Diffuse light and shadow come
    // from a spot moved over the box pass by pass (passes > 1: a real penumbra; one pass: a soft spot at its centre);
    // reflections show the box's real shape (an LTC rect light, see the shading patch above). Returns the spot.
    areaLight(a) {
      a = a || {};
      if (!a.pos) throw new Error('Stage3D.areaLight: give pos [x, y, z] (and aim, the point it faces)');
      const w = a.width == null ? (a.size == null ? 1 : a.size) : a.width, h = a.height == null ? w : a.height;
      if (!(w > 0 && h > 0)) throw new Error('Stage3D.areaLight: width and height (or size) are metres > 0');
      const pos = new THREE.Vector3(...a.pos), aim = new THREE.Vector3(...(a.aim || [0, 1, 0]));
      const power = a.power == null ? 300 : a.power, color = a.color || '#ffffff';
      const L = new THREE.SpotLight(color, power / Math.PI, 0, a.angle || 1.2, 1, AREA_DECAY);
      L.position.copy(pos); L.target.position.copy(aim); L.userData.stageArea = true;
      L.castShadow = a.shadows !== false;
      L.shadow.mapSize.set(2048, 2048); L.shadow.radius = 2;
      L.shadow.camera.near = 0.1; L.shadow.camera.far = pos.distanceTo(aim) * 4;
      fitShadow(L);
      if (!ltcReady) { RectAreaLightUniformsLib.init(); ltcReady = true; }
      // radiance P / (pi A): what a Blender area light of P watts emits (RectAreaLight.power is exactly that)
      const R = new THREE.RectAreaLight(color, 1, w, h); R.power = power; R.userData.stageArea = true;
      const fwd = aim.clone().sub(pos).normalize();
      const ref = a.up ? new THREE.Vector3(...a.up) : (Math.abs(fwd.y) > 0.99 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0));
      const u = new THREE.Vector3().crossVectors(fwd, ref).normalize(), v = new THREE.Vector3().crossVectors(u, fwd).normalize();
      if (!(u.lengthSq() > 0.5)) throw new Error('Stage3D.areaLight: up must not point along the light\'s aim');
      R.position.copy(pos); R.up.copy(v); R.lookAt(aim);
      scene.add(L, L.target, R);
      // u: the width side, v: the height side (RectAreaLight's local x and y)
      areas.push({L, R, pos, u, v, w, h});
      return L;
    },
    // A NAMED LIGHT RIG (blender/kit/rigs.json; studio.rig builds the same one in Blender): its HDRI, turned so the
    // HDRI's key sits at the rig's key azimuth, and its area lights, placed from the subject's bounds and the camera.
    // subject: an Object3D (or glb()'s promise) or its box {min, max}; o.cam: the camera position it is placed from;
    // o.url: the HDRI file (default assets/polyhaven/<id>/<file>, where scripts/hdri.py get copies it); o.room: the
    // probe's room (the sweep, a floor), captured from the subject's centre; o.mirrors: probe()'s; any other key overrides the rig's
    // top-level fields, as in Blender. Resolves to the placement {lights, centre, size, rotation, ...}; ready() waits.
    rig(name, subject, o) {
      o = {...(o || {})};
      const cam = o.cam, url = o.url, room = o.room, mirrors = o.mirrors, reflect = o.reflect;
      delete o.cam; delete o.url; delete o.room; delete o.mirrors; delete o.reflect;
      if (!cam) throw new Error('Stage3D.rig: give {cam: [x, y, z]}, the camera position the rig is placed from');
      const r = RIG.get(RIGS.rigs, name, o), lib = HDRIS.hdris.find((e) => e.id === r.hdri);
      if (!lib) throw new Error('Stage3D.rig: HDRI ' + r.hdri + ' is not in the library (blender/kit/hdri/library.json)');
      const tm = {agx: THREE.CustomToneMapping, neutral: THREE.NeutralToneMapping}[r.view];
      if (renderer.toneMapping !== tm) throw new Error('Stage3D.rig: ' + name + ' is seen through the ' + r.view + ' view: Stage3D.create({toneMapping: \'' + r.view + '\'})');
      const p = Promise.resolve(subject).then(async (s) => {
        let lo, hi;
        if (s && s.isObject3D) { s.updateMatrixWorld(true); const b = new THREE.Box3().setFromObject(s); lo = b.min.toArray(); hi = b.max.toArray(); }
        else if (s && s.min && s.max) { lo = s.min; hi = s.max; }
        else throw new Error('Stage3D.rig: the subject is an Object3D or its box {min, max}');
        const R = RIG.place(r, lo, hi, cam, lib.measured.key.azimuth_u);
        const keyed = r.lights.map((L) => !!L.hdri_key);
        if (keyed.filter(Boolean).length > 1) throw new Error('Stage3D.rig: ' + name + ' marks more than one light hdri_key');
        await st.hdri(url || 'assets/polyhaven/' + lib.id + '/' + lib.file, {intensity: R.hdri_strength, rotation: R.rotation,
          cutKey: keyed.includes(true) ? lib.measured.key : null});
        R.lights.forEach((L, k) => {
          L.light = st.areaLight({pos: L.pos, aim: L.aim, width: L.w, height: L.h, up: L.up, power: L.energy, color: new THREE.Color(...L.color)});
          if (keyed[k]) {
            // the HDRI's key, cut from the environment, lights the scene from where the rig put this light, at infinity
            // as in the HDRI (a sun at the light's 8 m fell off 17 % over the bench's depth): a directional light of the
            // irradiance cut, shadowed by a map over the subject
            const E = 0.2126 * world.cut[0] + 0.7152 * world.cut[1] + 0.0722 * world.cut[2];
            const D = new THREE.DirectionalLight(new THREE.Color(...world.cut.map((v) => v / E)), E), d = L.light.position.distanceTo(L.light.target.position);
            D.position.copy(L.light.position); D.target.position.set(...L.aim); D.castShadow = true; D.userData.stageKey = true;
            const c = D.shadow.camera, t = 2 * R.size / 2048;
            D.shadow.mapSize.set(2048, 2048); D.shadow.radius = 2;
            c.left = c.bottom = -R.size; c.right = c.top = R.size; c.near = Math.max(0.01, d - 2 * R.size); c.far = d + 2 * R.size;
            D.shadow.normalBias = 1.5 * t; D.shadow.bias = -t / (c.far - c.near);      // fitShadow's texel rule, linear depth
            scene.add(D, D.target); L.key = D;
          }
          // the shadow map over the subject (a subject size round it), not the whole cone: from the sun's 6.8 sizes the
          // cone's map was ~2 cm a texel on the kit bench and its hard shadow came out soft and faint
          L.light.shadow.focus = Math.min(1, Math.atan(R.size / Math.hypot(...L.pos.map((v, i) => v - L.aim[i]))) / L.light.angle);
        });
        if (room) probe = {at: new THREE.Vector3(...R.centre), room: await Promise.all([].concat(room)), bounces: 3, mirrors: await mirrorsOf(mirrors),
          reflect: await reflectOf(reflect)};
        else if (mirrors || reflect) throw new Error('Stage3D.rig: mirrors and reflect need the probe: give room too');
        return R;
      });
      pending.push(p); return p;
    },
    // a model made in Blender (scripts/blender_clip.py --glb [--ao 2048]): its own materials (glTF PBR: clearcoat,
    // sheen, transmission, emissive strength), casting and taking shadows. ao: the Cycles-baked occlusion atlas
    // (<name>_ao.png, on the second UV set) — contact darkening a raster stage cannot compute; it darkens the
    // environment light, so light the model with hdri(). Resolves to the model's group, placed like a panel.
    glb(url, g) {
      g = g || {};
      const p = new GLTFLoader().loadAsync(url).catch(() => { throw new Error('stage3d.glb: cannot load ' + url); }).then(async (gl) => {
        const root = gl.scene;
        let ao = null;
        if (g.ao) {
          ao = await new THREE.TextureLoader().loadAsync(g.ao).catch(() => { throw new Error('stage3d.glb: cannot load ' + g.ao); });
          ao.flipY = false; ao.channel = 1; ao.colorSpace = THREE.NoColorSpace;
        }
        let withAtlas = 0;
        root.traverse((m) => {
          if (!m.isMesh) return;
          m.castShadow = m.receiveShadow = g.shadows !== false;
          if (ao && m.geometry.attributes.uv1) { m.material.aoMap = ao; m.material.aoMapIntensity = g.aoIntensity == null ? 1 : g.aoIntensity; withAtlas++; }
        });
        if (ao && !withAtlas) throw new Error('stage3d.glb: ' + g.ao + ' given but ' + url + ' has no second UV set (export it with blender_clip.py --glb --ao 2048)');
        root.name = g.name || 'model'; root.userData.kind = 'model';
        root.position.set(g.x || 0, g.y || 0, g.z || 0); root.rotation.set(g.rotX || 0, g.rotY || 0, g.rotZ || 0);
        if (g.scale) root.scale.setScalar(g.scale);
        scene.add(root);
        return root;
      });
      pending.push(p); return p;
    },
    // THE DEFAULT LIGHT when a film has no Look: await st.studio({subject, cam}) is the kit's product rig
    // (st.rig('product_soft'): soft boxes placed from the subject's bounds and the camera, AgX view) over a real
    // photographed studio, the kit's studio_small_09 embedded in the stage at 256 x 128 (nothing to copy beside the
    // page); resolves to the rig's placement. WHY: the high-speed rail bench page lit its track with st.studio()'s
    // procedural room and one sun, and every review read its steel and concrete as clay (2026-12-19).
    // st.studio() with no subject keeps what films made before it were lit by (a key + rim + fill and a procedural
    // room environment for reflections; test_stage3d_finish_splat's r169 golden frame holds it): never a new film's light.
    studio(s) {
      s = s || {};
      if (s.subject || s.cam) {
        if (!(s.subject && s.cam)) throw new Error('Stage3D.studio: the product rig needs both subject (the hero, or its box) and cam [x, y, z]');
        return st.rig('product_soft', s.subject, {cam: s.cam, url: studioEnv(), room: s.room});
      }
      const pm = new THREE.PMREMGenerator(renderer);
      scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture;
      scene.environmentIntensity = s.env == null ? 0.35 : s.env;
      const key = new THREE.DirectionalLight(s.keyColor || '#fff4e6', s.key == null ? 2.2 : s.key);
      key.position.set(-6, 9, 7);
      key.castShadow = true;
      key.shadow.mapSize.set(2048, 2048); key.shadow.camera.left = -12; key.shadow.camera.right = 12;
      key.shadow.camera.top = 12; key.shadow.camera.bottom = -12; key.shadow.radius = 6; key.shadow.bias = -0.0004; key.shadow.normalBias = 0.02;   // no self-shadow acne (striped rims) on curved bodies
      const rim = new THREE.DirectionalLight(s.rimColor || '#cfe3ff', s.rim == null ? 1.4 : s.rim);
      rim.position.set(5, 4, -8);
      const fill = new THREE.HemisphereLight('#ffffff', '#20242b', s.fill == null ? 0.35 : s.fill);
      scene.add(key, rim, fill);
      return {key, rim, fill};
    },
    // a spotlight that finds a subject: the one placed light (taste-notes: "light is placed, not sprayed")
    spot(target, s) {
      s = s || {};
      // soft by default: a narrow hard spot leaves a hot oval on a glossy floor (seen on the first keyframes)
      const L = new THREE.SpotLight(s.color || '#ffffff', s.intensity == null ? 40 : s.intensity, 0, s.angle || 0.35,
                                    s.penumbra == null ? 0.9 : s.penumbra, 1.6);
      L.position.set(...(s.from || [0, 9, 6])); L.castShadow = true; L.shadow.mapSize.set(2048, 2048);
      L.target = target; scene.add(L); return L;
    },
    // f.surface: a real ground (Stage3D.surface's kind: 'concrete', 'asphalt', 'ballast', 'steel', ..., or a material
    // it made, a scan's included): seeded micro-variation, a second larger sample so no tile repeats to the horizon.
    // Without it: a dark, slightly glossy floor that catches soft reflections of the screens (it grounds them).
    floor(f) {
      f = f || {};
      const g = new THREE.PlaneGeometry(f.size || 200, f.size || 200);
      const m = f.surface ? (f.surface.isMaterial ? f.surface : craft.surface(f.surface, f.seed == null ? {} : {seed: f.seed}))
        : new THREE.MeshStandardMaterial({color: f.color || '#0e1013', roughness: f.roughness == null ? 0.38 : f.roughness,
                                          metalness: f.metalness == null ? 0.55 : f.metalness});
      const mesh = new THREE.Mesh(g, m); mesh.name = 'floor'; mesh.rotation.x = -Math.PI / 2; mesh.position.y = f.y || 0;
      mesh.receiveShadow = true; scene.add(mesh); return mesh;
    },
    // a real screen as a physical panel: rounded slab, the image on its front face, a darker body, shadows both ways
    panel(src, p) {
      p = p || {};
      const group = new THREE.Group();
      const w = p.width || 6.4, depth = p.depth == null ? 0.08 : p.depth, r = p.radius == null ? 0.12 : p.radius;
      p.bezel = p.bezel == null ? 0.03 : p.bezel;
      const body = new THREE.MeshStandardMaterial({color: p.edge || '#1a1d22', roughness: 0.4, metalness: 0.2});
      const job = texture(src).then((tex) => {
        const img = tex.image, h = p.height || w * (img.height / img.width);
        const slab = new THREE.Mesh(new RoundedBoxGeometry(w, h, depth, 6, Math.min(r, depth / 2 - 1e-4)), body);
        slab.castShadow = true; slab.receiveShadow = true;
        // the screen EMITS its picture (a real display is not lit by the room): unlit, exact colours, not tone-mapped,
        // with its own rounded corners; `dim` < 1 darkens it for a background panel
        const fw = w - p.bezel * 2, fh = h - p.bezel * 2, fr = Math.max(0.001, r - p.bezel * 0.5);
        const shape = new THREE.Shape();
        shape.moveTo(-fw / 2 + fr, -fh / 2); shape.lineTo(fw / 2 - fr, -fh / 2);
        shape.quadraticCurveTo(fw / 2, -fh / 2, fw / 2, -fh / 2 + fr); shape.lineTo(fw / 2, fh / 2 - fr);
        shape.quadraticCurveTo(fw / 2, fh / 2, fw / 2 - fr, fh / 2); shape.lineTo(-fw / 2 + fr, fh / 2);
        shape.quadraticCurveTo(-fw / 2, fh / 2, -fw / 2, fh / 2 - fr); shape.lineTo(-fw / 2, -fh / 2 + fr);
        shape.quadraticCurveTo(-fw / 2, -fh / 2, -fw / 2 + fr, -fh / 2);
        const fg = new THREE.ShapeGeometry(shape, 12);
        const uv = fg.attributes.uv, pos = fg.attributes.position;
        for (let i = 0; i < uv.count; i++) uv.setXY(i, pos.getX(i) / fw + 0.5, pos.getY(i) / fh + 0.5);
        const dim = p.dim == null ? 1 : p.dim;
        const face = new THREE.Mesh(fg, new THREE.MeshBasicMaterial({map: tex, toneMapped: false,
                                                                     color: new THREE.Color(dim, dim, dim)}));
        face.position.z = depth / 2 + 0.002;
        group.add(slab, face);
        group.userData.size = [w, h]; group.userData.depth = depth;
      });
      group.userData.kind = 'panel'; group.name = p.name || baseName(src, 'panel' + solids.length); solids.push(group);
      pending.push(job);
      group.position.set(p.x || 0, p.y == null ? 2 : p.y, p.z || 0);
      group.rotation.set(p.rotX || 0, p.rotY || 0, p.rotZ || 0);
      scene.add(group);
      return group;
    },
    // a flat character or mark (a PNG with transparency) as a soft, glossy 3D body: its outline inflated into a pillow
    // (flat face rolling to a round rim), its own artwork on the face redrawn crisp at any size (the picture's few
    // colours, snapped per pixel from a smooth upscale), its main colour on the back. For a product's mascot, a cast of
    // characters, an app icon's glyph. The outline must be star-shaped about its centre (blobs, drops, flowers, clouds).
    // Returns a group standing on its own y = 0; move/squash group.userData.body for acting (see hop()).
    inflate(src, p) {
      p = p || {};
      const group = new THREE.Group(), body = new THREE.Group(); group.add(body);
      const job = loadImage(src).then((img) => {
        const iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height;
        const c = document.createElement('canvas'); c.width = iw; c.height = ih;
        const cx2 = c.getContext('2d', {willReadFrequently: true}); cx2.drawImage(img, 0, 0);
        const px = cx2.getImageData(0, 0, iw, ih).data, A = (x, y) => {
          x = Math.max(0, Math.min(iw - 1, x)); y = Math.max(0, Math.min(ih - 1, y));
          const x0 = Math.floor(x), y0 = Math.floor(y), x1 = Math.min(iw - 1, x0 + 1), y1 = Math.min(ih - 1, y0 + 1), fx = x - x0, fy = y - y0;
          const a = (xx, yy) => px[(yy * iw + xx) * 4 + 3] / 255;
          return (a(x0, y0) * (1 - fx) + a(x1, y0) * fx) * (1 - fy) + (a(x0, y1) * (1 - fx) + a(x1, y1) * fx) * fy; };
        let n = 0, mx = 0, my = 0; const bins = new Map();
        for (let y = 0; y < ih; y++) for (let x = 0; x < iw; x++) { const i = (y * iw + x) * 4; if (px[i + 3] < 128) continue;
          n++; mx += x; my += y;
          if (px[i + 3] > 230) { const k = (px[i] >> 4) * 256 + (px[i + 1] >> 4) * 16 + (px[i + 2] >> 4), b = bins.get(k) || [0, 0, 0, 0];
            b[0]++; b[1] += px[i]; b[2] += px[i + 1]; b[3] += px[i + 2]; bins.set(k, b); } }
        if (!n) throw new Error('stage3d.inflate: ' + src + ' has no opaque pixels (it needs a transparent background)');
        const ccx = mx / n, ccy = my / n;
        // the outline as a radius per angle (px), marched out from the centre along the alpha edge
        const NA = 256, raw = [];
        for (let i = 0; i < NA; i++) { const a = i / NA * Math.PI * 2, dx = Math.cos(a), dy = -Math.sin(a); let r = 0;
          while (A(ccx + dx * r, ccy + dy * r) >= 0.5) { r += 0.25; const x = ccx + dx * r, y = ccy + dy * r;
            // the shape runs into the picture's edge: no outline to trace (an opaque tile, a cropped character)
            if (x < 0 || y < 0 || x > iw - 1 || y > ih - 1) throw new Error('stage3d.inflate: ' + src + ' touches the image edge; it needs '
              + 'the whole shape on a transparent background (cut it out, or pass a mark without its tile)'); }
          // the 0.5-alpha crossing between the last two steps (sub-pixel), not the step it was found on
          if (r > 0) { const a0 = A(ccx + dx * (r - 0.25), ccy + dy * (r - 0.25)), a1 = A(ccx + dx * r, ccy + dy * r);
            r = r - 0.25 + 0.25 * (a0 - 0.5) / Math.max(1e-6, a0 - a1); }
          raw.push(Math.max(1, r)); }
        // a traced outline carries pixel noise (+-0.5 px), which the steep rim of the dome turns into visible ridges on a
        // small cut-out: smooth it around the circle (gaussian over ~3 degrees, a few px of arc) before building the body
        const SIG = 2, KW = 6, rr = raw.map((_, i) => { let s = 0, w = 0;
          for (let k = -KW; k <= KW; k++) { const g = Math.exp(-k * k / (2 * SIG * SIG)); s += g * raw[(i + k + NA) % NA]; w += g; } return s / w; });
        // the traced outline must BE the shape. Holes: transparent pixels the picture's edge cannot reach (a background
        // removed by colour punches out white eyes). Lost parts: solid pixels outside the traced outline (a crescent's
        // horns, a second piece, anything not star-shaped about the centre).
        const reach = new Uint8Array(iw * ih), stack = [];
        const seed = (x, y) => { const i = y * iw + x; if (!reach[i] && px[i * 4 + 3] < 128) { reach[i] = 1; stack.push(i); } };
        for (let x = 0; x < iw; x++) { seed(x, 0); seed(x, ih - 1); } for (let y = 0; y < ih; y++) { seed(0, y); seed(iw - 1, y); }
        while (stack.length) { const i = stack.pop(), x = i % iw, y = (i - x) / iw;
          if (x > 0) seed(x - 1, y); if (x < iw - 1) seed(x + 1, y); if (y > 0) seed(x, y - 1); if (y < ih - 1) seed(x, y + 1); }
        let holes = 0, lost = 0;
        for (let y = 0; y < ih; y++) for (let x = 0; x < iw; x++) { const i = y * iw + x;
          if (px[i * 4 + 3] < 128) { if (!reach[i]) holes++; continue; }
          const ang = Math.atan2(-(y - ccy), x - ccx), f = ((ang + Math.PI * 2) % (Math.PI * 2)) / (Math.PI * 2) * NA, i0 = Math.floor(f) % NA;
          if (Math.hypot(x - ccx, y - ccy) > Math.max(rr[i0], rr[(i0 + 1) % NA]) + 1.5) lost++; }
        if (holes > n * 0.002) throw new Error('stage3d.inflate: ' + src + ' has transparent holes inside its shape (' + holes + ' px): '
          + 'a background removed by colour also removed parts of the face; cut it out with scripts/cutout.py (flood fill from the edge)');
        if (lost > n * 0.01) throw new Error('stage3d.inflate: ' + src + ' is not one star-shaped body (' + lost + ' of ' + n + ' solid px lie '
          + 'outside the outline traced from its centre): a crescent, a ring or several parts cannot be inflated');
        const R = Math.max(...rr), rOf = (a) => { a = ((a % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2);
          const f = a / (Math.PI * 2) * NA, i0 = Math.floor(f) % NA, i1 = (i0 + 1) % NA, k = f - Math.floor(f);
          return (rr[i0] * (1 - k) + rr[i1] * k) / R; };
        // the picture's own colours (bins over 1.5% of the body), the largest is the body colour
        const tot = [...bins.values()].reduce((s, b) => s + b[0], 0);
        // small parts keep their colour (a four-colour logo on a white tile): a bin counts from 0.3% of the body or 4
        // pixels; near-duplicates (anti-aliased blends) merge into the larger colour
        const pal = [...bins.values()].filter((b) => b[0] >= Math.max(4, tot * 0.003)).sort((a, b) => b[0] - a[0]).map((b) => [b[1] / b[0], b[2] / b[0], b[3] / b[0]]);
        const merged0 = []; for (const q of pal) if (!merged0.some((m) => Math.hypot(m[0] - q[0], m[1] - q[1], m[2] - q[2]) < 56)) merged0.push(q);
        // an anti-aliased edge between two colours (an eye's rim on the body) is a BLEND: a colour lying on the segment
        // between two larger ones is dropped, or it is kept as a colour of its own and rings every mark with a halo
        const onSeg = (q, a, b) => { const ab = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], aq = [q[0] - a[0], q[1] - a[1], q[2] - a[2]];
          const L2 = ab[0] ** 2 + ab[1] ** 2 + ab[2] ** 2; if (L2 < 1) return false; const k = (aq[0] * ab[0] + aq[1] * ab[1] + aq[2] * ab[2]) / L2;
          if (k < 0.12 || k > 0.88) return false; return Math.hypot(aq[0] - k * ab[0], aq[1] - k * ab[1], aq[2] - k * ab[2]) < 28; };
        const merged = merged0.filter((q, i) => !merged0.slice(0, i).some((a, j) => merged0.slice(0, i).some((b, l) => l > j && onSeg(q, a, b))));
        if (!merged.length) throw new Error('stage3d.inflate: ' + src + ' has no solid colour (every pixel is semi-transparent)');
        // flat art (a few colours) is snapped crisp; shaded art (a gradient, a photo) keeps its smooth upscale instead of banding
        const snap = merged.length <= 12;
        const bodyCol = p.color ? new THREE.Color(p.color) : new THREE.Color().setRGB(merged[0][0] / 255, merged[0][1] / 255, merged[0][2] / 255, THREE.SRGBColorSpace);
        // the face: a smooth upscale, each pixel snapped to the nearest palette colour (crisp edges at any size)
        const S = p.faceRes || 1024, half = R * 1.04, fc = document.createElement('canvas'); fc.width = fc.height = S;
        const f2 = fc.getContext('2d', {willReadFrequently: true}); f2.imageSmoothingEnabled = true; f2.imageSmoothingQuality = 'high';
        f2.fillStyle = '#' + bodyCol.getHexString(THREE.SRGBColorSpace); f2.fillRect(0, 0, S, S);
        // the cut-out's soft fringe carries the old background's colour (near white): painted as body colour instead, or it
        // snaps to the eye colour and rings the rim with white specks
        const sc0 = document.createElement('canvas'); sc0.width = iw; sc0.height = ih; const s0 = sc0.getContext('2d'), sd = s0.createImageData(iw, ih);
        const bs = new THREE.Color(bodyCol).convertLinearToSRGB();
        for (let i = 0; i < px.length; i += 4) { const solid = px[i + 3] >= 230; sd.data[i] = solid ? px[i] : Math.round(bs.r * 255);
          sd.data[i + 1] = solid ? px[i + 1] : Math.round(bs.g * 255); sd.data[i + 2] = solid ? px[i + 2] : Math.round(bs.b * 255); sd.data[i + 3] = 255; }
        s0.putImageData(sd, 0, 0);
        // flat art enlarged many times (a 60 px cut-out onto a 1024 px face) is softened by about half a source pixel
        // before the snap below, so the snapped edges follow smooth curves instead of the bilinear upscale's lumps
        const up = S / (2 * half);
        if (snap && up > 3) f2.filter = 'blur(' + (up * 0.45).toFixed(1) + 'px)';
        f2.drawImage(sc0, (ccx - half) / (2 * half) * -S, (ccy - half) / (2 * half) * -S, iw / (2 * half) * S, ih / (2 * half) * S);
        f2.filter = 'none';
        const fd = f2.getImageData(0, 0, S, S), d = fd.data;
        if (snap) for (let i = 0; i < d.length; i += 4) { let best = 0, bd = 1e9;
          for (let j = 0; j < merged.length; j++) { const m = merged[j], e = (d[i] - m[0]) ** 2 + (d[i + 1] - m[1]) ** 2 + (d[i + 2] - m[2]) ** 2; if (e < bd) { bd = e; best = j; } }
          d[i] = merged[best][0]; d[i + 1] = merged[best][1]; d[i + 2] = merged[best][2]; d[i + 3] = 255; }
        // EYES: a character's face with 1-3 compact marks (its eyes) gets them as separate raised 3D eyes that can
        // blink and look (Stage3D.blink / Stage3D.look); the painted marks are lifted off the face (body colour under
        // them). A face with more marks (a logo's letters) keeps them painted. p.eyes = false keeps them painted too.
        let marks = [];
        const eyesFound = []; let eyeReason = p.eyes === false ? 'p.eyes is false' : !snap ? 'shaded art' : null;
        if (snap && p.eyes !== false) {
          const b0 = merged[0], lab = new Int32Array(S * S).fill(-1), comps = [];
          const isMark = (i) => (d[i * 4] - b0[0]) ** 2 + (d[i * 4 + 1] - b0[1]) ** 2 + (d[i * 4 + 2] - b0[2]) ** 2 > 400;
          for (let i0 = 0; i0 < S * S && comps.length < 12; i0++) { if (lab[i0] >= 0 || !isMark(i0)) continue;
            const c = {n: 0, sx: 0, sy: 0, sxx: 0, syy: 0, sxy: 0, r: 0, g: 0, b: 0, x0: S, x1: 0, y0: S, y1: 0, px: []}, st = [i0];
            lab[i0] = comps.length;
            while (st.length) { const i = st.pop(), x = i % S, y = (i - x) / S;
              c.n++; c.sx += x; c.sy += y; c.sxx += x * x; c.syy += y * y; c.sxy += x * y; c.r += d[i * 4]; c.g += d[i * 4 + 1]; c.b += d[i * 4 + 2];
              c.x0 = Math.min(c.x0, x); c.x1 = Math.max(c.x1, x); c.y0 = Math.min(c.y0, y); c.y1 = Math.max(c.y1, y); c.px.push(i);
              for (const j of [i - 1, i + 1, i - S, i + S]) if (j >= 0 && j < S * S && lab[j] < 0 && Math.abs((j % S) - x) <= 1 && isMark(j)) { lab[j] = comps.length; st.push(j); } }
            comps.push(c); }
          // specks (an anti-aliased crumb, a highlight pixel left by the snap) are not marks: left painted, not counted
          // and eyes are alike in size: a mark under a quarter of the largest is a speck too, whatever its own size
          // and a mark out at the outline is the cut-out's edge fringe (beyond 82 % of the radius there; that rim shows the
          // body colour anyway, not the face), never an eye
          const kk = R / half, rimOf = (c) => { const x = (c.sx / c.n / S - 0.5) * 2 / kk, y = (0.5 - c.sy / c.n / S) * 2 / kk;
            return Math.hypot(x, y) / Math.max(1e-6, rOf(Math.atan2(y, x))); };
          comps.splice(0, comps.length, ...comps.filter((c) => rimOf(c) <= 0.82));
          const A = S * S, big = Math.max(0, ...comps.map((c) => c.n));
          comps.splice(0, comps.length, ...comps.filter((c) => c.n >= A * 0.0004 && c.n >= 0.25 * big));
          const eyeLike = (c) => c.n > A * 0.0008 && c.n < A * 0.06 && c.n / ((c.x1 - c.x0 + 1) * (c.y1 - c.y0 + 1)) > 0.45;
          marks = comps.map((c) => ({share: +(c.n / A).toFixed(4), fill: +(c.n / ((c.x1 - c.x0 + 1) * (c.y1 - c.y0 + 1))).toFixed(2),
                                     at: [Math.round(c.sx / c.n), Math.round(c.sy / c.n)], rgb: [c.r, c.g, c.b].map((v) => Math.round(v / c.n))}));
          // why no separate eyes, when there are none (group.userData.eyeReason): a film can say it, a reviewer read it
          eyeReason = !comps.length ? 'no marks on the face' : comps.length > 3 ? comps.length + ' marks (a logo, not eyes)'
            : comps.filter((c) => !eyeLike(c)).map((c) => 'a mark of ' + (100 * c.n / A).toFixed(2) + '% of the face, fill '
              + (c.n / ((c.x1 - c.x0 + 1) * (c.y1 - c.y0 + 1))).toFixed(2)).join('; ') || null;
          if (comps.length >= 1 && comps.length <= 3 && comps.every(eyeLike)) for (const c of comps) {
            const mx = c.sx / c.n, my = c.sy / c.n, vxx = c.sxx / c.n - mx * mx, vyy = c.syy / c.n - my * my, vxy = c.sxy / c.n - mx * my;
            const tr = vxx + vyy, det = vxx * vyy - vxy * vxy, l1 = tr / 2 + Math.sqrt(Math.max(0, tr * tr / 4 - det)), l2 = Math.max(1e-6, tr - l1);
            eyesFound.push({cx: mx, cy: my, a: 2 * Math.sqrt(l1), b: 2 * Math.sqrt(l2), ang: 0.5 * Math.atan2(2 * vxy, vxx - vyy),
                            col: [c.r / c.n, c.g / c.n, c.b / c.n]});
            for (const i of c.px) { d[i * 4] = b0[0]; d[i * 4 + 1] = b0[1]; d[i * 4 + 2] = b0[2]; }   // lifted off the face
          }
        }
        if (snap) f2.putImageData(fd, 0, 0);
        const tex = new THREE.CanvasTexture(fc); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
        // the face's marks (eyes, a logo's parts) stand slightly proud of the body: a soft relief map where the face is
        // not the body colour, so they catch the light like the inset glossy eyes of the real icon (p.relief, 0 = flat)
        let bump = null; const relief = p.relief == null ? 1 : p.relief;
        if (snap && relief > 0) { const bc = document.createElement('canvas'); bc.width = bc.height = S; const b2 = bc.getContext('2d'), bd2 = b2.createImageData(S, S);
          const fd2 = f2.getImageData(0, 0, S, S).data, b0 = merged[0];
          for (let i = 0; i < fd2.length; i += 4) { const on = (fd2[i] - b0[0]) ** 2 + (fd2[i + 1] - b0[1]) ** 2 + (fd2[i + 2] - b0[2]) ** 2 > 400 ? 255 : 0;
            bd2.data[i] = bd2.data[i + 1] = bd2.data[i + 2] = on; bd2.data[i + 3] = 255; }
          b2.putImageData(bd2, 0, 0); const bc2 = document.createElement('canvas'); bc2.width = bc2.height = S; const b3 = bc2.getContext('2d');
          b3.filter = 'blur(' + Math.max(2, S / 256).toFixed(1) + 'px)'; b3.drawImage(bc, 0, 0); bump = new THREE.CanvasTexture(bc2); }
        // the inflated body (outline radius 1 = R px): front dome `front`, back dome `back`, rings centre -> rim
        const front = p.front == null ? 0.42 : p.front, back = p.back == null ? 0.3 : p.back, N = 192, SR = 40;
        const prof = (s) => Math.pow(Math.max(0, 1 - Math.pow(s, 4)), 0.4);
        const pos = [], uv = [], idx = [], k = R / half;
        const ring = (side) => { const base = pos.length / 3;
          pos.push(0, 0, side * (side > 0 ? front : back)); uv.push(0.5, 0.5);
          for (let j = 1; j <= SR; j++) { const s = 1 - Math.pow(1 - j / SR, 2); for (let i = 0; i < N; i++) { const a = i / N * Math.PI * 2, r = rOf(a) * s;
            const x = Math.cos(a) * r, y = Math.sin(a) * r; pos.push(x, y, side * (side > 0 ? front : back) * prof(s)); uv.push(0.5 + x * k / 2, 0.5 + y * k / 2); } }
          const at = (j, i) => (j === 0 ? base : base + 1 + (j - 1) * N + (i % N)), start = idx.length;
          for (let i = 0; i < N; i++) side > 0 ? idx.push(at(0, 0), at(1, i), at(1, i + 1)) : idx.push(at(0, 0), at(1, i + 1), at(1, i));
          let mid = null;
          for (let j = 1; j < SR; j++) { if (mid == null && 1 - Math.pow(1 - j / SR, 2) >= 0.86) mid = idx.length;
            for (let i = 0; i < N; i++) { const a = at(j, i), b = at(j, i + 1), c2 = at(j + 1, i), e = at(j + 1, i + 1);
              side > 0 ? idx.push(a, c2, b, b, c2, e) : idx.push(a, b, c2, b, e, c2); } }
          return [start, mid, idx.length]; };
        const gF = ring(1), gB = ring(-1);
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
        g.setIndex(idx); g.computeVertexNormals(); // the face picture is projected straight on, so it covers the front of the dome only; on the steep rim it would
        // stretch each edge texel into a streak, so the rim (s >= 0.86, outside every face feature) and the back are body colour
        g.addGroup(gF[0], gF[1] - gF[0], 0); g.addGroup(gF[1], gF[2] - gF[1], 1); g.addGroup(gB[0], gB[2] - gB[0], 1);
        const mat = (map) => new THREE.MeshPhysicalMaterial({map, color: map ? 0xffffff : bodyCol, roughness: p.roughness == null ? 0.36 : p.roughness,
          metalness: 0, clearcoat: p.clearcoat == null ? 1 : p.clearcoat, clearcoatRoughness: 0.08,
          bumpMap: map ? bump : null, bumpScale: 3 * relief, envMapIntensity: p.env == null ? 1 : p.env,
          // the marks keep their own brightness in any light (white eyes stay white in a night scene, as in the art)
          emissive: map && bump ? 0xffffff : 0x000000, emissiveMap: map ? bump : null, emissiveIntensity: map && bump ? (p.markGlow == null ? 0.35 : p.markGlow) : 0});
        const mesh = new THREE.Mesh(g, [mat(tex), mat(null)]); mesh.castShadow = true; mesh.receiveShadow = true;
        // size: `width` is the outline's widest extent in scene units; the body sits ON y = 0 of the group (feet down)
        const xs = rr.map((r, i) => Math.cos(i / NA * Math.PI * 2) * r / R), ys = rr.map((r, i) => Math.sin(i / NA * Math.PI * 2) * r / R);
        const sc = (p.width || 1) / (Math.max(...xs) - Math.min(...xs));
        mesh.scale.setScalar(sc); mesh.position.set(-(Math.max(...xs) + Math.min(...xs)) / 2 * sc, -Math.min(...ys) * sc, 0);
        body.add(mesh); group.userData.size = [p.width || 1, (Math.max(...ys) - Math.min(...ys)) * sc]; group.userData.color = bodyCol;
        // the body's exact volume, for contacts(): a point (mesh-local) is inside when it lies within the outline at
        // its angle and between the back and front domes there
        mesh.userData.inside = (x, y, z) => { const r = Math.hypot(x, y), a = Math.atan2(y, x), rr0 = rOf(a);
          if (r >= rr0) return false; const ps = prof(r / rr0); return z < front * ps && z > -back * ps; };
        group.userData.mesh = mesh;
        // the eyes: a pill (superellipse) pillow per mark, on the dome, tilted to its surface; a lid container that
        // squashes for a blink; placed again (x, y offset) for a look
        const zf = (x, y) => { const r = Math.hypot(x, y), r0 = rOf(Math.atan2(y, x)); return front * prof(Math.min(0.98, r / Math.max(1e-6, r0))); };
        const eyes = eyesFound.map((e) => {
          const u = 2 / (k * S), a = e.a * u, b = e.b * u, x0 = (e.cx / S - 0.5) * 2 / k, y0 = (0.5 - e.cy / S) * 2 / k;
          const rf = (t) => Math.pow(Math.pow(Math.abs(Math.cos(t) / a), 2.6) + Math.pow(Math.abs(Math.sin(t) / b), 2.6), -1 / 2.6);
          const NE = 64, SE = 10, P = [], I = [], fz = 0.35 * b, bz = 0.05 * b;
          const pr = (side) => { const base = P.length / 3; P.push(0, 0, side > 0 ? fz : -bz);
            for (let j = 1; j <= SE; j++) { const sj = 1 - Math.pow(1 - j / SE, 2); for (let i = 0; i < NE; i++) { const t = i / NE * Math.PI * 2, r = rf(t) * sj;
              P.push(Math.cos(t) * r, Math.sin(t) * r, (side > 0 ? fz : -bz) * prof(sj)); } }
            const at = (j, i) => (j === 0 ? base : base + 1 + (j - 1) * NE + (i % NE));
            for (let i = 0; i < NE; i++) side > 0 ? I.push(at(0, 0), at(1, i), at(1, i + 1)) : I.push(at(0, 0), at(1, i + 1), at(1, i));
            for (let j = 1; j < SE; j++) for (let i = 0; i < NE; i++) { const q = at(j, i), w = at(j, i + 1), c2 = at(j + 1, i), z2 = at(j + 1, i + 1);
              side > 0 ? I.push(q, c2, w, w, c2, z2) : I.push(q, w, c2, w, z2, c2); } };
          pr(1); pr(-1);
          const eg = new THREE.BufferGeometry(); eg.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); eg.setIndex(I); eg.computeVertexNormals();
          const ec = new THREE.Color().setRGB(e.col[0] / 255, e.col[1] / 255, e.col[2] / 255, THREE.SRGBColorSpace);
          const em = new THREE.Mesh(eg, new THREE.MeshPhysicalMaterial({color: ec, roughness: 0.25, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.05,
            emissive: ec, emissiveIntensity: p.markGlow == null ? 0.35 : p.markGlow, envMapIntensity: p.env == null ? 1 : p.env}));
          em.rotation.z = -e.ang; em.castShadow = true;
          const lid = new THREE.Group(); lid.add(em);
          const holder = new THREE.Group(); holder.add(lid); mesh.add(holder);
          const place = (x, y) => { const r = Math.hypot(x, y), lim = 0.8 * rOf(Math.atan2(y, x));
            if (r > lim) { x *= lim / r; y *= lim / r; }                 // a look keeps the eye on the face, inside its rim
            const h = 0.01, z = zf(x, y);
            const nrm = new THREE.Vector3(-(zf(x + h, y) - zf(x - h, y)) / (2 * h), -(zf(x, y + h) - zf(x, y - h)) / (2 * h), 1).normalize();
            holder.position.set(x, y, z - 0.25 * bz); holder.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), nrm); };
          place(x0, y0);
          const fits = (x, y) => Math.hypot(x, y) <= 0.8 * rOf(Math.atan2(y, x));
          return {lid, mesh: em, x0, y0, place, fits};
        });
        group.userData.eyes = eyes; group.userData.eyeReason = eyes.length ? null : eyeReason; group.userData.marks = marks;
      });
      pending.push(job);
      group.userData.body = body;
      group.userData.kind = 'character'; group.name = p.name || baseName(src, 'character' + solids.length); solids.push(group);
      group.position.set(p.x || 0, p.y || 0, p.z || 0); group.rotation.set(p.rotX || 0, p.rotY || 0, p.rotZ || 0);
      scene.add(group);
      return group;
    },
    // devices at their real proportions (devices.js): the phone, tablet and laptop a product film shows. `screen` is a
    // canvas at the device's display aspect (or fit: 'contain'); call obj.userData.refresh() after drawing on it.
    phone(screen, p) { return place(DEV.handheld(st, 'phone', screen, p || {}), p, 'phone'); },
    tablet(screen, p) { return place(DEV.handheld(st, 'tablet', screen, p || {}), p, 'tablet'); },
    laptop(screen, p) { return place(DEV.laptop(st, screen, p || {}), p, 'laptop'); },
    // a lit card (paper, a UI chip, a sticky note) whose rounded outline is the PICTURE's own: the corner radius is read
    // from the picture's transparent corners (or p.radius), so no square backing shows past a rounded face (the Grok
    // Bot chips, 2026-11-18). Body colour p.color (else the picture's centre-left colour); p.glow lifts it in a dark set.
    card(src, p) {
      p = p || {};
      const group = new THREE.Group(), w = p.width || 1, depth = p.depth == null ? 0.006 : p.depth;
      const job = texture(src).then((tex) => {
        const img = tex.image, iw = img.width, ih = img.height, h = p.height || w * ih / iw;
        let rpx = 0, col = p.color;
        {
          const c = document.createElement('canvas'); c.width = iw; c.height = ih; const g = c.getContext('2d', {willReadFrequently: true}); g.drawImage(img, 0, 0);
          const a = (x, y) => g.getImageData(x, y, 1, 1).data;
          // a rounded corner of radius R meets the diagonal at R(1 - 1/sqrt 2) from the corner
          let k = 0; while (k < Math.min(iw, ih) / 2 && a(k, k)[3] < 128) k++;
          rpx = k >= Math.min(iw, ih) / 2 ? 0 : k / (1 - Math.SQRT1_2);   // a blank picture (nothing drawn yet) has no corners
          if (!col) { const q = a(Math.round(iw * 0.03 + rpx * 0.3), Math.round(ih / 2)); col = 'rgb(' + q[0] + ',' + q[1] + ',' + q[2] + ')'; }
        }
        // the card's outline IS its picture's: a radius that disagrees with the picture's own rounded corners leaves the
        // slab showing past them (grey corners: the job-hunt film's pill chip on radius 0.02, its Word window on 0.06)
        const rPic = rpx * w / iw;
        if (p.radius != null && rpx > 0 && Math.abs(p.radius - rPic) > Math.max(0.15 * rPic, 1.5 * w / iw))
          throw new Error('stage3d.card ' + (p.name || '') + ': radius ' + p.radius.toFixed(4) + ' disagrees with the picture\'s own corners ('
            + rPic.toFixed(4) + ', ' + rpx.toFixed(1) + ' px of ' + iw + '); leave radius out and the card takes the picture\'s');
        const r = Math.min(p.radius != null ? p.radius : rPic, w / 2 - 1e-4, h / 2 - 1e-4);
        const body = new THREE.Mesh(DEV.slab(w, h, depth, Math.max(r, 1e-4), Math.min(depth / 3, Math.max(r, 1e-4) / 2)), new THREE.MeshStandardMaterial({color: col, roughness: p.roughness == null ? 0.7 : p.roughness}));
        body.castShadow = true; body.receiveShadow = true;
        const glow = p.glow || 0;
        const face = new THREE.Mesh(DEV.rrPlane(w, h, Math.max(r, 1e-4)), new THREE.MeshStandardMaterial({map: tex, transparent: true, roughness: p.roughness == null ? 0.7 : p.roughness,
          emissive: glow ? '#ffffff' : '#000000', emissiveMap: glow ? tex : null, emissiveIntensity: glow}));
        face.position.z = depth / 2 + 0.0005; group.add(body, face);
        group.userData.size = [w, h]; group.userData.depth = depth; group.userData.radius = r; group.userData.tex = tex;
      });
      pending.push(job);
      group.userData.kind = 'panel'; group.userData.refresh = () => { if (group.userData.tex) group.userData.tex.needsUpdate = true; };
      return place(group, p, baseName(src, 'card' + solids.length));
    },
    // a point in the scene -> its [x, y] in the canvas's CSS pixels (W x H), for 2D marks drawn over the frame
    project(v) { camera.updateMatrixWorld(); const q = (v.isVector3 ? v.clone() : new THREE.Vector3(...v)).project(camera); return [(q.x + 1) / 2 * W, (1 - q.y) / 2 * H]; },
    // the four corners of a panel's, card's or device's front face (or of local points p.corners) on screen, in order
    // round it: what a mark that frames the object follows (Stage3D.brackets), so it tilts and foreshortens WITH it
    quad(obj, p) {
      p = p || {}; obj.updateWorldMatrix(true, true); const s = p.size || obj.userData.display && [obj.userData.display.w, obj.userData.display.h] || obj.userData.size;
      const z = p.z != null ? p.z : (obj.userData.faceZ || obj.userData.depth / 2 || 0), m = p.margin || 0;
      const pts = p.corners || [[-s[0] / 2 - m, s[1] / 2 + m, z], [s[0] / 2 + m, s[1] / 2 + m, z], [s[0] / 2 + m, -s[1] / 2 - m, z], [-s[0] / 2 - m, -s[1] / 2 - m, z]];
      return pts.map((q) => st.project(new THREE.Vector3(...q).applyMatrix4(obj.matrixWorld)));
    },
    // SCREEN <-> WORLD. Every helper here brings the world matrices it reads up to date first (parents included): on a
    // page's first frame nothing has rendered yet, and a matrix read then is the identity (probe_creative B,
    // 2026-12-03: the first frame each render page drew had the camera elsewhere).
    // st.screenPoint(device, x, y): layout pixel (x, y) of a device's display (st.phone / tablet / laptop) or of a panel's
    // or card's picture (a Stage3D.screen canvas: its layout `size`; a canvas the page paints itself: the object's
    // userData.layout = [w, h] when set, else its pixels; a letterboxed picture: where it is drawn) -> {pos (world Vector3, on the face), normal (outward, unit), right and up (unit, the
    // layout's +x and -y in the world), px (world size of one layout px), size: [layout w, h]}
    screenPoint(obj, x, y) {
      const f = displayFace(obj); f.mesh.updateWorldMatrix(true, false);
      const at = (xx, yy) => f.local(xx, yy).applyMatrix4(f.mesh.matrixWorld);
      const pos = at(x, y), M = f.mesh.matrixWorld;
      return {pos, normal: new THREE.Vector3(0, 0, 1).transformDirection(M), right: new THREE.Vector3(1, 0, 0).transformDirection(M),
        up: new THREE.Vector3(0, 1, 0).transformDirection(M), px: at(x + 1, y).distanceTo(pos), size: f.size};
    },
    // ON A SURFACE (bodies.js). st.mount(obj, host, {at, face, lift, spin}): obj flush on host — its back on the
    // surface, its face along the surface's normal, its up along the surface's up — and a child of host from then on,
    // so it moves, turns and scales with it. at: [x, y] layout px of host's display (a panel, card, device), or with
    // face ('+z' front, '-z', '+x', '-x', '+y' top, '-y') [u, v] 0..1 across that face of host's own box (a character, a
    // model, any group). lift: metres off (0.002). spin: radians about the normal. A thing ON something is mounted,
    // never placed by position alone: placed, it keeps its own angle while the host turns and sinks into it.
    // st.mountPose(obj, host, o) -> {pos, quat} (world) without moving it: the end pose of a landing, blended into with
    // pos.lerp / quat.slerp. st.unmount(obj): back to the scene where it is now.
    mountPose(obj, host, o) { return BOD.mountPose(obj, host, o, st.screenPoint); },
    mount(obj, host, o) {
      const m = BOD.mountPose(obj, host, o, st.screenPoint);
      host.attach(obj); BOD.setWorldPose(obj, m.pos, m.quat); return obj;
    },
    unmount(obj) { scene.attach(obj); return obj; },
    // a camera pose that frames the layout-px region {x, y, w, h} of a device's screen: its centre in the middle of the
    // frame, the region `fill` of the frame along its tighter side, seen square on (or from the world direction `from`,
    // [dx, dy, dz] toward the camera), the screen's own up as the camera's. -> {pos, look, fov, up}: pass it to render(),
    // or as a key of cameraPath ({t, ...pose}). Computed for where the device is NOW (a device that moves later: call
    // it again at that pose's time).
    frameRegion(obj, r, o) {
      o = o || {}; const fill = o.fill == null ? 0.8 : o.fill, fov = o.fov || 30, aspect = o.aspect || W / H;
      if (!(r && r.w > 0 && r.h > 0)) throw new Error('st.frameRegion: give the region {x, y, w, h} in layout px (w, h > 0)');
      if (!(fill > 0 && fill <= 1)) throw new Error('st.frameRegion: fill is the share of the frame, 0 < fill <= 1');
      const c = st.screenPoint(obj, r.x + r.w / 2, r.y + r.h / 2), tan = Math.tan(fov * Math.PI / 360);
      const dir = o.from ? new THREE.Vector3(...o.from).normalize() : c.normal;
      if (Math.abs(dir.dot(c.up)) > 0.999) throw new Error('st.frameRegion: `from` runs along the screen\'s up; no camera can keep it up');
      const dist = Math.max(r.h * c.px / 2 / tan, r.w * c.px / 2 / (tan * aspect)) / fill, pos = c.pos.clone().addScaledVector(dir, dist);
      return {pos: [pos.x, pos.y, pos.z], look: [c.pos.x, c.pos.y, c.pos.z], fov, up: [c.up.x, c.up.y, c.up.z]};
    },
    // a world point -> [x, y, depth]: its pixel in the frame (canvas CSS px, W x H, where a 2D layer over the canvas
    // draws it) and its distance in front of the camera (negative: behind it, x and y mean nothing). The camera as the
    // last render() set it, or as the pose `cam` sets it (same fields as render()) without drawing.
    toScreen(v, cam) {
      if (cam) aim(cam);
      camera.updateMatrixWorld();
      const p = v.isVector3 ? v.clone() : new THREE.Vector3(...v), q = p.clone().project(camera);
      const depth = p.sub(camera.position).dot(camera.getWorldDirection(new THREE.Vector3()));
      return [(q.x + 1) / 2 * W, (1 - q.y) / 2 * H, depth];
    },
    cameraPath: (keys, o) => cameraPath(keys, o),
    // the panels and cards the camera shows now, each as its front face's corners in PAGE pixels: what
    // picture_legibility_qa crops off the rendered frame to ask whether the picture on it can be seen at all
    // (userData.blankOk: a face meant to be empty)
    pictures() {
      scene.updateMatrixWorld(true); camera.updateMatrixWorld();
      const fr = new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
      const shown = (ob) => { for (let e = ob; e; e = e.parent) if (!e.visible) return false; return true; };
      const rc = renderer.domElement.getBoundingClientRect();
      return solids.filter((ob) => ob.userData.kind === 'panel' && ob.userData.size && !ob.userData.blankOk && shown(ob)
        && fr.containsPoint(new THREE.Vector3().setFromMatrixPosition(ob.matrixWorld)))
        .map((ob) => ({name: ob.name, quad: st.quad(ob).map(([x, y]) => [rc.left + x * rc.width / W, rc.top + y * rc.height / H])}));
    },
    // the picture under frame pixel (x, y) (W x H): {obj, name, at: [layout x, layout y]} of the panel, card or device
    // display seen there, or null (nothing there, or something else in front of it)
    pick(x, y) {
      scene.updateMatrixWorld(true); camera.updateMatrixWorld();
      const ray = new THREE.Raycaster(); ray.setFromCamera(new THREE.Vector2(x / W * 2 - 1, 1 - y / H * 2), camera);
      const shown = (o) => { for (let e = o; e; e = e.parent) if (!e.visible) return false; return true; };
      const solid = (m) => { const ms = Array.isArray(m.material) ? m.material : [m.material];
        return ms.some((q) => q && q.visible !== false && q.colorWrite !== false && !(q.transparent && q.opacity < 0.5)); };
      const h = ray.intersectObjects(scene.children, true).find((i) => i.object.isMesh && shown(i.object) && solid(i.object));
      if (!h) return null;
      for (let e = h.object; e && e !== scene; e = e.parent) {
        let f; try { f = displayFace(e); } catch (err) { continue; }
        if (f.mesh !== h.object) return null;
        return {obj: e, name: e.name, at: f.layout(h.object.worldToLocal(h.point.clone()))};
      }
      return null;
    },
    // every pointer pressed now (UIKit.pointer with press) over this stage's canvas: [{id, name, at, on}] — the picture
    // under its hot spot and whether the hot spot is ON something there (ink or a control's colour within ~1 % of the
    // picture's width, against the picture's own ground), or {id, name: null} when no picture is under it
    clicks() {
      const rc = renderer.domElement.getBoundingClientRect(), out = [];
      document.querySelectorAll('[data-pointer][data-press]').forEach((el, id) => {
        for (let e = el; e && e.nodeType === 1; e = e.parentElement) { const c = getComputedStyle(e); if (c.display === 'none' || c.visibility === 'hidden' || parseFloat(c.opacity) < 0.05) return; }
        const pr = el.parentElement.getBoundingClientRect(), px = pr.left + +el.dataset.hotX, py = pr.top + +el.dataset.hotY;
        if (px < rc.left || px > rc.right || py < rc.top || py > rc.bottom) return;
        const hit = st.pick((px - rc.left) * W / rc.width, (py - rc.top) * H / rc.height);
        if (!hit) { out.push({id, name: null}); return; }
        out.push({id, name: hit.name, at: hit.at.map((v) => Math.round(v)), on: BOD.onSomething(displayFace(hit.obj), hit.at)});
      });
      return out;
    },
    // an object built outside the stage (Stage3D.emit's cards) joins the checks: contacts(), pictures()
    adopt(g) { if (!solids.includes(g)) solids.push(g); return g; },
    ready() { return Promise.all(pending); },
    // what is physically wrong in the current pose, as [{a, b, kind, share}]: 'penetrates' — points of a panel's face
    // or of a character's surface lie INSIDE a character's body (a card sunk into a head, a card swung through a Bot);
    // 'stacked' — two panels in one place and orientation (they flicker through each other); 'crosses' — any two bodies
    // in view, the floor and bodies the page builds itself included, cut through each other (share: the depth, metres);
    // 'inside' — one wholly inside another; 'covers' — a body that shows no picture (a character, a prop) in front of a
    // screen's words (share: the words' share hidden); 'label-on' — a word the page lays over the stage sits on such a
    // body (captions and data-overlap-ok are not judged). A body under another (st.mount, a character's own parts) is one
    // thing with it. Hidden objects, and any with userData.contactOk, are not judged. Exact bodies, not bounding boxes:
    // a card floating in front of a Bot is fine.
    contacts() {
      scene.updateMatrixWorld(true);
      const shown = (ob) => { for (let e = ob; e; e = e.parent) if (!e.visible) return false; return true; };
      // only what the camera sees: a film parks unused objects out of view (often all at one spot), which is not a contact
      camera.updateMatrixWorld(); const fr = new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
      const inView = (ob) => { const c = new THREE.Vector3().setFromMatrixPosition(ob.matrixWorld), sz = ob.userData.size;
        const sc = new THREE.Vector3().setFromMatrixScale(ob.matrixWorld), r = 0.5 * Math.hypot(sz[0], sz[1]) * Math.max(sc.x, sc.y, sc.z);
        return fr.intersectsSphere(new THREE.Sphere(c, r)); };
      const live = solids.filter((ob) => shown(ob) && !ob.userData.contactOk && ob.userData.size && (ob.userData.kind !== 'character' || ob.userData.mesh) && inView(ob));
      const V = new THREE.Vector3(), pts = new Map();
      const points = (ob) => { if (pts.has(ob)) return pts.get(ob); const out = [];
        if (ob.userData.kind === 'panel') { const [w, h] = ob.userData.size;
          for (let i = 0; i <= 6; i++) for (let j = 0; j <= 6; j++) out.push(new THREE.Vector3((i / 6 - 0.5) * w * 0.96, (j / 6 - 0.5) * h * 0.96, 0).applyMatrix4(ob.matrixWorld)); }
        // a kit laptop: a grid through the middle of its base, so a character standing on it is fine and one sunk into it is not
        else if (ob.userData.kind === 'laptop') { const [w, d] = ob.userData.size, y = ob.userData.baseTop / 2;
          for (let i = 0; i <= 16; i++) for (let j = 0; j <= 16; j++) out.push(new THREE.Vector3((i / 16 - 0.5) * w * 0.96, y, (j / 16 - 0.5) * d * 0.96).applyMatrix4(ob.matrixWorld)); }
        else { const m = ob.userData.mesh, pa = m.geometry.attributes.position, step = Math.max(1, Math.floor(pa.count / 400));
          for (let i = 0; i < pa.count; i += step) out.push(new THREE.Vector3().fromBufferAttribute(pa, i).multiplyScalar(0.97).applyMatrix4(m.matrixWorld)); }
        pts.set(ob, out); return out; };
      const res = [];
      for (let i = 0; i < live.length; i++) for (let j = 0; j < live.length; j++) { if (i === j) continue;
        const A = live[i], B = live[j];
        if (B.userData.kind === 'character' && (A.userData.kind !== 'character' || i < j)) {
          const m = B.userData.mesh, inv = m.matrixWorld.clone().invert(); let n = 0; const P = points(A);
          for (const q of P) { V.copy(q).applyMatrix4(inv); if (m.userData.inside(V.x, V.y, V.z)) n++; }
          if (n >= 2) res.push({a: A.name, b: B.name, kind: 'penetrates', share: +(n / P.length).toFixed(3)});
        } else if (A.userData.kind === 'panel' && B.userData.kind === 'panel' && i < j) {
          const pa = new THREE.Vector3().setFromMatrixPosition(A.matrixWorld), pb = new THREE.Vector3().setFromMatrixPosition(B.matrixWorld);
          const na = new THREE.Vector3(0, 0, 1).transformDirection(A.matrixWorld), nb = new THREE.Vector3(0, 0, 1).transformDirection(B.matrixWorld);
          // same plane (parallel, no gap between them along the normal) and their faces overlap: the two fight for
          // the same pixels and flicker (three cards parked at one end point)
          if (Math.abs(na.dot(nb)) > 0.995 && Math.abs(new THREE.Vector3().subVectors(pb, pa).dot(na)) < 0.02) {
            const sa = new THREE.Vector3().setFromMatrixScale(A.matrixWorld), sb = new THREE.Vector3().setFromMatrixScale(B.matrixWorld);
            const [wa, ha] = A.userData.size.map((v, k) => v * (k ? sa.y : sa.x)), [wb, hb] = B.userData.size.map((v, k) => v * (k ? sb.y : sb.x));
            const loc = pb.clone().applyMatrix4(A.matrixWorld.clone().invert()).multiply(sa);
            const ov = Math.max(0, (wa + wb) / 2 - Math.abs(loc.x)) * Math.max(0, (ha + hb) / 2 - Math.abs(loc.y)) / Math.min(wa * ha, wb * hb);
            if (ov > 0.1) res.push({a: A.name, b: B.name, kind: 'stacked', share: +Math.min(1, ov).toFixed(3)});
          }
        } }
      // one fault, one report: a pair already in contact is not also crossing, nor covering (a card sunk half into a body
      // also hides its own words behind that body)
      const bod = BOD.bodies(scene, solids, fr), pair = (c) => [c.a, c.b].sort().join('|'), told = new Set(res.map(pair));
      for (const c of BOD.crossings(bod)) if (!told.has(pair(c))) { res.push(c); told.add(pair(c)); }
      for (const c of BOD.covers(bod, displayFace, camera, W, H)) if (!told.has(pair(c))) res.push(c);
      // the page's own words over the stage (data-stage-label: not the captions), in frame px
      const rc = renderer.domElement.getBoundingClientRect(), labels = [];
      if (rc.width > 0) for (const el of document.querySelectorAll('body *')) {
        if (/^(SCRIPT|STYLE|CANVAS)$/.test(el.tagName) || el.closest('[data-caption],[data-overlap-ok]')) continue;
        let txt = ''; for (const n of el.childNodes) if (n.nodeType === 3) txt += n.textContent; txt = txt.trim(); if (!txt) continue;
        const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none') continue;
        let vis = true; for (let e = el; e && e.nodeType === 1; e = e.parentElement) { const c = getComputedStyle(e); if (c.display === 'none' || parseFloat(c.opacity) < 0.05) { vis = false; break; } }
        // the words' own box (the text nodes), not the element's padding
        const rg = document.createRange(); rg.selectNodeContents(el); const r = rg.getBoundingClientRect();
        if (!vis || r.width < 2 || r.right < rc.left || r.left > rc.right || r.bottom < rc.top || r.top > rc.bottom) continue;
        const kx = W / rc.width, ky = H / rc.height;
        labels.push({text: txt.slice(0, 40), x0: (r.left - rc.left) * kx, y0: (r.top - rc.top) * ky, x1: (r.right - rc.left) * kx, y1: (r.bottom - rc.top) * ky}); }
      res.push(...BOD.labelsOn(bod, displayFace, camera, W, H, labels, scene));
      // a picture with transparent (rounded) corners on a face, and an opaque mesh beside it in the same object that fills
      // those corners: the square backing shows past the rounded face as grey corners (hand-built cards; st.card avoids it)
      // the corner's clear run along the diagonal, in the picture's own pixels (0 = a square corner): the test point is
      // the middle of that run, where the picture is surely see-through. A fixed 1 % inset landed INSIDE the picture on a
      // wide card with a small radius and flagged good cards (a 1000 x 170 terminal with 16 px corners).
      const cornerless = new Map();
      const roundCorners = (im) => { if (cornerless.has(im)) return cornerless.get(im); let v = 0;
        try { const iw = im.width, ih = im.height, n = Math.max(1, Math.floor(Math.min(iw, ih) / 2));
          const c = document.createElement('canvas'); c.width = n; c.height = n; const g = c.getContext('2d', {willReadFrequently: true});
          g.drawImage(im, 0, 0, n, n, 0, 0, n, n); const d = g.getImageData(0, 0, n, n).data; let k = 0; while (k < n && d[(k * n + k) * 4 + 3] < 128) k++;
          // and opaque in its middle: a card, not a see-through pattern (a speaker grille's holes on a clear sheet)
          const m = document.createElement('canvas'); m.width = 4; m.height = 4; const gm = m.getContext('2d'); gm.drawImage(im, 0, 0, 4, 4);
          v = k > 0 && k < n && gm.getImageData(1, 1, 2, 2).data.every((x, i) => i % 4 !== 3 || x > 200) ? k / iw : 0; } catch (e) { v = 0; }
        cornerless.set(im, v); return v; };
      scene.traverseVisible((M) => {
        const im = M.material && M.material.map && M.material.map.image; const run = im && M.parent && shown(M) ? roundCorners(im) : 0; if (!run) return;
        for (let e = M; e; e = e.parent) if (e.userData && e.userData.contactOk) return;
        // the picture fills the face, so its pixels are square on it: the run in face units is the same along x and y
        M.geometry.computeBoundingBox(); const bb = M.geometry.boundingBox, size = bb.max.x - bb.min.x, inset = run / 2 * size;
        const corner = new THREE.Vector3(bb.min.x + inset, bb.max.y - inset, (bb.min.z + bb.max.z) / 2).applyMatrix4(M.matrixWorld);
        const nrm = new THREE.Vector3(0, 0, 1).transformDirection(M.matrixWorld), sc = new THREE.Vector3().setFromMatrixScale(M.matrixWorld).x;
        // a ray from in front of the face's corner, straight through it: does an opaque neighbour sit right behind it?
        const ray = new THREE.Raycaster(corner.clone().addScaledVector(nrm, size * sc), nrm.clone().negate(), 0, size * sc + Math.max(0.02, 0.05 * size * sc));
        for (const N of M.parent.children) {
          if (N === M || !N.isMesh || !N.visible || (N.material && (N.material.transparent || N.material.colorWrite === false))) continue;
          if (ray.intersectObject(N, false).length) {
            const nm = (o) => o.name || (o.parent && o.parent.name) || 'mesh';
            res.push({a: nm(M), b: nm(N), kind: 'corners', share: 1}); break; }
        }
      });
      return res;
    },
    // LENS AND FINISH, opt in (finish.js): bloom from what emits past white (a lit display, a lamp), which never lands
    // on a face that carries a texture (a screenshot, a device display, a card, a drawn window's text: they stay
    // exactly as they were), light shafts from one strong light (`at`, its point in the scene), and one colour grade
    // on the picture (lift / gamma / gain, saturation).
    //   st.finish({bloom: {strength: 0.6, threshold: 1, knee: 0.5, radius: 0.5},
    //              rays: {at: [x, y, z], strength: 0.5, decay: 0.965, length: 0.75, radius: 0.3},
    //              grade: {lift: [0.01, 0.0, -0.01], gamma: 1, gain: [1.02, 1, 0.97], saturation: 0.95}})
    // Call it once, or again from seek(t) to change it per shot (pure function of t); st.finish(null) turns it off.
    // st.finish({dof: {lens: 0.03, max: 12}}): depth of field that never blurs a readable face (finish.js); focus is
    // render()'s `focus`. It supersedes create({dof}), whose few taps ghost words (kept as it was for old films).
    finish(f) {
      if (f != null && bokeh && f.dof) throw new Error('Stage3D.finish: dof here and create({dof}) together; drop create({dof})');
      if (f != null && !fin) fin = makeFinish(renderer, scene, camera, W, H, PR, DITHER, DSEED);
      if (fin) fin.set(f);
      return st;
    },
    // MOTION BLUR, opt in (blur.js): a shutter over sub-frames in linear light, as many as the fastest thing on screen
    // needs (none when nothing moves fast); pictures and text that move slower than a whip stay sharp.
    //   st.motion({shutter: 180, fps: 30, max: 31});  window.seek = (t) => st.shoot(t, pose);
    // pose(t) sets every moving thing for time t (any t: the shutter samples between frames) and returns render()'s
    // camera {pos, look, fov, focus}. st.motion(null) turns it off; st.shoot is then st.render(pose(t)). st.motion() reads
    // the last frame: {subframes, fastest (px a frame at 1080p, what is not held), held: [names held sharp]}.
    motion(m) {
      if (m === undefined) { const L = mo && mo.on && mo.last; if (!L) return null;
        return {subframes: L.N, fastest: Math.max(0, ...L.objs.filter((x) => !x.held).map((x) => +x.speed.toFixed(1))), held: L.objs.filter((x) => x.held).map((x) => x.O.name)}; }
      if (m != null && (acc || bokeh || spark)) throw new Error('Stage3D.motion: not with ' + (acc ? 'passes' : bokeh ? 'create({dof}) (use st.finish({dof}))' : 'a splat'));
      if (m != null && !mo) mo = makeMotion(renderer, scene, camera, W, H);
      if (mo) mo.set(m);
      return st;
    },
    shoot(t, pose) {
      if (!mo || !mo.on) return st.render(pose(t));
      keepR169Blending(scene); fitInstanceBounds(scene); checkLights(scene, areas);
      mo.shoot(t, pose, aim, draw, (src, target) => {
        if (!fin) fin = makeFinish(renderer, scene, camera, W, H, PR, DITHER, DSEED);
        fin.run(src, true, target); });
    },
    // the real pictures on screen in the last frame and how blurred each is (for blur_qa): [{el, blur, speed, ok}],
    // blur in px of a 1080p frame (motion streak or depth of field), speed in px a frame (null without st.shoot)
    blurs() {
      const k = 1080 / H, out = [], last = mo && mo.on ? mo.last : null, v = new THREE.Vector3(), D = fin && fin.dof;
      const fpx = (H / 2) / Math.tan(camera.fov * Math.PI / 360), ray = new THREE.Raycaster();
      camera.updateMatrixWorld(); scene.updateMatrixWorld();
      const shown = (o) => { for (let e = o; e; e = e.parent) if (!e.visible) return false; return true; };
      // hidden behind something opaque (a set built far off, behind this one's wall) is not seen
      const hidden = (w) => { ray.set(camera.position, w.clone().sub(camera.position).normalize()); ray.far = w.distanceTo(camera.position) * 0.98;
        return ray.intersectObjects(scene.children, true).some((h) => h.object.isMesh && shown(h.object) && !h.object.material.transparent); };
      for (const O of scene.children) {
        if (!O.visible) continue;
        // each picture face that shows, at its OWN depth (a group's box can sit far from the face it holds), over the
        // part of it in the frame
        let blur = -1, ok = null;
        O.traverse((e) => { if (ok == null && typeof e.userData.blurOk === 'string') ok = e.userData.blurOk; });
        O.traverseVisible((m) => {
          if (!m.isMesh) return; const ms = Array.isArray(m.material) ? m.material : [m.material];
          if (!ms.some((x) => x && x.map && (x.toneMapped === false || O.userData.kind === 'panel'))) return;
          // a 5x5 grid over the face; the median blur of the points that are in the frame (what the viewer sees of it)
          if (!m.geometry.boundingBox) m.geometry.computeBoundingBox();
          const bb = m.geometry.boundingBox, bs = [];
          for (let i = 0; i < 25; i++) {
            const w = v.set(bb.min.x + (bb.max.x - bb.min.x) * (i % 5) / 4, bb.min.y + (bb.max.y - bb.min.y) * Math.floor(i / 5) / 4,
              (bb.min.z + bb.max.z) / 2).applyMatrix4(m.matrixWorld), z = -w.clone().applyMatrix4(camera.matrixWorldInverse).z, q = w.clone().project(camera);
            if (z <= camera.near || Math.abs(q.x) > 1 || Math.abs(q.y) > 1 || hidden(w)) continue;
            let b = 0;
            if (D && ok && ok.trim() && z > fin.focus) b = Math.min(D.max, D.lens * fpx * (1 / fin.focus - 1 / z)) * k;
            if (bokeh) { const u = bokeh.uniforms; b = Math.min(u.maxblur.value, Math.abs(u.focus.value - z) * u.aperture.value) * W * k; }
            bs.push(b); }
          if (bs.length) blur = Math.max(blur, bs.sort((x, y) => x - y)[bs.length >> 1]); });
        if (blur < 0) continue;
        const r = last && last.objs.find((x) => x.O === O);
        if (r && last.N > 1) blur = Math.max(blur, r.speed * last.frac * r.f);
        out.push({el: 'stage:' + (O.name || 'picture'), blur: +blur.toFixed(2), speed: r ? +r.speed.toFixed(1) : null, ok});
      }
      return out;
    },
    // a 3D SCAN of a real place or object (a Gaussian splat: .spz, .ply, .splat, .ksplat, .sog) through Spark; load
    // assets/html/stage3d_splat.js after stage3d.js. Placed like glb() (x, y, z, rotX/Y/Z, scale); depth-sorted with the
    // meshes. A scan's own colours are a photograph's: create the stage with toneMapping: 'neutral' (ACES greys them).
    // With a splat on the stage render() returns a promise (the sort for this camera, then the frame): return it from
    // seek, `window.seek = (t) => st.render({...})`. Resolves to the SplatMesh.
    splat(url, s) {
      s = s || {};
      const S = typeof window !== 'undefined' && window.Stage3DSplat;
      if (!S) throw new Error('Stage3D.splat: load stage3d_splat.js after stage3d.js (the splat add-on)');
      if (!spark) {
        // sorted on request, for exactly the camera of the frame (render() awaits it); no level of detail, which
        // streams by time and would make a frame depend on the frames before it
        spark = new S.SparkRenderer({renderer, autoUpdate: false, preUpdate: false, enableLod: false, minSortIntervalMs: 0});
        scene.add(spark);
      }
      const m = new S.SplatMesh({url});
      m.name = s.name || baseName(url, 'splat'); m.userData.kind = 'splat';
      m.position.set(s.x || 0, s.y || 0, s.z || 0); m.rotation.set(s.rotX || 0, s.rotY || 0, s.rotZ || 0);
      if (s.scale) m.scale.setScalar(s.scale);
      scene.add(m);
      const p = m.initialized.then(() => { if (!m.packedSplats || !m.packedSplats.numSplats) throw new Error('stage3d.splat: ' + url + ' has no splats'); return m; },
        (e) => { throw new Error('stage3d.splat: cannot load ' + url + ' (' + (e && e.message || e) + ')'); });
      pending.push(p); return p;
    },
    // one frame: camera position, where it looks, its fov, the focus distance for depth of field, and `up` (the
    // camera's up, [0, 1, 0] unless given; a pose that looks straight down needs one: frameRegion gives it)
    render(c) {
      c = c || {};
      aim(c);
      if (DITHER) ditherSeed();
      if (c.lens && !acc) throw new Error('Stage3D.render: lens (depth of field by the lens) needs Stage3D.create({passes: 32 or more})');
      keepR169Blending(scene); fitInstanceBounds(scene); checkLights(scene, areas);
      if (!spark) return draw(c);
      camera.updateMatrixWorld();
      return spark.update({scene, camera}).then(() => draw(c));
    },
  };
  // the camera as a pose sets it (render, toScreen). An `up` holds for that pose only: the next pose without one gets
  // the world's up back, so no frame inherits the frame before it (a page that sets camera.up itself keeps its own)
  let ownUp = false;
  const aim = (c) => {
    if (c.up) { camera.up.set(...c.up); ownUp = true; } else if (ownUp) { camera.up.set(0, 1, 0); ownUp = false; }
    if (c.pos) camera.position.set(...c.pos);
    camera.lookAt(...(c.look || [0, 2, 0]));
    if (c.fov) { camera.fov = c.fov; camera.updateProjectionMatrix(); }
  };
  // the face a device or panel shows its picture on: its mesh, the layout size, and layout px -> mesh-local point
  const displayFace = (obj) => {
    let mesh = obj && obj.userData && obj.userData.displayMesh;
    // a panel or card (not a group that holds several): its face is the child that carries the picture
    if (!mesh && obj && obj.userData && obj.userData.kind === 'panel') mesh = obj.children.find((m) => m.isMesh && m.material && m.material.map && m.material.map.image);
    if (!mesh) throw new Error('st.screenPoint: ' + (obj && obj.name || obj) + ' has no display (a device, panel or card, after await st.ready())');
    const cv = mesh.material.map.image, src = cv.__src || cv;
    const size = SCR.layoutSize(src) || obj.userData.layout || [src.naturalWidth || src.width, src.naturalHeight || src.height];
    // a picture letterboxed into the display (fit: 'contain') sits centred at its own aspect
    const k = Math.min(cv.width / src.width, cv.height / src.height), dw = src.width * k / cv.width, dh = src.height * k / cv.height;
    if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
    const bb = mesh.geometry.boundingBox, fw = bb.max.x - bb.min.x, fh = bb.max.y - bb.min.y;
    const local = (x, y) => new THREE.Vector3(bb.min.x + ((1 - dw) / 2 + x / size[0] * dw) * fw, bb.max.y - ((1 - dh) / 2 + y / size[1] * dh) * fh, bb.max.z);
    // and back: a point on the face (mesh-local) -> its layout px
    const layout = (p) => [((p.x - bb.min.x) / fw - (1 - dw) / 2) / dw * size[0], ((bb.max.y - p.y) / fh - (1 - dh) / 2) / dh * size[1]];
    return {mesh, size: [size[0], size[1]], local, layout};
  };
  // the probe: the room, lit, over the HDRI, captured from probe.at; everything else hidden meanwhile
  const PROBE_PX = 128;
  // the SH9 projection of a cube render target (three's LightProbeGenerator, synchronous: a frame waits for nothing)
  // With `cells` it also sums the light into cells of 4 x 4 texels: luminance x solid angle (E), radiance x solid angle
  // (rgb) and the E-weighted direction (dir), which envCut divides among the passes.
  const shOf = (rt, sh, cells) => {
    const n = rt.width, buf = new Uint16Array(n * n * 4), basis = new Array(9), dir = new THREE.Vector3();
    const flip = renderer.coordinateSystem === THREE.WebGLCoordinateSystem ? -1 : 1, px = 2 / n, c = sh.coefficients;
    let total = 0;
    const cn = n >> 2, N = 6 * cn * cn;
    if (cells) {
      if (cells.n !== N) Object.assign(cells, {n: N, E: new Float64Array(N), rgb: new Float64Array(3 * N), dir: new Float64Array(3 * N)});
      cells.E.fill(0); cells.rgb.fill(0); cells.dir.fill(0);
    }
    for (const v of c) v.set(0, 0, 0);
    for (let face = 0; face < 6; face++) {
      renderer.readRenderTargetPixels(rt, 0, 0, n, n, buf, face);
      for (let i = 0; i < n * n; i++) {
        const col = (1 - (i % n + 0.5) * px) * flip, row = 1 - (Math.floor(i / n) + 0.5) * px;
        if (face === 0) dir.set(-flip, row, col * flip); else if (face === 1) dir.set(flip, row, -col * flip);
        else if (face === 2) dir.set(col, 1, -row); else if (face === 3) dir.set(col, -1, row);
        else if (face === 4) dir.set(col, row, 1); else dir.set(-col, row, -1);
        const l2 = dir.lengthSq(), w = 4 / (Math.sqrt(l2) * l2);
        total += w; THREE.SphericalHarmonics3.getBasisAt(dir.normalize(), basis);
        const r = THREE.DataUtils.fromHalfFloat(buf[4 * i]) * w, g = THREE.DataUtils.fromHalfFloat(buf[4 * i + 1]) * w, b = THREE.DataUtils.fromHalfFloat(buf[4 * i + 2]) * w;
        for (let j = 0; j < 9; j++) { c[j].x += basis[j] * r; c[j].y += basis[j] * g; c[j].z += basis[j] * b; }
        if (cells) {
          const q = face * cn * cn + (Math.floor(i / n) >> 2) * cn + ((i % n) >> 2), y = Math.max(0, 0.2126 * r + 0.7152 * g + 0.0722 * b);
          cells.E[q] += y; cells.rgb[3 * q] += r; cells.rgb[3 * q + 1] += g; cells.rgb[3 * q + 2] += b;
          cells.dir[3 * q] += y * dir.x; cells.dir[3 * q + 1] += y * dir.y; cells.dir[3 * q + 2] += y * dir.z;
        }
      }
    }
    for (const v of c) v.multiplyScalar(4 * Math.PI / total);
    if (cells) { const k = 4 * Math.PI / total; for (const a of [cells.E, cells.rgb]) for (let q = 0; q < a.length; q++) a[q] *= k; }
  };
  // THE ENVIRONMENT DIVIDED AMONG THE PASSES (median cut, Debevec 2005, per hemisphere): three quarters of the passes
  // over the sky above, a quarter over what is below (the ground a probe sees is often most of its light, but lights
  // only what faces down, mostly props whose atlas holds their occlusion), each hemisphere's cells split again and again at the median of their light along their widest axis into one
  // region per pass. A pass takes one cell of its region (in proportion to its light): every region is sampled once
  // per frame, so the light is shared out exactly and only where it hides varies — where a 1D draw over all texels left
  // daylight_side's few sky samples clumped and its shadows half as bright as the average they converge to.
  const envCut = (cells, K) => {
    const up = [], dn = [];
    for (let q = 0; q < cells.n; q++) if (cells.E[q] > 0) (cells.dir[3 * q + 1] > 0 ? up : dn).push(q);
    const sum = (a) => a.reduce((t, q) => t + cells.E[q], 0), Eu = sum(up), Ed = sum(dn);
    const ku = !Ed ? K : !Eu ? 0 : Math.ceil(3 * K / 4), regions = [];
    for (const [cs, n] of [[up, ku], [dn, K - ku]]) {
      if (!n) continue;
      const rs = [{cs, E: sum(cs)}];
      while (rs.length < n) {
        let m = 0; for (let i = 1; i < rs.length; i++) if (rs[i].E > rs[m].E && rs[i].cs.length > 1) m = i;
        const R = rs[m];
        if (R.cs.length < 2) break;
        let ax = 0, wide = -1;
        for (let a = 0; a < 3; a++) {
          let lo = Infinity, hi = -Infinity;
          for (const q of R.cs) { const v = cells.dir[3 * q + a] / cells.E[q]; if (v < lo) lo = v; if (v > hi) hi = v; }
          if (hi - lo > wide) { wide = hi - lo; ax = a; }
        }
        const sorted = R.cs.slice().sort((p, q) => cells.dir[3 * p + ax] / cells.E[p] - cells.dir[3 * q + ax] / cells.E[q]);
        let acc = 0, cut = 1;
        for (; cut < sorted.length - 1; cut++) { acc += cells.E[sorted[cut - 1]]; if (acc >= R.E / 2) break; }
        const a = sorted.slice(0, cut), b = sorted.slice(cut);
        rs.splice(m, 1, {cs: a, E: sum(a)}, {cs: b, E: sum(b)});
      }
      regions.push(...rs);
    }
    return regions;
  };
  const capture = () => {
    if (!probeGen) {
      probeGen = new THREE.PMREMGenerator(renderer);
      const cube = new THREE.WebGLCubeRenderTarget(PROBE_PX, {type: THREE.HalfFloatType});
      probe.cam = new THREE.CubeCamera(0.01, 1000, cube); probe.lp = new THREE.LightProbe(); scene.add(probe.lp);
      if (acc && K >= 32 && renderer.shadowMap.enabled) {
        // the environment-occlusion light (envPass): dark but in its passes, its map drawn by envPass alone
        const D = new THREE.DirectionalLight(0x000000, 1);
        D.castShadow = true; D.shadow.intensity = ENV_MARK; D.shadow.autoUpdate = false;
        D.shadow.mapSize.set(2048, 2048); D.shadow.radius = 2; D.userData.stageEnv = true;
        scene.add(D, D.target); probe.env = {D, cells: {}};
      }
    }
    probe.cam.position.copy(probe.at); probe.cam.updateMatrixWorld();
    for (const o of probe.room) if (o.parent !== scene) throw new Error('Stage3D.probe: each room object must stand in the scene itself (what glb() resolves to, a mesh added to st.scene), not inside a group: ' + (o.name || o.type));
    const au = renderer.shadowMap.autoUpdate;
    renderer.shadowMap.autoUpdate = false; renderer.shadowMap.needsUpdate = true;   // once: the lights stand still
    const hidden = [];
    for (const o of scene.children) {
      if (o.isLight || o === probe.cam || !o.visible || probe.room.includes(o)) continue;
      o.visible = false; hidden.push(o);
    }
    const bg = [scene.background, scene.backgroundIntensity, scene.backgroundBlurriness, scene.backgroundRotation.clone()];
    scene.background = world.tex; scene.backgroundIntensity = world.intensity; scene.backgroundBlurriness = 0;
    scene.backgroundRotation.set(0, world.rotation, 0);
    // bounce 1: the room lit by the lights and the HDRI; bounce k: lit by capture k - 1 (light between sweep and floor)
    scene.environment = world.env; scene.environmentIntensity = world.intensity; scene.environmentRotation.set(0, world.rotation, 0);
    probe.lp.intensity = 0;
    for (let k = 0; k < probe.bounces; k++) {
      probe.cam.update(renderer, scene);
      const old = probeRT;
      probeRT = probeGen.fromCubemap(probe.cam.renderTarget.texture);
      if (old) old.dispose();
      shOf(probe.cam.renderTarget, probe.lp.sh, k === probe.bounces - 1 && probe.env ? probe.env.cells : null); probe.lp.intensity = 1;
      // the capture is in world space at its true radiance
      scene.environment = probeRT.texture; scene.environmentIntensity = 1; scene.environmentRotation.set(0, 0, 0);
    }
    // the reflection-only cards: once more with them in view, into the reflection alone (the SH above is without them)
    const reflect = probe.reflect || [];
    if (reflect.length) {
      for (const r of reflect) r.visible = true;
      probe.cam.update(renderer, scene);
      for (const r of reflect) r.visible = false;
      const old = probeRT;
      probeRT = probeGen.fromCubemap(probe.cam.renderTarget.texture); old.dispose();
      scene.environment = probeRT.texture;
    }
    for (const o of hidden) o.visible = true;
    // each mirror's own reflection: the whole stage but itself, lit by the probe, from its centre, the shadow maps
    // drawn first (a 1 px frame) with every other caster in place, so the floor it mirrors carries the props' shadows.
    // Its own shadow stays out: seen from its centre, the shadow just under a chrome ball filled its lower half with a
    // hard dark disc (Cycles, seeing it from the surface, shows a thin crescent)
    if (probe.mirrors.length) {
      if (!probe.mcam) {
        probe.mcam = new THREE.CubeCamera(0.001, 1000, new THREE.WebGLCubeRenderTarget(PROBE_PX, {type: THREE.HalfFloatType}));
        probe.px = new THREE.WebGLRenderTarget(1, 1, {type: THREE.HalfFloatType}); probe.mrt = new Map();
      }
      const rt0 = renderer.getRenderTarget(), box = new THREE.Box3();
      for (const m of probe.mirrors) {
        box.setFromObject(m).getCenter(probe.mcam.position); probe.mcam.updateMatrixWorld();
        m.visible = false; renderer.shadowMap.needsUpdate = true;
        renderer.setRenderTarget(probe.px); renderer.render(scene, probe.cam.children[0]); renderer.setRenderTarget(rt0);
        for (const r of reflect) r.visible = true;
        probe.mcam.update(renderer, scene); m.visible = true;
        for (const r of reflect) r.visible = false;
        const old = probe.mrt.get(m), rt = probeGen.fromCubemap(probe.mcam.renderTarget.texture);
        probe.mrt.set(m, rt); if (old) old.dispose();
        m.traverse((x) => {
          if (!x.isMesh) return;
          // its own copy of the material: a material shared with other parts would show this part's reflection there
          if (!x.userData.stageMirror) { x.material = x.material.clone(); x.userData.stageMirror = true; }
          x.material.envMap = rt.texture; x.material.envMapIntensity = 1;
        });
      }
    }
    renderer.shadowMap.autoUpdate = au;
    [scene.background, scene.backgroundIntensity, scene.backgroundBlurriness] = bg; scene.backgroundRotation.copy(bg[3]);
  };
  // THE ENVIRONMENT, OCCLUDED (passes and a probe). The probe's SH irradiance lights every diffuse surface as if nothing
  // stood between it and the room: on the kit bench under daylight_side the props' shadows on the floor read L* ~50 where
  // Cycles has 31-35, and nothing darkened where things meet the floor. Each pass now also subtracts, where a prop
  // hides it, the light from ONE direction of the captured environment: a direction drawn in proportion to its
  // luminance (Halton, so the passes cover the environment evenly), its radiance over that probability as a directional
  // light shadowed by the props (the room is the light, so it casts nothing here), added to the diffuse light as
  // (shadow - 1) x that light: zero where nothing hides it, so an open surface keeps the exact SH light with no noise
  // and the passes average to the occluded environment. Specular stays the probe's (PMREM, mirrors). A model with a
  // baked atlas keeps the atlas for its own diffuse occlusion (the atlas already holds the props exported with it).
  let envFit = null;
  // the glass materials whose transmission a pass holds at 0 (see draw), given back before any glass is drawn
  const held = [], giveBack = () => { for (const [m, v] of held) m._transmission = v; held.length = 0; };
  const envFrame = () => {
    const E = probe && probe.env;
    if (!E || !E.cells.n) return (envFit = null);
    const regions = envCut(E.cells, K);
    if (!regions.length) return (envFit = null);
    const box = new THREE.Box3(), b = new THREE.Box3(), cast = [];
    for (const o of scene.children) {
      if (o.isLight || !o.visible || probe.room.includes(o)) continue;
      let any = false; o.traverse((x) => { if (x.isMesh && x.castShadow) any = true; });
      if (any) box.union(b.setFromObject(o));
    }
    if (box.isEmpty()) return (envFit = null);
    const sph = box.getBoundingSphere(new THREE.Sphere()), r = sph.radius, sc = E.D.shadow.camera, t = 2 * r / E.D.shadow.mapSize.x;
    sc.left = sc.bottom = -r; sc.right = sc.top = r; sc.near = 0.5 * r; sc.far = 32 * r; sc.updateProjectionMatrix();
    E.D.shadow.normalBias = 1.5 * t; E.D.shadow.bias = -t / (sc.far - sc.near);      // fitShadow's texel rule, linear depth
    // the room is the light here and glass lets it through (as an opaque caster it put a dark crescent under the bench's
    // glass ball where Cycles has a bright one): neither casts in this light
    const room = []; for (const o of probe.room) o.traverse((x) => { if (x.isMesh && x.castShadow) room.push(x); });
    scene.traverse((x) => { if (x.isMesh && x.castShadow && [].concat(x.material).some((m) => m.transmission > 0) && !room.includes(x)) room.push(x); });
    const others = []; scene.traverse((x) => { if (x.isLight && x.castShadow && x !== E.D && x.shadow.autoUpdate) others.push(x); });
    if (!E.px) {
      // its map is drawn by a 1 px frame through a camera that sees nothing (three draws shadow maps only inside a
      // render; nothing in view, so no object is shaded and the glass's full-size buffer is not drawn)
      E.px = new THREE.WebGLRenderTarget(1, 1); E.cam = new THREE.OrthographicCamera(-1e-6, 1e-6, 1e-6, -1e-6, 1, 1 + 1e-6);
      E.cam.position.set(0, -1e6, 0); E.cam.updateMatrixWorld();
    }
    E.cam.layers.mask = camera.layers.mask;
    envFit = {E, c: sph.center, r, room, others, regions};
  };
  const envPass = (k) => {
    const {E, c, r, room, others, regions} = envFit, d = E.cells;
    if (k > regions.length) { E.D.color.setRGB(0, 0, 0); return; }
    // the k-th pass takes the regions with a golden-ratio stride (any first few passes, as the glass buffer's are, see
    // the whole environment, not neighbouring regions), one cell of it drawn in proportion to its light; its light over
    // that probability, x K (a pass weighs 1/K)
    const n = regions.length; let g = Math.round(0.618 * n) || 1;
    const gcd = (x, y) => (y ? gcd(y, x % y) : x);
    while (gcd(g, n) !== 1) g++;
    const R = regions[((k - 1) * g) % n], u = halton(k, 17) * R.E;
    let j = R.cs[R.cs.length - 1];
    for (let i = 0, t = 0; i < R.cs.length; i++) { t += d.E[R.cs[i]]; if (t >= u) { j = R.cs[i]; break; } }
    const w = K * R.E / d.E[j];
    E.D.color.setRGB(d.rgb[3 * j] * w, d.rgb[3 * j + 1] * w, d.rgb[3 * j + 2] * w);
    E.D.position.set(d.dir[3 * j], d.dir[3 * j + 1], d.dir[3 * j + 2]).normalize();
    E.D.shadow.camera.up.set(...(Math.abs(E.D.position.y) > 0.99 ? [1, 0, 0] : [0, 1, 0]));
    E.D.position.multiplyScalar(2 * r).add(c); E.D.target.position.copy(c);
    E.D.updateMatrixWorld(); E.D.target.updateMatrixWorld();
    for (const x of room) x.castShadow = false;
    for (const x of others) x.shadow.autoUpdate = false;
    E.D.shadow.needsUpdate = true;
    const rt = renderer.getRenderTarget(); renderer.setRenderTarget(E.px); renderer.render(scene, E.cam); renderer.setRenderTarget(rt);
    for (const x of room) x.castShadow = true;
    for (const x of others) x.shadow.autoUpdate = true;
  };
  const draw = (c) => {
      for (const a of areas) fitShadow(a.L);
      if (probe) capture();
      if (acc && probe) envFrame();
      if (fin) fin.focus = c.focus == null ? camera.position.distanceTo(new THREE.Vector3(...(c.look || [0, 2, 0]))) : c.focus;
      if (acc) {
        // K passes, averaged. Pass k (Halton, so any K covers the square, the pixel and the lens evenly): the area
        // lights at a point of their squares, the camera a sub-pixel off, and with `lens` (aperture radius, metres)
        // at a point of the lens still aimed at the focus plane — so what is at `focus` stays sharp.
        const base = camera.position.clone(), q = camera.quaternion.clone();
        const look = new THREE.Vector3(...(c.look || [0, 2, 0]));
        const fd = c.focus == null ? base.distanceTo(look) : c.focus;
        const fp = base.clone().addScaledVector(look.clone().sub(base).normalize(), fd);
        camera.updateMatrixWorld();
        const right = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0);
        const up = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 1);
        const clear = renderer.getClearColor(new THREE.Color()), clearA = renderer.getClearAlpha();
        renderer.setRenderTarget(acc.sum); renderer.setClearColor(0x000000, 0); renderer.clear();
        // THE BUFFER BEHIND THE GLASS, NOT EVERY PASS. three draws every opaque thing again into a full-size multisampled
        // buffer for the glass at every render (the kit bench: 8.0 s a frame with its glass ball, 3.2 s without): it is
        // drawn at every GLASS_EVERY-th pass only, the glass of the passes between refracting the last one (each glass
        // material's transmission held at 0 while three sorts the frame, so it finds no glass to draw that buffer for,
        // and given back as the glass is drawn). What is behind the glass is averaged over K / GLASS_EVERY passes, not K.
        const glass = [];
        scene.traverseVisible((x) => {
          if (x.isMesh) {
            for (const m of [].concat(x.material)) if (m.transmission > 0 && !glass.includes(m)) glass.push(m);
            if ([].concat(x.material).some((m) => m.transmission > 0) && !x.userData.stageGlass) {
              const f = x.onBeforeRender; x.userData.stageGlass = true;
              x.onBeforeRender = function (...v) { giveBack(); return f.apply(this, v); };
            }
          }
        });
        for (const m of glass) if (!('_transmission' in m)) throw new Error('Stage3D: three\'s transmission field moved; re-check the glass-buffer reuse');
        // the pass at slot s takes Halton index order[s]: the glass passes the first K / GLASS_EVERY indices (a Halton
        // prefix is spread evenly; every 8th index alone is not: base 2's leaves the area lights in an eighth of their
        // width), the others the rest. A sum does not care about order, so nothing but the glass sees the change.
        const order = [], R = Math.ceil(K / GLASS_EVERY);
        for (let sl = 0, lo = 1, hi = R + 1; sl < K; sl++) order.push(sl % GLASS_EVERY ? hi++ : lo++);
        for (let sl = 1; sl <= K; sl++) {
          const k = order[sl - 1], a = halton(k, 2) - 0.5, b = halton(k, 3) - 0.5;
          for (const r of areas) r.L.position.copy(r.pos).addScaledVector(r.u, a * r.w).addScaledVector(r.v, b * r.h);
          camera.setViewOffset(acc.RW, acc.RH, halton(k, 5) - 0.5, halton(k, 7) - 0.5, acc.RW, acc.RH);
          if (c.lens) {
            const rr = Math.sqrt(halton(k, 11)) * c.lens, th = 2 * Math.PI * halton(k, 13);
            camera.position.copy(base).addScaledVector(right, rr * Math.cos(th)).addScaledVector(up, rr * Math.sin(th));
            camera.lookAt(fp);
          }
          if (envFit) envPass(k);
          renderer.setRenderTarget(acc.one); renderer.setClearColor(clear, clearA); renderer.clear();
          if ((sl - 1) % GLASS_EVERY) for (const m of glass) { held.push([m, m._transmission]); m._transmission = 0; }
          renderer.render(scene, camera);
          giveBack();
          renderer.setRenderTarget(acc.sum);
          const ac = renderer.autoClear; renderer.autoClear = false; renderer.render(acc.qs, acc.qc); renderer.autoClear = ac;
        }
        for (const r of areas) r.L.position.copy(r.pos);
        if (envFit) envFit.E.D.color.setRGB(0, 0, 0);
        camera.clearViewOffset(); camera.position.copy(base); camera.quaternion.copy(q);
        if (!fin) fin = makeFinish(renderer, scene, camera, W, H, PR, DITHER, DSEED);
        // and one pass unjittered, the area lights at their centres, for the pictures' own pixels (finish.js, pin)
        const pin = fin.pins();
        if (pin) { renderer.setRenderTarget(acc.pin); renderer.setClearColor(clear, clearA); renderer.clear(); renderer.render(scene, camera); }
        renderer.setRenderTarget(null); renderer.setClearColor(clear, clearA);
        // the sum goes through the finish as the one-pass frame does (untoned): what the renderer does not tone-map
        // (toneMapped: false, a screenshot, a design-colour wall) stays itself; an OutputPass here tone-mapped every
        // pixel (a Look's #edf0f5 wall came out #c9cacb at 96 passes under AgX, 2026-12-17)
        fin.run(acc.sum.texture, true, null, pin ? acc.pin.texture : null);
      } else if (bokeh) {
        const look = new THREE.Vector3(...(c.look || [0, 2, 0]));
        bokeh.uniforms.focus.value = c.focus == null ? camera.position.distanceTo(look) : c.focus;
        if (c.aperture != null) bokeh.uniforms.aperture.value = c.aperture;
        // with a finish the composer stops before its output pass and hands the finish its frame in linear light
        const on = !!(fin && fin.on);
        dofOut.enabled = !on; composer.renderToScreen = !on;
        composer.render();
        if (on) fin.run(composer.readBuffer.texture, false);
      } else if ((fin && fin.on) || renderer.toneMapping === THREE.CustomToneMapping) {
        // Blender's AgX is a table only the output passes carry: the plain frame goes through the finish (at no
        // strength it only tone-maps, and keeps a display the renderer would not tone-map untoned)
        if (!fin) fin = makeFinish(renderer, scene, camera, W, H, PR, DITHER, DSEED);
        renderer.setRenderTarget(fin.hdr); renderer.clear(); renderer.render(scene, camera); renderer.setRenderTarget(null);
        fin.run(fin.hdr.texture, true);
      } else {
        renderer.render(scene, camera);
      }
  };
  stages.push(st);
  return st;
}

// A CAMERA PATH: keys [{t, pos, look, fov, up?, focus?, stop?}, ...] in time order -> path(t), a pure function of t
// giving {pos, look, fov, up, focus?} for render(). Between keys a cubic in time with Catmull-Rom velocities (the
// velocity runs on through each key; no corner), at rest at the first and last key and at a key with `stop: true`
// (it settles there and leaves again); held before the first key and after the last. `up` defaults to [0, 1, 0];
// focus is followed when every key has one. Keys spaced very unevenly may overshoot between them: add a key or a stop,
// or pass {monotone: true}: each channel (pos, look, fov, ...) then moves one way between two keys, never past a key and
// back (Fritsch-Carlson: a channel that turns at a key is at rest there in that channel; a velocity is capped at 3x the
// neighbouring slopes). Portal dives use it: a camera that dives past its region and pulls back reads as a rewind.
//   const path = st.cameraPath([{t: 0, pos: [3, 1.4, 4.6], look: [0.8, 0.6, 0], fov: 30},
//                               {t: 3.2, ...st.frameRegion(lp, {x: 600, y: 300, w: 300, h: 200}), stop: true}]);
//   window.seek = (t) => st.render(path(t));
function cameraPath(keys, o) {
  if (!Array.isArray(keys) || keys.length < 1) throw new Error('cameraPath: give at least one key {t, pos, look, fov}');
  keys.forEach((k, i) => {
    if (!(typeof k.t === 'number' && k.pos && k.look && k.fov)) throw new Error('cameraPath: key ' + i + ' needs t, pos, look and fov');
    if (i && !(k.t > keys[i - 1].t)) throw new Error('cameraPath: keys must be in time order (key ' + i + ' at ' + k.t + ' s)');
  });
  const focus = keys.every((k) => typeof k.focus === 'number');
  const vec = (k) => [...k.pos, ...k.look, k.fov, ...(k.up || [0, 1, 0]), focus ? k.focus : 0];
  const V = keys.map(vec), T = keys.map((k) => k.t), n = keys.length;
  const mono = !!(o && o.monotone);
  const vel = V.map((v, i) => (i === 0 || i === n - 1 || keys[i].stop ? v.map(() => 0)
    : v.map((_, j) => {
      const c = (V[i + 1][j] - V[i - 1][j]) / (T[i + 1] - T[i - 1]);
      if (!mono) return c;
      const d0 = (V[i][j] - V[i - 1][j]) / (T[i] - T[i - 1]), d1 = (V[i + 1][j] - V[i][j]) / (T[i + 1] - T[i]);
      return d0 * d1 <= 0 ? 0 : Math.sign(c) * Math.min(Math.abs(c), 3 * Math.min(Math.abs(d0), Math.abs(d1)));
    })));
  const out = (v) => { const u = new THREE.Vector3(v[7], v[8], v[9]).normalize(), r = {pos: v.slice(0, 3), look: v.slice(3, 6), fov: v[6], up: [u.x, u.y, u.z]};
    if (focus) r.focus = v[10]; return r; };
  return (t) => {
    if (t <= T[0]) return out(V[0]);
    if (t >= T[n - 1]) return out(V[n - 1]);
    let i = 0; while (t > T[i + 1]) i++;
    const h = T[i + 1] - T[i], s = (t - T[i]) / h, s2 = s * s, s3 = s2 * s;
    const h00 = 2 * s3 - 3 * s2 + 1, h10 = s3 - 2 * s2 + s, h01 = -2 * s3 + 3 * s2, h11 = s3 - s2;
    return out(V[i].map((a, j) => h00 * a + h10 * h * vel[i][j] + h01 * V[i + 1][j] + h11 * h * vel[i + 1][j]));
  };
}

// a seeded random generator (mulberry32, as accents.js): Stage3D.rng(seed) -> () => a number in [0, 1), the same
// sequence for the same seed in every page. A frame is a pure function of t: never Math.random.
function rng(seed) {
  if (!Number.isFinite(seed)) throw new Error('Stage3D.rng: give a number seed');
  let a = (seed >>> 0) || 1;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let r = Math.imul(a ^ (a >>> 15), 1 | a);
    r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r;
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
  };
}

// a character's hop over its own clock t01 in 0..1 (anticipation crouch, an arc, a landing squash, recovery) with its
// volume kept (sx * sx * sy == 1, x and z share sx). Apply to an inflate()'d group's `userData.body`:
//   const h = Stage3D.hop(u); body.position.y = h.y; body.scale.set(h.sx, h.sy, h.sx);
// Same curve as remotion/src/runtime/character.ts.
function hop(t01, o) {
  o = o || {}; const antic = o.antic == null ? 0.15 : o.antic, land = o.land == null ? 0.15 : o.land;
  const height = o.height == null ? 0.3 : o.height, squash = o.squash == null ? 0.25 : o.squash, stretch = o.stretch == null ? 0.1 : o.stretch;
  const t = clamp01(t01); if (t <= 0 || t >= 1) return {y: 0, sx: 1, sy: 1};
  let y = 0, sy = 1;
  if (t < antic) sy = 1 - squash * Math.sin(Math.PI * (t / antic));
  else if (t < 1 - land) { const u = (t - antic) / (1 - antic - land); y = height * Math.sin(Math.PI * u); sy = 1 + stretch * Math.abs(Math.sin(2 * Math.PI * u)); }
  else sy = 1 - squash * Math.sin(Math.PI * ((t - (1 - land)) / land));
  return {y, sx: 1 / Math.sqrt(sy), sy};
}

// a character's eyes (inflate() found 1-3 eye marks on its face): blink(group, 0..1) closes them like a lid (1 = shut);
// look(group, dx, dy) slides them across the face, -1..1 of the way to a side, staying on the surface. Both are pure
// functions of their arguments (call them every frame from seek(t)); a character without separate eyes is left as is.
function blink(group, amount) {
  for (const e of (group.userData.eyes || [])) e.lid.scale.y = 1 - 0.92 * clamp01(amount);
}
function look(group, dx, dy) {
  // the eyes move TOGETHER: the shift is the largest every eye can take and stay on the face (one eye stopping at the
  // rim while the other moves on bunched them together)
  const eyes = group.userData.eyes || [], ox = 0.16 * (dx || 0), oy = 0.12 * (dy || 0);
  let lo = 0, hi = 1;
  if (!eyes.every((e) => e.fits(e.x0 + ox, e.y0 + oy))) {
    for (let it = 0; it < 18; it++) { const m = (lo + hi) / 2; if (eyes.every((e) => e.fits(e.x0 + ox * m, e.y0 + oy * m))) lo = m; else hi = m; }
    hi = lo;
  }
  for (const e of eyes) e.place(e.x0 + ox * hi, e.y0 + oy * hi);
}

// an object a character CARRIES rides on its real body: set every frame, after the character's pose, it sits on the top
// of the body as it is posed right now (hop height, squash and all) plus a small gap, follows its x/z, turns half as far,
// and tips with a squash. A carried card placed at a fixed height sinks into a hopping head (Grok Bot, 2026-11-18).
//   Stage3D.carry(card, bot, {h: cardHeight, gap: 0.08, dx: 0, dz: 0.1, tilt: 0});
// `character` is an inflate()'d group (its userData.size gives the body height); `h` is the object's own height at scale 1.
function carry(obj, character, o) {
  o = o || {}; const body = character.userData.body, size = character.userData.size;
  if (!body || !size) throw new Error('Stage3D.carry: the character is not an inflate()d group, or it has not loaded (await st.ready())');
  const top = character.position.y + character.scale.y * (body.position.y + size[1] * body.scale.y);
  obj.position.set(character.position.x + (o.dx || 0), top + (o.gap == null ? 0.08 : o.gap) + (o.h || 1) / 2 * obj.scale.y,
    character.position.z + (o.dz == null ? 0.1 : o.dz));
  obj.rotation.set(0, character.rotation.y * 0.5, (o.tilt || 0) + body.rotation.z + 0.25 * (body.scale.x - 1));
  return top;
}

// app screens laid out as HTML (screens.js); the lint and text look at every stage this page made
const screen = SCR.screen, brackets = SCR.brackets, caret = SCR.caret, terminal = SCR.terminal;
const lintScreens = () => SCR.lintScreens(stages), screenTexts = () => SCR.screenTexts(stages);
const DEVICES = DEV.SPEC;

// a material of a measured kind (blender/kit/measured.json), as Blender's materials.measured reaches the page by glTF
const measured = (kind, over) => MEAS.measured(THREE, kind, over);
// a material with the finish a real surface has (craft.js): micro-variation, edge wear, cavities; Stage3D.craft: its geometry
const surface = (kind, o) => craft.surface(kind, o);

// a swarm out of a screen or a region into a designed end state (emit.js)
export {measured, surface, craft, moves, emit, screen, lintScreens, screenTexts, brackets, caret, terminal, DEVICES, create, stages, ease, easeOut, lerp, lerp3, clamp01, hop, carry, blink, look, rng, portal, reveal, THREE_PAGE as THREE};
