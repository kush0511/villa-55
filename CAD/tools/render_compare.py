"""
Render each DXF (its A3 paper-space layout and its model space) with ezdxf and compare the
layout render against the original PDF page.

Usage:  python render_compare.py <plans.pdf> <cad_dir> [page numbers...]
Writes  <cad_dir>/preview/<sheet>_plot.png  (plot of the DXF's A3 layout, 150 dpi)
        <cad_dir>/preview/<sheet>_compare.png  (original | rebuilt | difference)
"""
import os
import pathlib
import sys

import ezdxf
import numpy as np
import pymupdf
from ezdxf.addons.drawing import Frontend, RenderContext, config, layout
from ezdxf.addons.drawing import pymupdf as pmb
from PIL import Image, ImageChops, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from pdf_to_dxf import SHEETS  # noqa: E402

DPI = 110


def _patch_image_order():
    """ezdxf's PyMuPDF backend inserts raster images below all vector content.  Flush the
    vector content before every image so the plot keeps the DXF draw order (as AutoCAD does)."""
    cls = pmb.PyMuPdfRenderBackend
    if getattr(cls, "_order_patched", False):
        return
    orig = cls.draw_image

    def draw_image(self, image_data, properties):
        self.content_shape.commit()
        self.content_shape = self.page.new_shape()
        orig(self, image_data, properties)

    cls.draw_image = draw_image
    cls._order_patched = True


_patch_image_order()


def _patch_image_frame():
    """The DXF has IMAGEFRAME = 0 (frames hidden in AutoCAD); ezdxf always outlines images."""
    if getattr(Frontend, "_frame_patched", False):
        return
    orig = Frontend.draw_image_entity

    def draw_image_entity(self, entity, properties):
        keep = self.pipeline.draw_solid_lines
        self.pipeline.draw_solid_lines = lambda *a, **k: None
        try:
            orig(self, entity, properties)
        finally:
            self.pipeline.draw_solid_lines = keep

    Frontend.draw_image_entity = draw_image_entity
    Frontend._frame_patched = True


_patch_image_frame()


def render_layout(doc, layout_name, w_mm, h_mm):
    backend = pmb.PyMuPdfBackend()
    cfg = config.Configuration(
        background_policy=config.BackgroundPolicy.WHITE,
        color_policy=config.ColorPolicy.COLOR,
        lineweight_policy=config.LineweightPolicy.ABSOLUTE,
        lineweight_scaling=1.0,
        min_lineweight=0.05,
        hatch_policy=config.HatchPolicy.NORMAL,
        image_policy=config.ImagePolicy.DISPLAY,
    )
    ctx = RenderContext(doc)
    Frontend(ctx, backend, config=cfg).draw_layout(doc.paperspace(layout_name), finalize=True)
    page = layout.Page(w_mm, h_mm, layout.Units.mm, margins=layout.Margins.all(0))
    settings = layout.Settings(fit_page=False, scale=1)
    return backend, page, settings


def render_layout_mpl(doc, layout_name, w_mm, h_mm, out_png):
    """matplotlib backend: slower, but keeps raster images in true draw order."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

    fig = plt.figure(figsize=(w_mm / 25.4, h_mm / 25.4), dpi=DPI)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_axis_off()
    cfg = config.Configuration(
        background_policy=config.BackgroundPolicy.WHITE,
        color_policy=config.ColorPolicy.COLOR,
        lineweight_policy=config.LineweightPolicy.ABSOLUTE,
        min_lineweight=0.05,
        image_policy=config.ImagePolicy.DISPLAY,
    )
    backend = MatplotlibBackend(ax, adjust_figure=False)
    Frontend(RenderContext(doc), backend, config=cfg).draw_layout(
        doc.paperspace(layout_name), finalize=True)
    ax.set_xlim(0, w_mm)
    ax.set_ylim(0, h_mm)
    ax.set_aspect("equal")
    fig.savefig(out_png, dpi=DPI, facecolor="white")
    plt.close(fig)
    im = Image.open(out_png).convert("RGB")
    return im


def main():
    pdf_path, cad_dir = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
    only = set(int(a) for a in sys.argv[3:]) if len(sys.argv) > 3 else None
    prev = cad_dir / "preview"
    prev.mkdir(exist_ok=True)
    pdf = pymupdf.open(pdf_path)
    os.chdir(cad_dir)  # image paths in the DXF are relative
    for page_no, name, title in SHEETS:
        if only is not None and page_no not in only:
            continue
        doc = ezdxf.readfile(cad_dir / f"{name}.dxf")
        pg = pdf[page_no]
        w_mm, h_mm = pg.rect.width * 25.4 / 72, pg.rect.height * 25.4 / 72
        backend, page, settings = render_layout(doc, "A3 SHEET", w_mm, h_mm)
        tmp = prev / f"_{name}_tmp.pdf"
        tmp.write_bytes(backend.get_pdf_bytes(page, settings=settings))
        rdoc = pymupdf.open(tmp)
        rebuilt = rdoc[0].get_pixmap(dpi=DPI)
        rdoc[0].get_pixmap(dpi=150).save(prev / f"{name}_plot.png")  # plot of the DXF layout
        rdoc.close()
        tmp.unlink()
        orig = pg.get_pixmap(dpi=DPI)
        a = Image.frombytes("RGB", (orig.width, orig.height), orig.samples)
        b = Image.frombytes("RGB", (rebuilt.width, rebuilt.height), rebuilt.samples)
        if b.size != a.size:
            b = b.resize(a.size)
        diff = ImageChops.difference(a, b).convert("L")
        arr = np.asarray(diff)
        changed = (arr > 60).mean() * 100
        mean = arr.mean()
        vis = Image.eval(diff, lambda v: 255 - min(255, v * 3)).convert("RGB")
        strip = Image.new("RGB", (a.width * 3 + 40, a.height + 50), "white")
        for i, im in enumerate((a, b, vis)):
            strip.paste(im, (i * (a.width + 20), 50))
        dr = ImageDraw.Draw(strip)
        try:
            f = ImageFont.truetype("arial.ttf", 28)
        except OSError:
            f = None
        for i, lbl in enumerate(("ORIGINAL PDF", "REBUILT DXF (layout plot)",
                                 f"DIFFERENCE  ({changed:.2f}% px differ)")):
            dr.text((i * (a.width + 20) + 10, 10), lbl, fill="black", font=f)
        strip.save(prev / f"{name}_compare.png")
        print(f"{name}: mean abs diff {mean:.2f}/255, pixels differing >60: {changed:.2f}%")


if __name__ == "__main__":
    main()
