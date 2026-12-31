# Changelog

All notable changes to topic-to-video. Dates are commit dates. Releases are tagged `vX.Y.Z`.

## 6.0.0 (2026-12-31), since v5.0.0 (2026-12-19)

### A new style: films acted by drawn figures
Stick-figure films, as the animated-history and explainer channels make them, are now something the skill can do for any subject (`references/toon.md`,
`assets/html/toon/`). It began as one hand-made film; the parts below are what it lacked to work for the next one.

- **People belong to the place they stand in.** Everything is placed in metres on one stage, and size, what hides what, line weight, cast shadow, haze, lamp
  light and the tone of night follow from that. A new background (a street, a battlefield, a cliff, the sea floor, space, a photograph, a map) never means
  a new figure.
- **Any person:** 37 kinds of hat and helmet, hair, beards, builds and 15 outfits from a toga to a spacesuit, told apart by a hat, a colour and an object. A field or a
  name that does not exist is an error that lists the right ones.
- **A library of over 290 things**, ships, houses, animals and weapons among them, found by everyday words, each with its real height, the same on the ground, in a hand, in a speech bubble or on a map; an openly licensed
  vector file joins it in one line. **Any of them can act:** a phone, a clock or a satellite gets limbs and a face, and every pose and walk works on it.
- **Nobody slides.** A walk is made from its footprints, with the steps a runner needs to stop.
- **Bodies bend as bodies do.** A user saw a girl run with her elbows bent forwards. Every pose, gait and build was drawn large and compared with
  how people move: elbows and knees now have one way to bend side-on whatever a pose asks, walking arms hang nearly straight and running arms are bent,
  each against its leg, a foot comes down on the heel and leaves by the toe, a runner is lowest over the standing foot. 23 faces go on any pose
  (`T.face`), brows show under every hat, and `toon_qa.py` is red for a joint no body has (JOINT).
- **When to use it is asked at the start.** The judgement was one line in the designer's notes, after the script was written. It is now a question of step 1, with
  what speaks for and against, because lines for actors are written differently; `references/toon.md` section 0 also says what every later step becomes.
- **Set up in one command** (`toon_new.py`): the film's own copy of the kit, the page at its size, the letters its language needs, the staging table with every
  spoken line, and what a series shares (cast, props, places, sources). Four films had been set up by hand, three with a link that let work on the kit change a finished film.
- **A model sheet of the whole cast** (`toon_cast.py`), read from the film, so nobody is left out.
- **Looking costs less**: `film_frames.py --at all` or by shot name, readable sheets; `animatic.py --motion` makes the moving preview with sound; `toon_qa.py --pages 4`
  reads a long film side by side.
- **More faults are seen**: a post or a trunk that grows out of a head, feet on a thing that is not there, a letter the film's type lacks (a rare Chinese name was drawn in
  some other face without a word).
- **What misled a newcomer is gone.** A fresh agent made a vertical Chinese film from the guide alone and listed every trap. A face given on the wrong scale, a person given as a
  height and a miscounted word are now errors that say the right way; `toon_list.py stage | explain | pen | film` answers what it had read the source for; the guide
  says where the words stand in a vertical frame and how to stage round them; feet follow a slope (`T.go({slope})`), hands go on pushing while the legs walk, a lantern
  hangs from the hand, a sitting cat breathes and blinks.
- **Captions keep to the light under them.** Their colour was asked once a shot, so in one that goes dark the last words stood black on black. It is now asked for each
  caption, when it is first drawn (a page of 143 shots no longer takes half a minute to open), and `toon_qa.py` is red for letters as dark or as light as their ground.
- **Acting in one line** (`T.play`), a finished frame that becomes a plate in a book (`s.plate`), whole frames side by side (`s.plates`), farmed land behind a
  scene (`N.country`), willows that read as willows from afar.
- **A check that reads the poses** (`toon_qa.py`): sliding, floating, jumping, covered or cut faces, a hand that misses what it holds, a
  caption over a bubble or across an edge, in seconds for a whole film. Bubbles and floor lines keep out of the caption's way by themselves.
- **Things keep off each other.** A user saw a name plate lying half over a window; every check read people and none read things. `toon_qa.py` now
  looks at the silhouettes of everything on the stage: red for one thing over part of another (CLASH, bubbles and cards too), for writing half
  hidden (SIGN), for a caption over the edge of a thing or hard against it, and for anything drawn over the picture that touches it; it points at a thing cut by the frame's side and at one that
  grows out of a head. A building's outside is a wall to hang things on (`N.front`), a spear's butt rests on the ground whoever holds it, and
  a door's panels close up as it opens. An archer's elbow no longer jumps to its other side in one frame.
- **The copy to send is encoded once, not twice.** For a long film the first pass ran to its end only to find it was too large (ten minutes of an eleven-minute film's
  delivery); it now stops at the limit, and a copy that is not the whole film is an error.
- **Sources can be captured side by side.** Several `sources.py fetch` at once wrote over each other's lines and left an index that could not be
  read, which every later step took for "nothing captured". One writer at a time now, and a damaged index is an error.
- **Delivery no longer times out on a heavy film.** `film_deliver.py` read a whole film's captions from the page in one call; it now asks for a few
  seconds at a time and has a drawn page work them out without drawing (over five minutes before, 26 s after, on the same busy machine).
- **Somebody new can use it.** A fresh agent given only the guide and a script about bread made a 13-shot film; every place where the guide had left it to
  read the source is closed: `toon_list.py` prints each part and its options, a hand is put on a point with `Toon.reach`, the inside of anything is a
  place (`hollow`), a stream pours, a shelf holds goods, somebody eats or blows. Children, babies and round bodies sit, kneel and lie ON the floor, no
  longer in it, and two hands hold one thing whatever the body.
- **A wrong picture stops the film as a wrong sentence does** (`fact_qa.py`, `agents/fact-checker.md`). In the first three films every number was right and
  the pictures were not: armour 150 years early, a skull still in the cliff a year after it was dug out. The checker marked them and the gate said OK.
- **Its sound makes itself** (`toon_foley.py`): bubbles, cards and each place's own air. Steps and hooves are asked for with `--steps`: in an 11-minute history
  told by a voice the user asked for them to go. What is alive or blown is a recording, an
  elephant, a horse, horns, drums, marching, with its credit written; without the library it is silent and named. It was synthesised at first, and the user
  heard at once that somebody was imitating an elephant. These recordings are fetched last, and one that cannot be had leaves every other film's
  clicks and music in place.
- Toon: what stands on something raised (`on:` with a height) throws no shadow on the floor before it: a lamp on a desk and a
  person on an altar left a dark patch in front of them. `shadow: 1` keeps it, for a rider or a flag on a cart.
- **It is smooth between frames, not only right in each.** The first films shook: a shiver of 9 a second, trumpeters trembling at 6, elephants moving 130 px
  between two frames, a thrown man lying down in one. Trembling is slow now, a fall turns in the air, a film with fast movers is made at 60 frames a
  second (`voice_assemble.py --fps 60`), and `toon_qa.py` names each of these. Every pair of poses, gait, turn, object and place was then measured
  frame by frame: windows, bushes, furrows and lettering no longer switch on or jump to the next pixel as the camera moves.
- **A film at 60 frames a second is encoded as well as one at 30** (`film_deliver.py`): x264 spends by the second, each frame was coarser, and a night
  sky banded. A film at 30 or under is encoded exactly as before.
- **People have a back** (`{back: 1}`): hair, hats, armour, capes. Turning round no longer passes through half a face.
- **A word stays on the picture** whatever its length and the frame's shape, and one laid over a face, a bubble or another word is red.
- **The guide's examples are run as written, by a test.** One of them, a rider, stopped the film. Any outfit in any pose, on foot, from behind and on an animal, is
  tried too, and a wrong value says what was expected.
- **A beard is no mask**, hair shows under a hat, a city gate has its tower (`tower: 1`), snow and desert have their own ground, a ship burns without a campfire.
- **A film can say its year** (`Toon.film({year, where})`), and the check names every hat, object and piece of furniture that is younger. It found a baseball
  cap in a town of 1812. It also names a shield hung on the right arm (`T.arms` gives each hand its own), and a shield now covers the hand behind it.
- **A caption changes on the cut**, no longer two or three frames into the next picture.
- **An animal moves as its kind can.** An elephant keeps a foot on the ground and does about 24 km/h; asked to gallop, the kit says so. It had galloped at 56.
- **Captions change at every sentence**, so the next one is not given away, and a phrase does not end on "the" or "your".
- **People look as the sources describe them.** Ears, a square jaw, a wide mouth, bright eyes, hair to the ground, long arms, a long body on short legs
  are options of a person now. Eyes opened wide no longer have a white ring, which read as spectacles.
- **Old China has its own insides and tents**: a hall of red posts, bracket sets, painted beams, barred windows and brick floor (`timber`), curtains tied up
  between the posts, the inside of an officer's tent (`marquee`) and its outside (`tent {kind: 'frame'}`). Thatch is straw, a beaten-earth wall is
  layers of earth, a rock face (`bluff`), a broken wall (`ruin`) and a stockade (`palisade`) are parts of their own, a map has its coast and its mountain ranges where they run (`map.ranges`), and somebody's shadow can fall on a wall (`shadowOn`).
- **A caption is sized by how tall its letters are**, not by the number in the font: a round face at 56 px stood 50 px tall and was red after the render.
- **From making the first long one, 11 minutes on the Three Kingdoms.** A beard takes its own colour (`beardCol` was accepted and never drawn, so an old man
  kept a black one), the emperor's crown has its twelve strings of beads, a thatched house can have a plank door, there is a `guandao` for the temple statue,
  and water is the colour of the sky overhead near the viewer: a river under a red sky was sand.
  A river has its own air and mud its own step (`bed: 'river'`, `floor: 'mud'`).
  The sound maker names every wrong sound at once and before it reads the film: it had said one after six minutes, and the next one six minutes later.

### From an independent check of the whole skill
A delivered film was copied, nine faults were put into it, and five were named; the instructions were read as a newcomer would. What was found:

- **An old picture, voice or mix can no longer go out as the current one.** Every step now records what it was made from, by content (`_made.json`), and
  `film_status.py`, `film_qc.py` and `film_deliver.py` read that record. Before, each looked at file times and its own list of files: a page whose code sat in
  another folder shipped its old frames, a re-voiced film its old mix, and a missing frame cut a film from 4 seconds to 1.3.
- **Frames left over from a longer cut no longer hold up a finished film** (`film_deliver.py`): it counted them as the film's own, out of date, and refused
  to hand over a film that was right.
- **The cut plan writes itself** (`film_frames.py`, `film_plan.py`). It was written by hand; one in seconds instead of frames left a third of a film's checks
  blind and green. A plan that cannot be true is now refused.
- **Repeated frames are found** (`cadence_qa.py`, FREEZE): a moving picture that stands still and then jumps on is red, one that stops dead before its cut is a
  warning. On 60 delivered films: no false red.
- **A flash of 3 to 6 frames is seen** (`flash_qa.py`), not only one of 1 or 2.
- **The voice check hears more** (`voice_asr_qa.py`): a number read wrong, and a short line that was never spoken.
- **A sound cue past the end of the film is refused** (`sfx.py`), a web page that answered with an error is no longer kept as a source (`sources.py`), and every
  picture the page really loads needs its record, whatever its name (`imagefetch.py --check`).
- **A word in the pronunciation list replaces that word only:** with "AI" in it, "MAIN" was read letter by letter.
- **Film grain is no longer called a shimmer** (`picture_glide_qa.py`): 14 of 27 shots of an accepted film had been, now 5: stills pushed in
  slowly by the page, which pulse by 2.6-6.4 % a frame before any grain or encode (over 4 % in the finished film is named).
- **Checks that have nothing to judge say so** instead of passing (`surface_qa.py`, `brief_qa.py`, `pedagogy_qa.py`), and `pace.py` counts the pauses the script asks for.
- **One line can be voiced again on its own** in the film's own voice (`say.py --only`), and a film can be handed over to any folder (`film_deliver.py --copy-to`).
- **The instructions agree with each other and with the tools.** The film is encoded after its sound; an explainer turns on one question, not on equal steps; a clean cut
  between two worlds passes the plan check; `script.json` has its shape written down, and one of another shape is refused; the designer stops for the fact check
  before finishing pictures on a claim; a vertical film's caption place is given in numbers; every part the instructions name can be opened, and a test holds them to it.
- **A new computer is told what it lacks:** `doctor.py` asks for numpy, scipy and Chrome and tries 3D drawing; the skill runs on Python 3.9 again, and on Linux the film
  page is drawn with what the machine has, not with a Mac's Metal.

### From making a film about Nellie Bly
- **Captions are judged at their real size from the first pictures on.** The designer saves its hero moments without a caption and names the
  line; `animatic.py --keyframes` puts the script's own caption on them, as big and where the film has it, and is red where it would lie on print or
  a thing. Before, the designer set captions itself, a quarter too small, and 11 of 28 shots had to be framed again.
- **Rough 3D for the rough cut has a tool** (`render_queue.py drafts`): every Blender shot small, only what changed, on one sheet with its real
  captions. A shot that failed is named and its older draft removed; a page that shows a picture that does not exist is red
  (`animatic.py --page`) and says so in every tool that opens a page.
- **An edit to one shot no longer voids the others** (`render_queue.py`). In a script that shots share, a shot's own function, its entry in a
  table and its own lines count for that shot alone. On two real films of 25 shots each, every such edit now touches one shot; it used to be all.
  When a new still shows the picture the user approved, the approval stays. A film begun with an earlier version: run `same all` once.
- **Long shots are drawn with as few samples as they need** (`render_queue.py stills`): half, then a quarter, are tried on three frames, and kept when no
  fine texture is lost and plain ground does not boil. One shot went from 24 to 6 samples and from 55 to 28 minutes; a shop interior kept its 24.
- **A sharp photograph beside a bright lamp is no longer called SOFT** (`surface_qa.py`); a soft still says where it is soft, outlined in red, and a scan
  drawn past its own pixels is named as a cause.
- **Blender crashing as it starts is started once more,** and said (`blender_clip.py`). Blender 5.2 on a Mac does so now and then.
- **A long render says when the computer slept** (`render_queue.py`). A laptop whose lid is shut draws nothing, and nothing said so: 52 frames
  took 28 minutes instead of 2 and looked like a slow GPU. The queue now asks the computer to stay awake, tells the user to leave the lid open
  and the charger in, prints the time lost to sleep, and measures its pace on the hours awake.

### From making a film about Costco's two dollars
- **A photograph shown inside a 3D scene is checked for its licence and credited** (`imagefetch.py --check`, `--credits`). Only the pictures
  the page itself named were, so two real photographs shown as prints in a Blender scene were missing from the credits.
- **On the site:** [Costco's two dollars](https://video.addsumtech.com/#costco-hundred-dollars); the README gallery shows it first, in place of the Meta
  Muse promo.

### Real photographs, and letters that belong to the subject
- **A real photograph of a person stays the photograph.** A trial film cut two women's own 1890 portraits out, coloured them and set them on modelled scenes; every frame read as pasted. The designer now shows a photograph whole, or as a thing in a place, or, last, in a world made in the photograph's own tones, with "reconstruction" on that shot.
- **`scripts/photo_print.py`** does each: it carries a photograph's own ground past its edges to fill the frame, brings a page or rendered frames to a print's tones and grain, and is red on a person pasted into another picture (`animatic.py`, `film_qc.py`). Measured: real prints are 0 to 3.8 apart in colour at one brightness, the three pasted frames 9 to 14. A colour photograph cannot be judged this way, so its cut-out in a made scene is refused.
- **The film's own words get a face chosen for the subject,** with the reason in the plan (`references/type-faces.md`: by period, trade and script, Chinese included). `asset_fetch.py <film> font "<Family>"` fetches any free Google Fonts family with its licence.
- **A page of an old book or magazine:** `asset_fetch.py <film> archive "<words>"` finds the book, `archive <item> "<words>"` the pages that say them, `archive <item> 50-62` shows pages on one sheet, a single number fetches one (Internet Archive, only what is out of US copyright by its date).
- **Looking through pictures no longer gets this machine refused:** the sheet of candidates was drawn from the full 3840 px files. `imagefetch.py "<query>" - --candidates 12` only lists what there is, and `"File:<name>"` fetches one picture by its name. A search the service calls busy is asked again sooner and more often.
- **A rate limit is said aloud and shared:** a picture search that waits says for how long and why, and two programs fetching at once wait together (`imagefetch.py`).
- **Fetching a source says what it is:** `sources.py fetch` called itself Mozilla; it now gives the skill's own name.
- **A demo value declared in `copy_ok.json`** is no longer called UNCHECKED by `fact_qa.py` once the page has been read.
- **Words laid in perspective are measured where they stand** (`page_overlap_qa.py`): letters painted on a floor came back at a third of their size.
- **Pictures that wait for the GPU are drawn in the order they came** (`gpu_turn.py`): a small check picture stood behind a
  whole batch of final stills for 15 minutes.
- **A line drawn in pieces is not a placeholder** (`placeholder_qa.py`): a strip of tape on a floor was red as 90 empty lines
  of text.
- **Two suns** (`references/3d-engines.md`): an outdoor HDRI beside a sun lamp gives every object a second shadow; how to cut it.
- **The number check crosses units** (`brief_qa.py`): a filing "in millions" that prints 297,247 supports a Chinese line's 2972.47亿. It refused honest figures.

### Your own clips, and vertical films
- **Your own video can be used in a film:** `broll.py add <film_dir> <clip>...` copies it in, declares it yours (no credit line) and draws a sheet to look at. A clip held upright, an uneven phone frame rate and an iPhone's HDR colours are taken care of. Before, a single clip was an error, and clips in a folder were skipped without a word.
- **Nothing in a material folder is skipped silently** (`ingest.py`): every file it does not read is named, `NOT READ`. WebP is read, and HEIC on macOS.
- **Captions of a vertical film stay clear of the feed's own words and buttons.** The default place was at the very bottom, under the description; it is now inside the area a feed leaves free, and `animatic.py` is red on a caption outside it.
- **The rough cut of a vertical film is vertical.** It was always cut 16:9, the film a sliver in the middle.
- **The README says how long a film really takes**, measured: 8 to 23 hours, not "a few hours".

### One narrator in every line
- **A line is judged by its loudness as well as its pitch** (`scripts/voice_cast.py`), against the lines voiced before it, and a short one gets ten takes instead of
  four. The first words of an 11-minute film, four of them, had come out as a shout: right by the only thing measured, and heard at once. The silence round a short line
  no longer lowers its pitch reading. `voice_assemble.py` brings every line to one level and names one that still lies out of the narrator's register.

### Every voice is timed on your machine
- **The words of a MiniMax, OpenAI or macOS `say` voice are no longer read out by the online edge voice** to find out when each is spoken (issue #3). Every voice but edge, which reports its own times, is timed from its own recording on this machine: an online voice's text goes only to the service you picked, and `say` and VoxCPM2 work with no network at all.
- **Closer times, one way for all of them** (`scripts/word_align.py`): the known words are aligned to the sound instead of transcribed and matched, and a word after a pause starts where its sound does. Against edge's own times on 12 lines in 5 languages: median about 20 ms, 9 in 10 words within about 0.1 s. The former way of timing VoxCPM2 lost one of these lines and put a word of another 0.97 s out.
- **A film in a macOS `say` voice can be made:** its clips were AIFF inside files named `.mp3`, which nothing after them could read.
- **No guessed times:** a clip that does not say its words (a line long enough to tell) stops with the reason, in `say.py` and in `tts.py`, and `validate.py` refuses a deck with an untimed slide. It used to go on with times estimated from the text.
- **Needs faster-whisper and its `small` model** (464 MB, once) for any voice but edge; checked before a voice is made, so a paid one is never paid for and then unusable.
- **The voice is heard back in the language it speaks** (`voice_asr_qa.py`). Every film that was not Chinese was heard as English: a correct German one came back translated, with every line "dropped". German, French, Russian, Japanese and Korean are now judged in their own letters; checked on a clean and a faulty narration in each.
- **A reveal finds its phrase in any alphabet, and the whole phrase** (`cues.py`). A Russian or Arabic anchor matched nothing and was quietly spread evenly; "wing turns" landed on the first "wing" of the line.
- **A promo speaks in the voice it names.** `promo_film.py` sent every voice to edge, so `minimax:…` failed there and macOS `say` spoke the film; a named voice that fails now stops the run, and so does a line whose subtitles cannot be timed.
- **A deck split between two voices is refused, not warned about,** and voicing one of its slides again (`--only`) no longer clears the mark of the others.
- **An existing recording can be timed:** `word_align.py clip.mp3 --text "…"`. A Hindi or Thai word keeps its last vowel sign.

### A designed voice is the voice that was described
- **The local voice is measured before it is used** (`scripts/voice_cast.py`). VoxCPM2 makes another speaker from the same description at every seed, and the first one was taken unheard: of six draws of "a young man", two were a man's voice, and the default English male voice was one that is not (176 Hz). It now draws until the clip and a line cloned from it are both in the range of the person described, and says so when none is. Pitch is all it judges; the rest is still the listener's.
- **Every line stays the same person:** a line that comes out more than 2.5 semitones from the film's voice is spoken again. Nineteen lines cloned from one clip had run from 172 to 281 Hz.
- **A held silence may last 10 s** (was 6): a shot can count, or turn, without a word.
- **A voice you describe is designed on the film's own first lines,** not on a slow, neutral greeting whose manner every line then copied.
- **The audition prints what it measured,** and accepts a `--name` without an extension.

### A laptop that holds up at a desk's distance
- **The kit's laptop has a real keyboard:** six full rows with printed legends, half-height arrows, the trackpad's fine line, the thumb scoop, a black bezel and the short chin an open lid shows. It had blank tiles and a grey bezel.
- **`st.laptop(canvas, {model: 'air'})`** is a MacBook Air 13 at its own proportions, checked against a photo of one.
- **The animatic judges a caption only on the pictures it is shown over.** It tested every caption of a shot on every step and called good shots blocked.

### From making a film about how an AI adds (GPT-J, run for the film)
- **On the site:** [The AI that adds like a clock](https://video.addsumtech.com/#ai-adds-like-a-clock), the film these changes come from; the README gallery shows it first, in place of the Excalidraw promo.

### Clean sound in the delivered film
- **The voice is no longer broken by the encoder** (`film_deliver.py`). ffmpeg's own AAC at 192k damaged a two-minute voice for a few milliseconds in several places, once loudly enough to reach -0.2 dBTP from a mix at -2.2. Films now use Apple's encoder where ffmpeg has it, else 320k, and the share copy carries the master's sound unchanged.

### Less waiting for a film with Blender shots
- **You see a final-quality frame of every shot before the hours of rendering** (`scripts/render_queue.py <film> stills`): each shot whole and at 100 %, what is soft in it, and how long the rest takes. In the heartbeat film five soft shots were noticed only when all 2,241 frames were done, and cost 5.8 h more.
- **A render queue for the whole film** (`render_queue.py run`): draws the approved shots one by one, goes on where it was stopped, checks and repairs each, and takes shots added while it runs, so finals start while other shots are still being built. For scenes in the plate API and for a film's own Blender scripts.
- **A quick look no longer waits behind a long render** (`scripts/gpu_turn.py`, used by `blender_clip` and the queue): the long one stops after its next frame and goes on afterwards. Builders had waited up to 29 minutes for one still.
- **Editing code that finished shots share keeps their frames** when six of them, drawn again, show the same picture (`render_queue.py same`).
- `blender_clip`'s preview mp4 has every frame at the clip's own rate (a 30 fps clip was previewed at 25).

### From making a whole film with it (the heartbeat film, all Blender)
- **A soft shot is now reported.** `surface_qa` measures whether a picture has detail at its finest size: SOFT on keyframes and stills, and per shot of the finished film in `film_qc` (a LOOK finding). On that film's first version it names the very stretch its viewer called out of focus.
- **No lens blur in a designed 3D shot;** close-up detail goes into the colour, where the denoiser keeps it (`detail.grain`, `detail.pixel_m`).
- **`blender_clip` checks its own render** against a second Blender process and draws again any stretch that differs: a long Cycles process had lost an object for 57 of 129 frames without a word in its log. It also resumes a stopped render, redraws after an edit (it used to keep the old frames), and waits for memory beside another Blender render.
- **No designed trembling:** at 24-30 fps it reads as a fault.
- **`mix.py` names effects a phone or laptop cannot play** (nothing above 180 Hz).
- **The share copy keeps more detail** (CRF 19, was 23; still under 95 MB).
- **Two false alarms gone:** `seam_qa` no longer calls one camera going on through a cut, or a picture coming up from black, a cross-dissolve; `rewind_qa` says how to declare a cycle shown whole on purpose.
- **Films at the plan's frame rate:** capture, encode and the page checks read it from `_plan.json` (they assumed 30 fps).
- **On the site:** [What your heartbeat sound really is](https://video.addsumtech.com/#heartbeat-sound), the film these changes come from; the README gallery shows it in place of the Grok Bot promo.
- **Smaller:** a lexicon word in an English line is no longer refused by `voice_assemble`; one `images_ok.json` entry can speak for a folder of the film's own rendered frames; the user is told how long the renders will take before approving the build.

### Fuller frames, stories, fewer rules
- **Captions no longer need empty ground.** `caption_spots` (and the animatic that uses it) accepted only a box of one flat colour, which pushed films onto flat near-black or off-white. It now accepts scenery the letters read on (contrast and fine detail measured) and still refuses drawn content on a flat sheet.
- **`scripts/film_siblings.py`** sets each keyframe beside the delivered frames it most resembles and prints how much of it is void; shown at checkpoint 2 and to the keyframe reviewer.
- **The designer** (rewritten, 7,300 to 2,700 words): the picture is a source that adds what the words cannot; the frame is a place the subject fills; a colour script; a person where the story has one; and a comparison with past films.
- **Product films** argue one claim through one real example from start to finish, then show the product's reach in one passage. Two contradictory house rules reconciled.
- **Feeling:** the plan names a `person` and a `feeling` per beat; the writer makes it matter without inventing; a line can carry its own `pause`; a story, history or place film is asked about music.
- **SKILL.md** (rewritten, 9,400 to 3,400 words): five things bind, everything else is judgement. The operational detail moved to `references/build-rules.md`.
- **Checks:** glide, shake and pan speed are now LOOK findings, not reds.

### Ideas
- The designer asks one film-scale question after the nine: what single thing (a shape, object, word, sound or running example) can run through the whole film, returning at the hook, the turn and the close with a new meaning each time; its appearances and their match seams go in the treatment.
- Product films show the product working on one real example the viewer also learns from; when the product makes the same kind of thing as the film, the film can be its own proof.
- Research looks for the authority's own visualization of a subject (NASA SVS, ESA, NOAA, USGS, museums, the maker) as the reference for what is true, fetched as credited footage where its licence allows.

## 5.0.0 (2026-12-19), since v4.0.0 (2026-11-28)

### Voice
- **VoxCPM2, a local offline voice (Apple Silicon).** Used by default when it is installed. Otherwise the default is edge-tts, which remains an option.
  - `scripts/voxcpm_setup.py install` creates the skill's own venv (`~/.topic-to-video/venvs/voxcpm`; your Python is untouched), installs `mlx-audio` and downloads `mlx-community/VoxCPM2-8bit`. Re-running it resumes an interrupted download.
  - At the voice checkpoint the director offers the download once. Declining is remembered in the user profile.
  - Runs with nobody to ask never download.
- **One voice per film.** A designed voice (from a description and a seed) or your own reference clip (`voxcpm_setup.py reference`) is recorded in the script, so re-voiced lines match. Only your own voice, or one you have the rights to.
- **Word timings for VoxCPM2 are made locally** with faster-whisper, so the text is never sent to an online service.
- **`scripts/voice_compare.py`** voices the same lines with edge-tts and VoxCPM2 for an A/B listen.
- **Other voice fixes:**
  - one source for the default voice, so the voice you audition is the voice you get;
  - clip names now match what `voice_assemble` reads;
  - lexicon respellings are folded back in Chinese and mixed lines (`node_modules` is no longer read as "node underscore modules");
  - `voice_asr_qa` compares Chinese numerals by sound.

### Ideas (巧思)
- **Research hunts for surprises.** The brief collects 3-6 sourced or measured `surprises`, each with what it breaks, the fact, its source and how a viewer would retell it.
- **Plan and script build on a surprise.** The plan sketches two or three spines on different surprises and marks what the viewer expects at each beat. The script's hook makes the viewer commit to the guess, and the climax lands the fact.
- **The designer generates before choosing.** About 20 one-line ideas from nine questions asked of the subject (broken expectation, same-structure analogue, native medium, the hidden, one demonstration, a change of meaning, scale with an anchor, defamiliarisation, a gap the viewer closes). The new `references/ingenuity.md` is read only after that list. It holds the selection tests and 35 sourced works, and was fact-checked against its sources.
- **Choosing.** Concepts compete on the same floors (unusual and relevant, the device carries a fact, true, resolvable); none is the default. The pick is made for a true surprise.
- **Showing.** The signature moment is tested in grey box before the finish. A turn is shown, not told: the cause stays on screen while its effect plays.
- **Review.** The keyframe reviewer writes the expected picture and a one-sentence retell. "Forgettable" sends the designer back to the ideas.

### Finish of 3D-stage objects
- **`Stage3D.craft`:** rounded and bevelled geometry at screen size.
- **`Stage3D.surface(kind)`:** measured materials with seeded micro-variation, edge wear, cavity and scan support. Kinds include concrete, asphalt, ballast, steel, painted metal, rubber and the measured kinds.
- **`st.floor({surface})`** gives a real ground.
- **`st.studio({subject, cam})`:** the product rig over an embedded HDRI, so "no Look" no longer means flat light.
- **`animatic.py --objects`** writes the reference-beside-model sheet before the keyframes, and the keyframe reviewer judges "crude" from it.
- **`surface_qa.py --stills`** reports CLAY: lit surfaces with no texture at screen size.

### Cost
- **`scripts/run_cost.py --stage`** reports each stage's measured cost against a budget, during the run. It names what filled the context and never asks to drop a quality step.
- **`scripts/wait_until.py`** waits in cache-length slices, so a long render or sub-agent wait no longer rewrites the whole context. That rewrite was 13 % of sub-agent cost.
- **`scripts/fact_pack.py`** gives the fact-checker each line's candidate source passages. It still reads the sources itself.
- **The director still reads the sources first-hand.** Content correctness comes before token savings.

### Correctness and generality (an independent audit and fixes by class)
- **Blender kit:**
  - every width in metres reaches object space through one conversion (bevels on scaled or inch rigs);
  - the rain pass follows every lamp's evaluated transform;
  - an empty rain region is refused instead of crashing Blender;
  - `roomplate.fit_camera` refuses a pitched camera and requires `walls_square`;
  - `to_linear` reports per-band error;
  - `airfield.runway_layout` holds only where its clauses do;
  - `fx.streak_report` counts every lamp type.
- **`imagegen`:** the paid budget is per film, and a call outside a film needs `--ledger`.
- **Checks no longer misfire:**
  - cadence on a ticking readout;
  - glide on computed line art;
  - ASR on Chinese numerals;
  - decimals and model names read as versions;
  - textbook facts flagged for lacking a primary source (a `reference` tier);
  - `film_copy_qa` reading a 150k-glyph texture atlas (now ~2 s).
- **Checks no longer pass bad frames:**
  - labels under the 32 px font floor (`page_overlap_qa` SMALL);
  - a 3D-projected label over an instanced body;
  - moved instanced meshes being culled.
- **Tools:**
  - `sources.py` reads PDFs as text;
  - `film_qc --frames` works before assembly;
  - `film_deliver --encode --from/--to`;
  - `contact_sheet --images`;
  - `film_frames` units are explicit;
  - `look_kit: null` is allowed;
  - keyframes are rendered at the film's own frame size;
  - a fallback order when Commons has no object reference;
  - `--help` works on every script.
- **Docs:**
  - five contradictions removed;
  - `3d-engines.md` cut to rules (logs moved to `3d-kit-notes.md`);
  - "Writing your own" and a runnable `stage3d_starter.html`;
  - a capability index;
  - general laws lifted out of single-film notes.

### Visual system (2026-12-13 to 2026-12-18)
- `kit.detail` finish pass;
- `kit.airfield`;
- rain region and moving lamps;
- `kit.grain` measured from a reference;
- `kit.roomplate` generated room plates;
- image-generation policy and budgets;
- `window.filmShots` held to the shot plan.

### Earlier in this cycle (2026-11-28 to 2026-12-12)
- **Motion and moves:**
  - `explainer.js` (11 shot moves);
  - `promo.js` (20 moves);
  - `motionkit.js` (D3, simplex noise);
  - `moments.js`;
  - Stage3D `emit`, `portal`, motion blur and text-safe depth of field.
- **Real material:**
  - a measured macOS desktop (`sysui`);
  - `uikit` acting on real screens;
  - b-roll from Mixkit;
  - a tagged music and SFX library;
  - guided desktop-app recording.
- **Process:**
  - the classic per-beat pipeline frozen at tag `classic-frozen`;
  - a user profile;
  - register and truth checks;
  - a line sheet judged per sentence;
  - every frame size re-composed for its shape.
