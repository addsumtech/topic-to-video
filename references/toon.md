# Drawn figures: a film acted by ink people (`assets/html/toon/`)

People with round heads and thin limbs, and any object given arms, legs and a face, act a story out in drawn or photographed
places. Kit, all plain 2D canvas, every
frame a function of `t`: `pen.js` the ink, `people.js`, `stage.js` one place with one light, `places.js`, `things.js` the object
library, `explain.js` bubbles and marks, `film.js` clock and captions. **Start with** `python3 scripts/toon_new.py <film_dir> [--size 1080x1920] [--from
<series folder>]`: the film's own copy of the kit, a page that runs, the staging table with the script's lines. `assets/html/toon/starter.html` is a small
film to read. **What there is and what each part takes**: `python3 scripts/toon_list.py` (all names), `toon_list.py room
window tree` (their options), `place | person | light | define | sound | stage | explain | pen | film` (every function with its arguments). Ask it, do not read the source.

**Why it works, and what it must therefore do.** The drawing is simple so the viewer reads the BODY: who wants what, who is
afraid, what just went wrong. A figure that only stands beside a caption wastes the style. Every line of the script becomes
something somebody does.

## 0. When, and what the skill's steps become
- **Use it** when people and causes carry the film and hardly anything of it was ever filmed or photographed: old history, a life, a habit, an idea told
  as a story, how a thing works when what its parts DO matters more than what they look like; when the user asks for it; for a channel whose cast comes back.
- **Do not** when the viewer must see the thing itself (a product, an app's steps, a place or an object as it is, footage that exists), when
  the data is the subject, or when a grief is recent. "Simple", "fun" and "cheap" are no reasons.
- **Undecided: what must the viewer recognise afterwards?** That is shown real, and the figures may stand in front of it: a photograph, a map, a document
  or a page as the place (§2). A drawn film with its real evidence in it is the usual case, not an exception.
- **Decide before the script** (SKILL step 1; at the latest checkpoint 0): lines are written for things somebody does.

| Step | With drawn figures |
|---|---|
| 3 script | Each line gives somebody something to do or to see. What the picture will show is not said (§1). |
| 5 design | `concepts.md`: three ways of TELLING it (who leads us through, what comes back, what the last picture is), not three looks. `treatment.md`: the staging table (§1). The cast first: `toon_cast.py <film_dir>` draws everybody and the film's own things on `design/objects.jpg`. Three hero moments: `film_frames.py <film_dir> --at gate,river:.4,end --sheet design/keyframes.jpg`. |
| 5b animatic | The page itself: every shot is drawn for good at once, which costs no more than a rough. `toon_qa.py`, then `animatic.py <film_dir> --motion`; the user watches that. No shot_plan and no still animatic. |
| 6 build | What the user named, then `film_frames.py <film_dir>`. Nothing about Blender, surfaces or realism applies. |
| 7 sound | `toon_foley.py` (§6); a story is scored when the user wants music. |
| 8 check | §7. `film_qc.py` runs the figures' check too. |

## 1. Direct before drawing
1. **One row per spoken line, before any code**: `line | who wants what | the one action, on which word | what changes by its
   end | where`. An action has a before and an after ("the door shuts on her"), a state does not ("she is sad").
2. **Let the picture say what the words leave out.** "Often left out her name": four frames on the page, three hats and an
   empty one. Do not draw the sentence again.
3. **Play it straight.** The humour is in timing and consequence (the elephant politely goes round), never in a gag beside the
   story, never at the cost of the dead. A somber subject keeps the figures and drops the jokes.
4. **Change the staging every shot**: distance, side, number of people, height of the eye, a plan seen from above, an object
   alone. Tile all shots on one sheet; two neighbours with the same layout is one shot too many.
5. **Meaning in the actor.** A mechanism is acted by its own parts (§3, "Things that act"): the phone is lost, the clock runs fast.
   Give one actor one trait and keep it all film.

## 2. The stage: people IN a place
Everything is placed in metres on one stage; size, what hides what, line weight, cast shadow, haze and light follow from it. A new
background is never a new figure, and nothing is scaled or tinted by hand.
```js
s.begin(t, {light: 'dusk', cam: {x: 0, tall: .42, y: .70, at: .85, eye: 1.5}, wind: .4, lamps: [{x: 1, y: 2, z: 0, r: 4}]});
N.sky(s); N.ridge(s, {z: 300, h: 60}); N.ground(s, {marks: 'grass'});     // backdrops at once, far to near
N.house(s, {x: -4, z: 9}); s.thing('signpost', {x: 2, z: 1});             // standing things: put, sorted by depth
s.person(who, (t) => pose, {x: 0, z: 0}); s.end();                        // then, over the finished frame:
const X = T.explain(s, {t}); X.name(rec, 'Mary Anning', {u});
```
- **cam**: `tall` = the share of the frame a 1.7 m person fills (.12 a landscape with people, .40 acting, .60 a face); `at` metres up
  is held at `y` of the frame; `eye` the eye's height (a high eye, 6 or more, is a plan). One metre is `k = tall * H / 1.7` px at z 0, so the
  feet stand at `y * H + at * k` and the horizon at the feet minus `eye * k`. **Simplest: `at: 0`, then `y` IS the line the feet stand on** (`{tall: .42, at: 0, y: .84}`
  landscape; vertical: §6). `T.Stage.mix(a, b, u)` moves between two.
- **light**: day noon dawn dusk overcast storm night snow desert indoor lamplit sea space paper. At night a lamp in `lamps` lights
  who stands near; lamps, flames, screens and lit windows shine by themselves. A light of your own: `{from: 'indoor', amb: '#ffe9cf', haze: '#cdb48c'}`.
- **places** (`N = T.places`): sky birds ridge skyline ground patch water cliff deep space tree trees house hall wall palisade ruin bluff tent fire smoke
  boat cart hollow pour room timber drapes marquee front window onWall picture board plank table chair shelf lampstand weather mist country. They are parts, not scenes: say WHERE and WHEN with
  one thing near, one with the subject, one far. `hollow` is the inside of anything (a cave, dough, a cell, a hull). `country` is farmed land behind a scene in the open (fields, trees, a farm, `road: [-.5, .8]`):
  sky, ridge and grass alone are an empty stage. A house before panelled doors: `N.house(s, {door: 'planks'})`.
  `room` is any modern or plain room; `timber` the inside of a hall of posts, beams and brackets (old China, Korea, Japan; `brackets: 0, tiles: 0`
  a plain house), `marquee` the inside of a big tent, `tent {kind: 'frame'}` its outside. Bare walls and one plank floor for every inside make a film
  look cheap: give each kind of place its own (a palace, a home, a camp), and the same place the same one every time. What is missing:
  `s.put({x, z}, (pen) => ...)`, metres, y down from the ground.
- **What touches shares its depth**: a wall pushed, a stream poured, a table leaned on stand within .1 of the figure's `z`; half a metre
  apart, a hand visibly misses.
- **Hang things on a wall, never draw them into it.** A building seen close is `N.front(s, {style})`, a room `N.room`; its door
  (`s.thing('door', {z: s.wallZ - .04})`), each window, picture, plate and shelf is its own thing on it, because only then can toon_qa see
  that a name plate lies half over a window. Leave a hand's breadth between two of them; a timbered wall takes a window between its posts
  (`s.posts`), and nobody stands where a post or a trunk runs up out of a head. What is really fixed to the other says so: `{on: 'the house'}`; that a lamp or a screen shines is `lit: 1`.
- A city gate is `N.wall(s, {z, style, gate: 0, tower: 1})`; a ship or a roof on fire is `N.fire(s, {x, z, y, h, logs: 0})`. Snow, desert, the sea floor and
  the moon bring their own ground; `col` changes it.
- **A photograph, painting or render as the place**: `const o = {hor, feet, tall}` (shares of the picture's height: its horizon, the line
  the figures stand on, the size of a 1.7 m person there), `const C = N.plateCam(s, img, o)`, `s.begin(t, {light: N.plateLight(img), cam: C.cam})`,
  `N.plate(s, img, o)`. The figures take its light and keep a paper edge: they are drawn ON it and say so. Move over it with `view`, never by moving the figures' world. Where
  the picture's floor is water or a slope, draw a quay or a ledge to stand on.
- **A map**: `T.map(geojson, {box, width})` makes a country the ground (`scripts/geo.py` fetches the outline); people and forts stand at
  `m.at(lon, lat)`.
- **Keep the caption's home quiet** (§6). Ground and water leave it free; houses, windows and signs behind words are yours to move.
- **A finished frame as a picture**: `const b = s.plate(u)` after `end()` shrinks it to a plate on a page (a chapter closes, a caption is written under
  it); `s.plates(t, [{draw: () => {...}, u}, {}])` sets whole frames side by side (then and now, three kingdoms), an empty one waiting.

## 3. People
```js
const cao = T.person({id: 'cao', tall: 1.62, build: 'big', hat: 'guan', beard: 'three', skin: '#f0c9a4', outfit: {kind: 'robe', col: '#7a2f35', trim: '#d9b45b'}});
```
- **Told apart by three things visible when small**: what is on the head, ONE colour, one object. Same signals in every shot. Check
  with a line-up of the whole cast at the size of the widest shot; two that can be confused get a different head, not a detail.
- **Somebody the sources describe looks as they say**: height (`tall`), a long body on short legs or arms to the knee (`build: {leg, torso, arm}`), big
  `ears`, a square `jaw`, a wide `mouth`, bright eyes (`glint`), hair to the ground (`fall`), a beard's colour. Search the sources for each person's looks before
  the cast is drawn, and write down which passage each feature comes from; what is not recorded is your design, and is noted as that.
- Lists: `T.HATS HAIR BEARDS OUTFITS PROPS POSES BUILDS`. A wrong name or field is an error that prints the right ones.
  Somebody seen young and old is two people (`hairCol`, `beardCol`, `tall`): over forty years a face that stays the same is wrong.
- **Clothes and objects are claims.** Period and rank are checked like a fact (closing side of a robe, stirrups, armour, crops, a
  weapon a novel gave someone). A preset is ONE period's cut: `legion` is the Empire's banded plate (the Republic: `armour: 'mail'` and the
  shield `{kind: 'scutum', oval: 1}`), `hoplite` classical Greece, `knight` a tabard over mail, about 1200-1300, `soldier` East Asian lamellar.
  Say in `NOTES.md` which source each costume rests on. Give the film its year, `Toon.film({year: 208, where: 'cn', ...})` or a shot its own
  (`year: 2026`; before Christ negative): the check then names every hat, object and chair that is younger (`cap` is a baseball cap; China sat on
  mats until about 900). Rough dates: they say where to look, a source decides.
- **Whose hand**: `l` `r` are the viewer's sides, so somebody facing us has the RIGHT hand at `l`. `props: T.arms('spear', 'shield', {side, flip})` gives
  the weapon to the right hand and the shield to the left arm however they stand (`side: 1` walking past or on guard). A drawn person claims nothing about a real face.
- **Things that act**: `T.person({as: 'smartphone'})`, or `{as: {thing: 'alarm_clock', face: [0, .5, .3], plate, live: (t) => ({time}), legs: 0},
  limb: '#e9e4d6'}`: any library object with limbs and a face (`face`: x, y, radius in parts of its height, y up); every pose, gait and act below works on it. What changes while it plays (a clock's hands, how
  full it is) goes in `live`, never into a new `T.person` each frame, which is a new actor each frame. On a dark ground give `limb`.

## 4. Acting
`perf` is a function of t that returns a pose. One line does it, with breath, blinks and speech:
```js
s.person(who, T.play([[0, 'read'], [cue - .1, P('shock', {yaw: .8}), .16, 'snap'], [cue + .8, 'shrug', .3]], {talk: [2, 4]}), {x: 0});   // or T.play('sit')
```
- `T.act([[time, pose, seconds, ease]], t)`, which `T.play` calls, goes from pose to pose; `P('point', {smile: .6, ...})` = a named pose with changes; `T.POSES`.
  Fields: lean tilt yaw (-1..1 the head turns) pitch prof (the body side-on) hx hy hl hr (hands from the chest, [x, y]) ml mr (0..1: that
  hand at the mouth) fl fr, smile open wide brow browA eye squeeze calm tear sweat puff. `l` and `r` are the VIEWER's left and right: a right eye lost
  on somebody facing us is `blind: 'l'`.
- **A face on any pose**: `P('sit', T.face('grief'))`; `T.face('angry', .5)` is half of it. `T.FACES`: calm glad joy fond relief sad grief worried sorry
  angry rage stern resolved surprised afraid startled disgust scorn sly doubt pain sleepy bored. What a feeling moves: joy the cheeks as well as the
  lips; sorrow and fear lift the INNER brows; surprise lifts them whole and is gone in a second; contempt is one-sided.
- **A body bends as bodies do.** Side-on (`prof` over .5) an elbow points behind and a knee in front whatever the pose asks. The rest is yours: a figure
  that looks or reaches the other way is turned whole (`flip: 1`), not by its head; a hand hangs at .32 below the chest, not at .20, or the arm
  stands out like a wing; an idle hand rests on something (a hip, a knee, the table). `T.anatomy` lists what no body does; toon_qa's JOINT is red for it.
- **A hand on a point of the stage**: `P('push', {hrA: T.reach({x, tall, flip}, X, Y), wr: 1})`, X and Y in metres, Y up; `hlA`, `wl` the other.
- **React on the word, a tenth early**; one strong pose per idea, held until it is read. Snap into surprise, ease into sadness.
  Everybody who hears something reacts, one after another, not together. A reaction needs over half a second before the cut, or it is not seen.
- Without `T.play`: `A.alive` on everybody (breath, blinks); `A.talk` for the speaker; `laugh cry nod no wave write type cheer ride look hit shiver eat blow`.
- **Walking**: `const g = T.go({x0, x1, t0, gait, tall})`; `s.person(who, (t) => g.apply('stand', t), {x: g.x(t)})`. Footprints come first,
  so no foot slides. Gaits walk stroll march sneak run limp; `back: 1` steps backwards. Hands that push or carry keep their pose: `g.apply('push', t, {arms: 0})`. Uphill:
  `T.go({..., slope: .3})` with `y: g.y(t), on: 'the ramp'`. Side-on everybody faces right; `flip: 1` turns them left. A child's steps are their
  own length with `who` in place of `tall`. Somebody goes for a reason the viewer sees: a run there and back is a riddle. Never slide a figure with `x: lerp(...)`;
  one that is carried says by what: `{on: 'cart'}`.
- **From behind** is `P('stand', {back: 1})`: hair, hat and clothes have their backs drawn, so a leader can look at an army with us. Turn somebody round in
  `T.act` (.3 s or more).
- **Nothing trembles.** Fear is a pose, a step back, a slow shiver (`A.shiver`): a shake over 5 times a second is seen as a fault of the film, not as
  fear. Somebody thrown lies down DURING the flight, never in the one frame after it.
- **Animals**: `T.goBeast`, `s.beast('horse', g.perf, {x: g.x(t), rider: T.rider(who, perf)})`; horse ox elephant camel donkey deer dog wolf
  cow lion sheep goat pig (`T.BEASTS`). Leave `t1` out and it goes at the speed its legs make. An elephant walks or ambles, it cannot gallop: what an
  animal does with its body is a claim too.
- **Many**: `s.crowd(...)`: drawn small, two dots for a face, still marching in step. A crowd's leader is a real person in front.

## 5. Things and explaining
- `T.THINGS` (over 290, in groups home study city war nature animal idea hand), `T.findThing('ship')` (everyday words: wine, army, letter, time).
  Houses, ships, trees, animals and what hands hold are in it too. Each has a real height; a thing is the same drawing
  on the ground, in a hand (`props: {r: T.held('candle', {h: .3})}`), in a bubble, on a board, on a map.
- **Missing: add it to the film**, `T.define('sampan', {h: 1.2, w: 3, draw(d, o) {...}})` on a grid where the thing is 100 high (`toon_list.py define`: the pens); or give a
  vector file: `T.define('lute', {h: .9, svg: text})` redraws any openly licensed SVG in this ink and light (record its licence).
  Look at a reference of the real thing first and count its parts.
- **Bubbles hold pictures** (`X.say(rec, ['wheat', 'cross'], {kind: 'say' | 'think' | 'shout'})`), and people: `X.say(rec, [cao, 'question'])`,
  `{who: cao, pose: 'angry'}`, `full: 1` for the whole figure. Words in a bubble are a sourced quotation. No line is
  ever invented for a real person.
- `X.name label arrow ring under strike number card dim`, and `s.k`/`s.at(x, y, z)` for pixels on the stage. Text ≥ 32 px on a 1080 short
  side; a word too long for the frame is set smaller, one that would leave it comes in; its ink or paper is chosen from what lies behind; over a moving ground fix it with `col` and `on`.
- **A mechanism**: show the cause and the effect in the same colour (the wedge of time, the length of the distance), one at a time, on the
  word. Numbers on screen are the script's own.

## 6. The page, the words, the sound
`Toon.film({font, shots: [{id, from: 'l03' | ['l03', 'skull'] | 12.4, draw(t, F) {...}, bed: 'sea', floor: 'sand', sounds: (F) => [[F.cue('l03', 'skull'), 'crack', -15]]}]})`
reads `timeline.json`, cuts just before the word, and sets the captions in their one home, sentence by sentence: across the middle, its
last line at .98 of a landscape frame's height, a second line above it. Below .88 of the height keep one tone and no edges.
- **Cues are words**, `F.cue(line, word)`, never typed seconds: a re-voiced line re-times itself. A word said twice: `'word#2'` is the second time; in Chinese give a
  longer piece of the sentence.
- **Another frame size** is composed again. Vertical (`toon_new.py --size 1080x1920`): the words stand in the middle, y 1130-1260 of 1920, and everything is staged round
  them. **Actors above** (`cam: {tall: .26, at: 0, y: .57}`): most room; the ground runs on under the words, and something near that belongs fills the lower third (a rug, a
  table's edge, water, a second row of people). **Actors below** (feet near `y: .86`, no taller than .18): the sky, a sign, a cross-section over the words. A square
  has the landscape's home. A building met in the street stands behind the words: raise the eye
  (`eye: 5.6`) so the ground runs up behind them and the building stands above, or push it to a side.
- **Another language**: `font: 'Baloo, Kai'` with an `@font-face` for each (`toon_new.py` does it for a Chinese script). The bundled Chinese faces hold about
  7,460 common simplified characters: a rare name or traditional writing needs a whole face, openly licensed, beside the page. LETTER is red for every letter the
  film's faces lack, which the browser would draw in some face of the machine without a word.
- **Frame rate**: people who talk and walk are fine at 30. Where something runs, rides, flies or crosses the frame fast, make the film at 60:
  `voice_assemble.py <film_dir> --fps 60`. At 30 an animal at full speed moves 60 px or more between two frames and is seen as a row of pictures.
- **Sound**: `python3 scripts/toon_foley.py <film_dir>` makes `audio/sfx.wav`: bubbles, cards, each shot's `bed` and its `sounds`
  (`--list` names them). Steps and hooves only with `--steps` (on the shot's `floor`): for a scene without a voice; under a narrator they are noise. Then `mix.py`. A sound for what happens, not for every word.
  A voice, a horn, a drum, an army is a RECORDING (`soundlib.py fetch` once; credits in `audio/sfx.credits.json`) or it is left out: an
  imitation is heard as one at once. One cry, once or twice in a scene; the third is a toy.

## 7. Before anyone sees it
1. `python3 scripts/toon_qa.py <film_dir>` (seconds): sliding, floating, jumping, trembling, a pose or a label that changes in one frame, too fast for
   the frame rate, cut or covered faces, a body bent as none bends, a hand short of what it holds, a word or a caption over a face, a bubble or an edge,
   one thing lying over part of another, writing half hidden, a letter the type lacks. `--pages 4` for a long film;
   `film_qc.py` runs it too. A LOOK is opened on the frame, and played: a still shows no jitter.
2. A sheet of every shot at its turn and at its end (`film_frames.py <film_dir> --at all --out work/all`), then the settled frame of EVERY shot at full size: on a sheet a plate over a window does not show,
   and a user finds it in the first viewing. Ask of each: who, where, what just happened, without the words? Which thing covers PART of another? What
   does the frame's side cut? What far away grows out of a head? What touches the words? What is under or behind a card that came up?
   Does every hand touch what it moves, every cord end in something? Somebody waiting unseen behind a wall is drawn only from the moment they come.
3. Counted and dated: parts of every object, side of a robe, number of men, order of events. Give `agents/fact-checker.md` the sheet and
   `film.js`, not only the words: in the first three films every number was right and the faults were in the pictures (armour 150 years
   early, a skull still in the cliff a year after it was dug out, a bookcase in a poor family's room).

## 8. A series
- **One folder for what the films share**: `cast.js`, `props.js` (`T.define`), `sets.js` (functions that draw a place), map data, and `LOOKS.md`, which names the source of
  every face, robe, hat and room. `toon_new.py <film_dir> --from <folder>` brings it into the next film. What a film adds and the next will need goes back there;
  what any film could use goes into the kit.
- **People keep their signals** from film to film, and age: the young and the old one are two entries. A place is the same room every time.
- **A film keeps the kit it was approved with** (`toon/KIT_COMMIT`). `toon_new.py <film_dir> --update` takes today's; then look at every shot again.
