"""Turn a deck, a PDF or a folder of pictures into frames/*.png + a skeleton storyboard.json.

A video is not pages: the user's own clips go into a film with `broll.py add <film_dir> <clip>...`. Whatever a folder
holds that is not read here is NAMED (stderr): a folder of photos and clips used to come in as its photos, exit 0, and
nobody learned the clips existed (2026-12-26)."""
import argparse, os, glob, re, shutil, subprocess, sys, tempfile
import fitz  # PyMuPDF
import _common
import storyboard as sb

HEIC = (".heic", ".heif")       # an iPhone's photos: read through macOS's own sips, since PIL cannot open them
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp") + (HEIC if shutil.which("sips") else ())
VIDEO_EXTS = (".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi")
CLIPS = "a video goes into a film as footage: python3 scripts/broll.py add <film_dir> <clip>..."


def _natkey(f):
    """Natural sort key so Slide1, Slide2, …, Slide10 order numerically (a plain lexical sort puts
    '10' before '2', silently mis-ordering a PowerPoint/Keynote 'Save as Pictures' export)."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", os.path.basename(f))]

MIN_PAGE_PX = 1920      # a page is rendered at least this many pixels along its long side: the frame's width, so a
                        # page is never magnified onto it (150 dpi drew a 10-inch page 1500 px wide, audit 2026-11-15)


def _render_pdf(pdf_path, frames_dir, dpi=150):
    doc = fitz.open(pdf_path)
    paths = []
    for i, page in enumerate(doc, 1):
        long_in = max(page.rect.width, page.rect.height) / 72.0
        pix = page.get_pixmap(dpi=max(dpi, int(-(-MIN_PAGE_PX // max(1e-6, long_in)))))
        out = os.path.join(frames_dir, f"{i:02d}.png")
        pix.save(out)
        paths.append(out)
    doc.close()
    return paths

def _pptx_to_pdf(pptx_path, workdir):
    soffice = _common.find_soffice()
    if soffice is None:
        raise RuntimeError("LibreOffice (soffice) not found; cannot convert .pptx")
    _common.run([soffice, "--headless", "--convert-to", "pdf",
                 "--outdir", workdir, pptx_path])
    stem = os.path.splitext(os.path.basename(pptx_path))[0]
    return os.path.join(workdir, stem + ".pdf")

def _pptx_notes(pptx_path):
    from pptx import Presentation
    notes = []
    for slide in Presentation(pptx_path).slides:
        # a HIDDEN slide is not in the PDF LibreOffice exports (its default leaves them out), so its note must not be
        # either — kept, every later slide was handed the note of the one before it (audit 2026-11-15)
        if slide._element.get("show") == "0":
            continue
        txt = ""
        if slide.has_notes_slide:
            txt = slide.notes_slide.notes_text_frame.text or ""
        notes.append(txt.strip())
    return notes

def unread(folder):
    """The files of `folder` that ingest does not read, clips first (hidden files left out)."""
    left = [f for f in sorted(os.listdir(folder)) if not f.startswith(".") and not f.lower().endswith(IMAGE_EXTS)]
    return sorted(left, key=lambda f: not f.lower().endswith(VIDEO_EXTS))


def _open_picture(src, wd):
    from PIL import Image
    if src.lower().endswith(HEIC):
        png = os.path.join(wd, "heic.png")
        r = subprocess.run(["sips", "-s", "format", "png", src, "--out", png], capture_output=True, text=True)
        if r.returncode or not os.path.isfile(png):
            raise ValueError("sips could not read %s: %s" % (src, (r.stderr or r.stdout).strip()[-300:]))
        src = png
    return Image.open(src)


def ingest(input_path, out_dir, dpi=150):
    frames_dir = os.path.join(out_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    notes = None

    if os.path.isdir(input_path):
        imgs = sorted((f for f in glob.glob(os.path.join(input_path, "*"))
                       if f.lower().endswith(IMAGE_EXTS)), key=_natkey)
        frame_paths = []
        from PIL import ImageOps
        with tempfile.TemporaryDirectory() as wd:
            for i, src in enumerate(imgs, 1):
                dst = os.path.join(frames_dir, f"{i:02d}.png")
                # decoded and written as the PNG its name says, UPRIGHT: a phone photo's EXIF orientation applied (copied
                # as bytes, a JPEG sat in a .png name and every portrait photo came in on its side)
                with _open_picture(src, wd) as im:
                    up = ImageOps.exif_transpose(im)
                    (up.convert("RGBA") if up.mode in ("P", "LA") else up.convert("RGB") if up.mode not in ("RGB", "RGBA") else up).save(dst, "PNG")
                frame_paths.append(dst)
    elif input_path.lower().endswith(".pdf"):
        frame_paths = _render_pdf(input_path, frames_dir, dpi)
    elif input_path.lower().endswith(".pptx"):
        with tempfile.TemporaryDirectory() as wd:
            pdf = _pptx_to_pdf(input_path, wd)
            frame_paths = _render_pdf(pdf, frames_dir, dpi)
        notes = _pptx_notes(input_path)
    elif input_path.lower().endswith(VIDEO_EXTS):
        raise ValueError(f"{input_path}: {CLIPS}")
    else:
        raise ValueError(f"unsupported input: {input_path}")

    if not frame_paths:
        clips = os.path.isdir(input_path) and any(f.lower().endswith(VIDEO_EXTS) for f in os.listdir(input_path))
        raise ValueError(f"no slides or pictures found in {input_path}" + (f"; {CLIPS}" if clips else ""))

    # the deck itself is recorded: dna_from_deck.py reads a pptx's theme (colours, fonts, master ground) to
    # derive the remotion tier's Design DNA, and it needs to know which file the frames came from
    data = sb.new_storyboard({"source": os.path.abspath(input_path)})
    for i, fp in enumerate(frame_paths, 1):
        note = notes[i - 1] if notes and i - 1 < len(notes) else ""
        rel = os.path.relpath(fp, out_dir)
        data["slides"].append(sb.new_slide(i, rel, narration="", notes=note))
    sb.save(data, os.path.join(out_dir, "storyboard.json"))
    return data

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("out_dir")
    ap.add_argument("--dpi", type=int, default=150)
    a = ap.parse_args()
    data = ingest(a.input, a.out_dir, a.dpi)
    print(f"Ingested {len(data['slides'])} slides -> {a.out_dir}/storyboard.json")
    for f in (unread(a.input) if os.path.isdir(a.input) else []):
        print("NOT READ  %s%s" % (f, ": " + CLIPS if f.lower().endswith(VIDEO_EXTS) else
                                  ": give a deck or a PDF by itself" if f.lower().endswith((".pdf", ".pptx")) else ""), file=sys.stderr)
    if any(s["notes"] for s in data["slides"]):
        print("Speaker notes found and stored in each slide's 'notes' field.")

if __name__ == "__main__":
    main()
