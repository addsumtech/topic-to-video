"""asset_fetch: 3D assets from sources whose licence is on record, the licence and credit written beside each file for
the film's credits, a refusal where no free licence is on record, and ranged reads of huge rasters (the astra trial,
2026-12-13: all of it was done by hand). The network is mocked."""
import io
import json
import os
import sys

import numpy as np
import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import asset_fetch as af  # noqa: E402

DL = "https://dl.polyhaven.org/file/ph-assets/"


def _web(monkeypatch, pages):
    """Serve `pages` {url: json-able or bytes}; any other URL is a test failure."""
    def get(url):
        assert url in pages, "unexpected request %s" % url
        v = pages[url]
        return v if isinstance(v, bytes) else json.dumps(v).encode()
    monkeypatch.setattr(af, "_fetch", get)


def test_poly_haven_hdri_and_texture_set_are_fetched_at_a_resolution_with_their_licence(tmp_path, monkeypatch):
    hdr = {r: {"hdr": {"url": DL + "HDRIs/hdr/%s/forest_slope_%s.hdr" % (r, r)}} for r in ("1k", "2k", "4k", "8k")}
    tex = {m: {r: {"jpg": {"url": DL + "Textures/jpg/%s/asphalt_02/asphalt_02_%s_%s.jpg" % (r, m, r)}}
               for r in ("1k", "2k", "4k")} for m in ("Diffuse", "Rough", "nor_gl", "Displacement", "AO")}
    pages = {af.PH + "/info/forest_slope": {"type": 0, "name": "Forest Slope", "authors": {"Andreas Mischok": "All"}},
             af.PH + "/files/forest_slope": {"hdri": hdr, "tonemapped": {}},
             af.PH + "/info/asphalt_02": {"type": 1, "name": "Asphalt 02", "authors": {"Rob Tuytel": "All"}},
             af.PH + "/files/asphalt_02": tex}
    for url in [hdr["2k"]["hdr"]["url"]] + [tex[m]["4k"]["jpg"]["url"] for m in ("Diffuse", "Rough", "nor_gl", "Displacement")]:
        pages[url] = b"x" * 2048
    _web(monkeypatch, pages)
    got = af.fetch(str(tmp_path), "polyhaven", ["forest_slope"], res="3k")        # 3k is not served: the 2k under it
    assert [os.path.relpath(p, tmp_path) for p in got] == ["assets/polyhaven/forest_slope/forest_slope_2k.hdr"]
    rec = json.load(open(got[0] + ".json"))
    assert (rec["license"], rec["artist"], rec["source"], rec["resolution"]) == (
        "CC0", "Andreas Mischok", "https://polyhaven.com/a/forest_slope", "2k")
    got = af.fetch(str(tmp_path), "polyhaven", ["asphalt_02"], res="8k")          # 8k is not served: the 4k under it
    assert sorted(os.path.basename(p) for p in got) == sorted(
        "asphalt_02_%s_4k.jpg" % m for m in ("Diffuse", "Rough", "nor_gl", "Displacement"))
    lines = af.credit_lines(str(tmp_path))                                      # one line per asset, not per file
    assert len(lines) == 2 and all("CC0 · Poly Haven" in ln for ln in lines), lines
    assert "Rob Tuytel" in lines[0] and "https://polyhaven.com/a/asphalt_02" in lines[0], lines


def test_a_source_or_an_asset_without_a_free_licence_on_record_is_refused_and_nothing_is_written(tmp_path, monkeypatch):
    k = af.KHRONOS
    _web(monkeypatch, {
        k + "DamagedHelmet/metadata.json": {"legal": [{"license": "CC-BY-4.0", "artist": "ctxwing"},
                                                      {"license": "CC-BY-NC-4.0", "artist": "theblueturtle_"}]},
        k + "Duck/metadata.json": {"legal": [{"license": "SCEA", "artist": "Sony"}]},
        k + "Avocado/metadata.json": {"legal": [{"license": "CC0-1.0", "artist": "Microsoft", "what": "Everything",
                                                 "licenseUrl": "../../LICENSES/CC0-1.0.txt"}]},
        k + "model-index.json": [{"name": "Avocado", "variants": {"glTF-Binary": "Avocado.glb"}}],
        k + "Avocado/glTF-Binary/Avocado.glb": b"g" * 4096,
        af.NASA_IMAGES + "?nasa_id=eso1": {"collection": {"items": [{"href": "c.json", "data": [
            {"title": "Kilonova", "description": "An artist's impression. Image credit: ESO/L. Calçada"}]}]}}})
    for src, args in (("khronos", ["DamagedHelmet"]), ("khronos", ["Duck"]), ("nasa-image", ["eso1"]),
                      ("sketchfab", ["anything"])):
        with pytest.raises(af.Refused):
            af.fetch(str(tmp_path), src, args)
    assert not (tmp_path / "assets").exists()
    assert af.main([str(tmp_path), "khronos", "Duck"]) == 1
    got = af.fetch(str(tmp_path), "khronos", ["Avocado"])
    rec = json.load(open(got[0] + ".json"))
    assert os.path.basename(got[0]) == "Avocado.glb" and rec["license"] == "CC0-1.0"
    assert rec["license_url"] == "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/main/LICENSES/CC0-1.0.txt"


def test_an_ambientcg_set_is_its_jpg_maps_out_of_the_zip_with_the_licence_and_creation_method(tmp_path, monkeypatch):
    import zipfile
    zb = io.BytesIO()
    with zipfile.ZipFile(zb, "w") as z:
        for f in ("Smear002_2K-JPG_Roughness.jpg", "Smear002_2K-JPG_NormalGL.jpg", "Smear002_2K-JPG_Color.jpg",
                  "Smear002_2K-JPG.blend", "Smear002_2K-JPG.usdc"):
            z.writestr(f, f.encode())
    dl = [{"attribute": "%s-%s" % (r, t), "downloadLink": "https://ambientcg.com/get?file=Smear002_%s-%s.zip" % (r, t)}
          for r in ("1K", "2K", "4K") for t in ("JPG", "PNG")]
    _web(monkeypatch, {
        af.ACG + "?id=Smear002&include=downloadData": {"foundAssets": [{
            "assetId": "Smear002", "displayName": "Smear 002", "creationMethod": "PBRApproximated",
            "maps": ["color", "normal", "roughness"],
            "downloadFolders": {"default": {"downloadFiletypeCategories": {"zip": {"downloads": dl}}}}}]},
        af.ACG + "?id=Nope&include=downloadData": {"foundAssets": []},
        "https://ambientcg.com/get?file=Smear002_2K-JPG.zip": zb.getvalue()})
    got = af.fetch(str(tmp_path), "ambientcg", ["Smear002"], res="3k")              # 3k is not served: the 2k under it
    assert sorted(os.path.basename(p) for p in got) == ["Smear002_2K-JPG_Color.jpg", "Smear002_2K-JPG_NormalGL.jpg",
                                                         "Smear002_2K-JPG_Roughness.jpg"], got    # never the .blend
    assert open(got[0], "rb").read() == os.path.basename(got[0]).encode()
    rec = json.load(open(got[0] + ".json"))
    assert (rec["license"], rec["source"], rec["creation_method"], rec["resolution"]) == (
        "CC0", "https://ambientcg.com/a/Smear002", "PBRApproximated", "2k")
    with pytest.raises(ValueError):
        af.fetch(str(tmp_path), "ambientcg", ["Nope"])


def _tiff(arr):
    b = io.BytesIO()
    Image.fromarray(arr).save(b, "TIFF")                         # uncompressed, in strips
    return b.getvalue()


def test_a_huge_raster_is_read_by_rows_over_http_ranges_only(tmp_path, monkeypatch):
    arr = (np.arange(400 * 300, dtype=np.uint32) % 65521).astype(np.uint16).reshape(400, 300)
    blob, asked = _tiff(arr), []
    url = "https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720/ldem_64_uint.tif"

    def rng(u, a, b):
        assert u == url and 0 <= a < b <= len(blob)
        asked.append(b - a)
        return blob[a:b]
    monkeypatch.setattr(af, "read_range", rng)
    _web(monkeypatch, {af.SVS + "4720": {"title": "CGI Moon Kit", "url": "http://svs.gsfc.nasa.gov/4720/",
                                         "credits": [{"role": "Visualizer", "people": [{"name": "Ernie Wright"}]}],
                                         "media_groups": [{"items": [{"type": "media", "instance": {
                                             "filename": "ldem_64_uint.tif", "url": url.replace("https", "http")}}]}]}})
    assert af.main([str(tmp_path), "svs", "4720", "ldem_64_uint.tif", "--rows", "150-290"]) == 0
    out = tmp_path / "assets" / "svs" / "4720" / "ldem_64_uint_rows150_290.npy"
    assert np.array_equal(np.load(out), arr[150:290])
    assert sum(asked) < 0.4 * len(blob), (sum(asked), len(blob))        # the rows and the header, not the file
    rec = json.load(open(str(out) + ".json"))
    assert rec["license"] == "Public domain (NASA)" and rec["rows"] == [150, 290] and "Ernie Wright" in rec["artist"]
    assert "NASA's Scientific Visualization Studio" in af.credit_lines(str(tmp_path))[0]
    compressed = io.BytesIO()
    Image.fromarray(arr).save(compressed, "TIFF", compression="tiff_lzw")
    with pytest.raises(ValueError, match="uncompressed"):
        af.tiff_rows(url, 0, 10, rng=lambda a, b: compressed.getvalue()[a:b])


def test_a_server_that_ignores_the_range_is_an_error_not_a_whole_download(monkeypatch):
    class Whole(io.BytesIO):
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(af.urllib.request, "urlopen", lambda req, timeout: Whole(b"x" * 100))
    with pytest.raises(ValueError, match="ignored the range"):
        af.read_range("https://example.org/big.tif", 0, 10)


def _si_record(usage, pack_usage="CC0"):
    """A Smithsonian Open Access record (the shape api.si.edu returned for edanmdm:nasm_A19700102000, 2026-12-16)."""
    res = lambda f, draco=False, units="cm": {  # noqa: E731
        "url": "https://3d-api.si.edu/content/document/3d_package:p1/resources/" + f, "filename": f,
        "title": "Hatch (Low resolution 3D mesh, glb, scale in %s)" % units, "name": "Hatch",
        "attributes": [{"UNITS": units, "FILE_TYPE": "glb", "DRACO_COMPRESSED": draco}]}
    return {"status": 200, "response": {"id": "ld1-1", "title": "Hatch, Crew, Apollo 11", "content": {
        "descriptiveNonRepeating": {
            "record_ID": "nasm_X", "data_source": "National Air and Space Museum", "metadata_usage": {"access": usage},
            "record_link": "http://n2t.net/ark:/65665/nvX",
            "online_media": {"media": [
                {"type": "Images", "usage": {"access": usage}, "content": "https://ids.si.edu/x"},
                {"type": "3d_voyager", "usage": {"access": pack_usage}, "content": "https://3d-api.si.edu/voyager/p1",
                 "resources": [res("hatch-150k-4096.glb"), res("hatch-100k-2048_draco.glb", draco=True),
                               res("hatch-full_resolution-obj.zip")]}]}}}}}


def test_a_smithsonian_model_is_fetched_only_when_cc0_with_its_units_in_the_record(tmp_path, monkeypatch):
    rec_url = lambda r: af.SI + r + "?api_key=DEMO_KEY"  # noqa: E731
    monkeypatch.delenv(af.SI_KEY, raising=False)
    _web(monkeypatch, {
        rec_url("edanmdm:nasm_X"): _si_record("CC0"),
        rec_url("edanmdm:nasm_R"): _si_record("Usage conditions apply"),
        rec_url("edanmdm:nasm_P"): _si_record("CC0", pack_usage="Usage conditions apply"),
        "https://3d-api.si.edu/content/document/3d_package:p1/resources/hatch-150k-4096.glb": b"glTF" + b"\0" * 64})
    for rid in ("edanmdm:nasm_R", "edanmdm:nasm_P"):                 # the record, or its 3D package, is not CC0
        with pytest.raises(af.Refused, match="not CC0"):
            af.fetch(str(tmp_path), "smithsonian", [rid])
    assert af.main([str(tmp_path), "smithsonian", "edanmdm:nasm_R"]) == 1
    assert not (tmp_path / "assets").exists()
    with pytest.raises(ValueError, match="hatch-150k-4096.glb"):     # the Draco copy is never offered
        af.fetch(str(tmp_path), "smithsonian", ["edanmdm:nasm_X", "hatch-100k-2048_draco.glb"])
    got = af.fetch(str(tmp_path), "smithsonian", ["edanmdm:nasm_X"])
    assert [os.path.basename(p) for p in got] == ["hatch-150k-4096.glb"]
    rec = json.load(open(got[0] + ".json"))
    assert (rec["license"], rec["units"], rec["source"], rec["artist"]) == (
        "CC0", "cm", "http://n2t.net/ark:/65665/nvX", "National Air and Space Museum")
    assert "CC0 · Smithsonian Open Access" in af.credit_lines(str(tmp_path))[0]


def test_a_page_of_an_old_magazine_is_public_domain_by_its_date_and_a_newer_one_is_refused(tmp_path, monkeypatch):
    import datetime
    page = io.BytesIO()
    Image.new("RGB", (60, 90), "white").save(page, "JPEG")
    item = "sim_cosmopolitan_1890-04_8_6"
    pages = {af.IA + "metadata/%s/metadata" % item: {"result": {"title": "The Cosmopolitan 1890-04", "date": "1890-04"}},
             af.IA + "metadata/new/metadata": {"result": {"title": "New", "date": "1995"}},
             af.IA + "metadata/none/metadata": {}}
    for n in (57, 58):
        pages[af.IA + "download/%s/page/n%d_small.jpg" % (item, n)] = page.getvalue()
    pages[af.IA + "download/%s/page/n58.jpg" % item] = page.getvalue()
    _web(monkeypatch, pages)
    one = af.fetch(str(tmp_path), "archive", [item, "58"])
    rec = json.load(open(one[0] + ".json"))
    assert rec["license"] == "Public domain (published 1890)" and rec["source"].endswith("/page/n58")
    sheet = af.fetch(str(tmp_path), "archive", [item, "57-58"])
    assert Image.open(sheet[0]).size == (600, 444) and json.load(open(sheet[0] + ".json"))["pages"] == [57, 58]
    with pytest.raises(af.Refused, match="dated 1995"):
        af.fetch(str(tmp_path), "archive", ["new", "3"])
    with pytest.raises(ValueError, match="no item"):
        af.fetch(str(tmp_path), "archive", ["none", "3"])
    for date, year in (("c.1885", "1885"), ("[1890?]", "1890"), ("1885-1890", "1890")):     # as catalogues write them
        pages[af.IA + "metadata/%s/metadata" % year] = {"result": {"title": "T", "date": date}}
        assert af.archive(year, "1")[0]["license"] == "Public domain (published %s)" % year
    # 95 full years: what was published in 1930 is free from 1 January 2026
    pages[af.IA + "metadata/edge/metadata"] = {"result": {"title": "Edge", "date": "1930"}}
    af.archive("edge", "1", datetime.date(2026, 1, 1))
    with pytest.raises(af.Refused):
        af.archive("edge", "1", datetime.date(2025, 12, 31))


def test_the_archive_is_searched_for_old_texts_and_a_text_for_its_pages(tmp_path, monkeypatch, capsys):
    import gzip
    item, text = "cat_1884", ["", "Pencils, red and blue", "Lamps", "red\nand  blue, Red and Blue"]
    index, at = [], 0
    for p in text:
        index.append([at, at + len(p), 0, 0])
        at += len(p)
    d = af.IA + "download/%s/" % item
    _web(monkeypatch, {
        af.IA + "metadata/%s/files" % item: {"result": [{"name": "A cat_hocr_searchtext.txt.gz"}, {"name": "A cat_hocr_pageindex.json.gz"}]},
        d + "A%20cat_hocr_searchtext.txt.gz": gzip.compress("".join(text).encode()),
        d + "A%20cat_hocr_pageindex.json.gz": gzip.compress(json.dumps(index).encode()),
        af.IA + "metadata/scan/files": {"result": [{"name": "scan.pdf"}]}})
    assert af.archive_pages(item, "Red and blue") == [(3, 2), (1, 1)]
    with pytest.raises(ValueError, match="no searchable text"):
        af.archive_pages("scan", "lamp")
    assert af.main([str(tmp_path), "archive", item, "red and blue"]) == 0
    assert "page 3  x2" in capsys.readouterr().out and not (tmp_path / "assets").exists()
    asked = []
    monkeypatch.setattr(af, "_json", lambda u: asked.append(u) or {"response": {"numFound": 1, "docs": [
        {"year": 1884, "imagecount": 120, "identifier": item, "title": "Catalogue of Pencils"}]}})
    assert af.main([str(tmp_path), "archive", "catalogue pencils"]) == 0
    assert "%s  Catalogue of Pencils" % item in capsys.readouterr().out
    assert "TO+%d" % af._last_free_year() in asked[0]


def test_a_typeface_comes_with_its_licence_text(tmp_path, monkeypatch):
    import urllib.error
    pb = b'name: "Old Standard TT"\ndesigner: "Alexey Kryukov"\nfonts {\n  filename: "OldStandard-Regular.ttf"\n}\n'
    web = {af.GF + "ofl/oldstandardtt/METADATA.pb": pb, af.GF + "ofl/oldstandardtt/OldStandard-Regular.ttf": b"f" * 10,
           af.GF + "ofl/oldstandardtt/OFL.txt": b"SIL OPEN FONT LICENSE"}

    def get(url):
        if url not in web:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return web[url]
    monkeypatch.setattr(af, "_fetch", get)
    got = af.fetch(str(tmp_path), "font", ["Old Standard TT"])
    assert [os.path.basename(p) for p in got] == ["OldStandard-Regular.ttf", "OFL.txt"]
    assert json.load(open(got[0] + ".json"))["license"] == "SIL Open Font License 1.1"
    with pytest.raises(ValueError, match="no family"):
        af.fetch(str(tmp_path), "font", ["Helvetica Neue"])
