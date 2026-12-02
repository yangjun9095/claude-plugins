"""Reusable PPTX generation helpers for Claude Code generate-slides skill.

Provides a clean, minimal slide style (16:9 widescreen) with configurable
typography, colors, and layout via YAML. All functions operate on a
python-pptx Presentation object.

Default style profile: Y.J. Kim's exemplar decks (2024-2025):
- Font: Avenir Light (body/titles), PT Mono (code)
- Colors: Black text, single blue (#036DEA) accent, no colored boxes
- Bold: Never — hierarchy through font size and spacing only
- Title position: top-aligned (~0.15")
- Font sizes: title 28pt, subtitle 22pt, body 22pt, footnote 14pt

Override the default by calling ``load_style("path/to/slide-style.yaml")``.
Partial YAML files are supported — only specified keys override the defaults.

Usage from a generated script:

    from pptx_helpers import *

    prs = new_presentation()
    slide = add_blank_slide(prs)
    add_slide_title(slide, "My Title", subtitle="Optional subtitle")
    add_bullets(slide, LEFT_MARGIN, Inches(1.5), CONTENT_W, Inches(4.0), [
        ("Key term: ", "rest of the bullet"),
        "Simple bullet text",
    ])
    prs.save("output.pptx")
"""

import subprocess
import sys
from io import BytesIO
from pathlib import Path

try:
    from pptx import Presentation
except ImportError:
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "python-pptx", "-q"],
        stdout=subprocess.DEVNULL,
    )
    from pptx import Presentation

from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn

try:
    import yaml as _yaml
except ImportError:
    _yaml = None

# ============================================================================
# Style System — Hardcoded Defaults (YJK Minimal)
# ============================================================================

# These are the compile-time defaults. They are overwritten by load_style()
# at module import time (bottom of file) from the bundled YAML, and can be
# overwritten again by a project-specific YAML via load_style(path).

_HARDCODED_DEFAULTS = {
    "template": {
        "path": None,
        "source": "",
        "title_layout": None,
        "section_layout": None,
        "content_layout": None,
    },
    "typography": {
        "body_font": "Avenir Light",
        "code_font": "PT Mono",
        "title_size": 28,
        "subtitle_size": 22,
        "body_size": 22,
        "footnote_size": 14,
        "table_size": 16,
        "code_size": 12,
    },
    "colors": {
        "accent": "#036DEA",
        "positive": "#059669",
        "negative": "#DC2626",
        "grey": "#6B7280",
        "table_header": "#F5F5F5",
    },
    "layout": {
        "left_margin": 0.8,
        "top_margin": 1.2,
        "content_width": 11.7,
        "title_top": 0.15,
        "accent_line_top": 1.05,
    },
    "style": {
        "use_bold": False,
        "title_slide_bg": "white",
        "bullet_emphasis": "accent",
        "callout_bg": "white",
    },
}

# ============================================================================
# Color Palette — intentionally minimal (updated by load_style)
# ============================================================================
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BLACK = RGBColor(0x00, 0x00, 0x00)
BLUE = RGBColor(0x03, 0x6D, 0xEA)          # primary accent (#036DEA)
GREEN = RGBColor(0x05, 0x96, 0x69)          # positive values
RED = RGBColor(0xDC, 0x26, 0x26)            # negative values
GREY = RGBColor(0x6B, 0x72, 0x80)           # secondary text / footnotes
LIGHT_GREY = RGBColor(0xF5, 0xF5, 0xF5)    # table header bg
TABLE_BORDER = RGBColor(0xD1, 0xD5, 0xDB)

# ============================================================================
# Layout Constants (16:9 widescreen, standard PPTX — updated by load_style)
# ============================================================================
SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
LEFT_MARGIN = Inches(0.8)
TOP_MARGIN = Inches(1.2)           # content starts below title + accent
CONTENT_W = Inches(11.7)
TITLE_TOP = Inches(0.15)
ACCENT_LINE_TOP = Inches(1.05)

# ============================================================================
# Typography (updated by load_style)
# ============================================================================
FONT_NAME = "Avenir Light"
CODE_FONT = "PT Mono"

# Font sizes (scaled for 13.333" wide canvas)
TITLE_SIZE = 28
SUBTITLE_SIZE = 22
BODY_SIZE = 22
FOOTNOTE_SIZE = 14
TABLE_SIZE = 16
CODE_SIZE = 12

# ============================================================================
# Style Flags (updated by load_style)
# ============================================================================
USE_BOLD = False
TITLE_SLIDE_BG = "white"
BULLET_EMPHASIS = "accent"
CALLOUT_BG = "white"


# ============================================================================
# Style Loading
# ============================================================================

def _hex_to_rgb(hex_str):
    """Convert a hex color string like '#036DEA' to an RGBColor."""
    h = hex_str.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _deep_merge(base, override):
    """Recursively merge *override* into a copy of *base*."""
    merged = dict(base)
    for k, v in override.items():
        if k in merged and isinstance(merged[k], dict) and isinstance(v, dict):
            merged[k] = _deep_merge(merged[k], v)
        else:
            merged[k] = v
    return merged


def load_style(yaml_path=None):
    """Load style configuration from a YAML file and update module globals.

    Args:
        yaml_path: Path to a ``slide-style.yaml`` file. If *None*, loads the
            bundled ``slide-style-default.yaml`` from this module's directory.

    The YAML is deep-merged with the hardcoded defaults so that partial
    overrides work — only the keys you specify are changed.  If PyYAML is not
    installed and no *yaml_path* is given, the hardcoded defaults are used
    silently.  If a *yaml_path* is given but PyYAML is missing, a warning is
    printed.
    """
    global WHITE, BLACK, BLUE, GREEN, RED, GREY, LIGHT_GREY, TABLE_BORDER
    global SLIDE_W, SLIDE_H, LEFT_MARGIN, TOP_MARGIN, CONTENT_W
    global TITLE_TOP, ACCENT_LINE_TOP
    global FONT_NAME, CODE_FONT
    global TITLE_SIZE, SUBTITLE_SIZE, BODY_SIZE, FOOTNOTE_SIZE, TABLE_SIZE, CODE_SIZE
    global USE_BOLD, TITLE_SLIDE_BG, BULLET_EMPHASIS, CALLOUT_BG
    global TEMPLATE_PATH, TEMPLATE_SOURCE, TITLE_LAYOUT, SECTION_LAYOUT, CONTENT_LAYOUT

    cfg = dict(_HARDCODED_DEFAULTS)

    # --- Resolve YAML path ------------------------------------------------
    if yaml_path is None:
        yaml_path = Path(__file__).parent / "slide-style-default.yaml"
    else:
        yaml_path = Path(yaml_path)

    # --- Load and merge ---------------------------------------------------
    if yaml_path.exists():
        if _yaml is None:
            if yaml_path.name != "slide-style-default.yaml":
                print(f"WARNING: PyYAML not installed — cannot load {yaml_path}. "
                      "Using hardcoded defaults. Install with: pip install pyyaml")
            # Fall through: use hardcoded defaults
        else:
            with open(yaml_path) as f:
                user_cfg = _yaml.safe_load(f) or {}
            cfg = _deep_merge(cfg, user_cfg)

    # --- Apply: Typography ------------------------------------------------
    typo = cfg["typography"]
    FONT_NAME = typo["body_font"]
    CODE_FONT = typo["code_font"]
    TITLE_SIZE = int(typo["title_size"])
    SUBTITLE_SIZE = int(typo["subtitle_size"])
    BODY_SIZE = int(typo["body_size"])
    FOOTNOTE_SIZE = int(typo["footnote_size"])
    TABLE_SIZE = int(typo["table_size"])
    CODE_SIZE = int(typo["code_size"])

    # --- Apply: Colors ----------------------------------------------------
    colors = cfg["colors"]
    BLUE = _hex_to_rgb(colors["accent"])
    GREEN = _hex_to_rgb(colors["positive"])
    RED = _hex_to_rgb(colors["negative"])
    GREY = _hex_to_rgb(colors["grey"])
    LIGHT_GREY = _hex_to_rgb(colors["table_header"])
    # WHITE, BLACK, TABLE_BORDER are structural — not overridable

    # --- Apply: Layout ----------------------------------------------------
    layout = cfg["layout"]
    LEFT_MARGIN = Inches(float(layout["left_margin"]))
    TOP_MARGIN = Inches(float(layout["top_margin"]))
    CONTENT_W = Inches(float(layout["content_width"]))
    TITLE_TOP = Inches(float(layout["title_top"]))
    ACCENT_LINE_TOP = Inches(float(layout["accent_line_top"]))

    # --- Apply: Style flags -----------------------------------------------
    style = cfg["style"]
    USE_BOLD = bool(style["use_bold"])
    TITLE_SLIDE_BG = str(style["title_slide_bg"]).lower()
    BULLET_EMPHASIS = str(style["bullet_emphasis"]).lower()
    CALLOUT_BG = str(style["callout_bg"]).lower()

    template = cfg["template"]
    TEMPLATE_PATH = Path(template["path"]).expanduser() if template["path"] else None
    TEMPLATE_SOURCE = template["source"]
    TITLE_LAYOUT = template["title_layout"]
    SECTION_LAYOUT = template["section_layout"]
    CONTENT_LAYOUT = template["content_layout"]


# ============================================================================
# Presentation & Slide Setup
# ============================================================================

def new_presentation():
    """Create a presentation on the authoring canvas."""
    template_path = TEMPLATE_PATH
    if template_path is not None and not template_path.is_file():
        print(f"WARNING: slide template not found: {template_path}. "
              f"Get it from {TEMPLATE_SOURCE} and save it at that path. "
              "Building the deck without the template.")
        template_path = None
    prs = Presentation(str(template_path)) if template_path is not None else Presentation()
    if template_path is not None:
        layouts = [layout for master in prs.slide_masters for layout in master.slide_layouts]
        selected = {}
        for role, name, index in (("title", TITLE_LAYOUT, 0),
                                  ("section", SECTION_LAYOUT, 2),
                                  ("content", CONTENT_LAYOUT, 6)):
            if name is None:
                selected[role] = layouts[min(index, len(layouts) - 1)]
                continue
            selected[role] = next((layout for layout in layouts if layout.name == name), None)
            if selected[role] is None:
                raise SystemExit(f"Slide layout {name!r} not found. Available layouts: "
                                 + ", ".join(layout.name for layout in layouts))
        for slide_id in list(prs.slides._sldIdLst):
            prs.part.drop_rel(slide_id.rId)
            prs.slides._sldIdLst.remove(slide_id)
        native_size = (prs.slide_width, prs.slide_height)
        canvas_size = (SLIDE_W, SLIDE_H)
        prs.part._template_layouts = selected
        prs.part._template_native = native_size
        prs.save = lambda file: _save_template(prs, file, native_size, canvas_size)
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    return prs


def add_blank_slide(prs):
    """Add a blank slide to the presentation."""
    layouts = getattr(prs.part, "_template_layouts", None)
    layout = layouts["content"] if layouts else prs.slide_layouts[6]
    return prs.slides.add_slide(layout)


def _scale_slide(slide, fx, fy):
    """Scale explicit slide lengths and preserve layout inheritance."""
    fs = min(fx, fy)
    rules = {
        "off": {"x": fx, "y": fy},
        "ext": {"cx": fx, "cy": fy},
        "chOff": {"x": fx, "y": fy},
        "chExt": {"cx": fx, "cy": fy},
        "ln": {"w": fs},
        "bodyPr": {"lIns": fx, "rIns": fx, "tIns": fy, "bIns": fy},
        "tcPr": {"marL": fx, "marR": fx, "marT": fy, "marB": fy},
        "gridCol": {"w": fx},
        "tr": {"h": fy},
        "rPr": {"sz": fs, "spc": fs, "kern": fs},
        "defRPr": {"sz": fs, "spc": fs, "kern": fs},
        "endParaRPr": {"sz": fs, "spc": fs, "kern": fs},
        "spcPts": {"val": fs},
        "buSzPts": {"val": fs},
        "pPr": {"marL": fx, "indent": fx},
    }
    rules = {qn("a:" + tag): attrs for tag, attrs in rules.items()}
    for shape in list(slide.placeholders):
        has_text = shape.has_text_frame and bool(shape.text_frame.text.strip())
        has_picture = bool(shape.element.xpath(".//a:blip"))
        if not has_text and not has_picture:
            shape.element.getparent().remove(shape.element)
    for body in slide.element.xpath(".//p:sp[not(p:nvSpPr/p:nvPr/p:ph)]/p:txBody/a:bodyPr"):
        for attr, default in (("lIns", 91440), ("rIns", 91440),
                              ("tIns", 45720), ("bIns", 45720)):
            if body.get(attr) is None:
                body.set(attr, str(default))
    for cell in slide.element.xpath(".//a:tc"):
        props = cell.get_or_add_tcPr()
        for attr, default in (("marL", 91440), ("marR", 91440),
                              ("marT", 45720), ("marB", 45720)):
            if props.get(attr) is None:
                props.set(attr, str(default))
    for element in slide.element.iter():
        for attr, factor in rules.get(element.tag, {}).items():
            value = element.get(attr)
            if value is not None:
                element.set(attr, str(round(int(value) * factor)))


def _save_template(prs, file, native_size, canvas_size):
    """Save a scaled copy and leave the authoring deck unchanged."""
    buffer = BytesIO()
    type(prs).save(prs, buffer)
    buffer.seek(0)
    copy = Presentation(buffer)
    copy.slide_width, copy.slide_height = native_size
    fx = native_size[0] / canvas_size[0]
    fy = native_size[1] / canvas_size[1]
    for slide in copy.slides:
        _scale_slide(slide, fx, fy)
    used_layouts = {slide.slide_layout.part for slide in copy.slides}
    for master in copy.slide_masters:
        for layout_id in list(master.slide_layouts._sldLayoutIdLst):
            part = master.part.related_part(layout_id.rId)
            if part not in used_layouts and part.slide_layout.element.xpath(".//p:pic"):
                master.slide_layouts._sldLayoutIdLst.remove(layout_id)
                master.part.drop_rel(layout_id.rId)
    copy.save(file)


def _template_layouts(slide):
    """Return template layouts for the slide's presentation."""
    return getattr(slide.part.package.presentation_part, "_template_layouts", None)


def _switch_template_layout(slide, layout):
    """Change the layout and let the title inherit its geometry."""
    for rel in list(slide.part.rels.values()):
        if rel.reltype == RT.SLIDE_LAYOUT:
            slide.part.drop_rel(rel.rId)
    slide.part.relate_to(layout.part, RT.SLIDE_LAYOUT)
    title = slide.shapes.title
    if title is not None:
        title.element.getparent().remove(title.element)
    for placeholder in layout.placeholders:
        if placeholder.placeholder_format.idx == 0:
            slide.shapes.clone_placeholder(placeholder)
            break
    return slide.shapes.title


def _write_placeholder_title(placeholder, text, size):
    """Write one title run and inherit the layout color."""
    frame = placeholder.text_frame
    frame.clear()
    run = frame.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = USE_BOLD
    run.font.name = FONT_NAME


def set_slide_bg(slide, color):
    """Set solid background color for a slide."""
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


# ============================================================================
# Text Primitives
# ============================================================================

def add_textbox(slide, left, top, width, height, text, font_size=None,
                bold=False, color=BLACK, alignment=PP_ALIGN.LEFT,
                font_name=None, line_spacing=1.15):
    """Add a simple single-run text box."""
    if font_size is None:
        font_size = BODY_SIZE
    if font_name is None:
        font_name = FONT_NAME
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(font_size)
    p.font.bold = bold
    p.font.color.rgb = color
    p.font.name = font_name
    p.alignment = alignment
    p.space_after = Pt(0)
    if line_spacing != 1.0:
        p.line_spacing = Pt(font_size * line_spacing)
    return txBox


def add_rich_textbox(slide, left, top, width, height, paragraphs_data,
                     font_name=None, line_spacing=1.15):
    """Add a text box with multiple paragraphs, each with multiple styled runs.

    paragraphs_data: list of dicts, each with:
        - runs: list of dicts {text, font_size, bold, color, italic}
        - alignment: PP_ALIGN (default LEFT)
        - space_after: Pt value (default 4)
        - bullet: bool (prepend bullet character)
        - indent: bool (indent the paragraph)
        - level: int (indentation level)
    """
    if font_name is None:
        font_name = FONT_NAME
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True

    for i, pdata in enumerate(paragraphs_data):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = pdata.get("alignment", PP_ALIGN.LEFT)
        p.space_after = pdata.get("space_after", Pt(4))

        if pdata.get("indent"):
            p.level = pdata.get("level", 1)

        # Prepend bullet character to first run if requested
        runs_data = list(pdata.get("runs", []))
        if pdata.get("bullet") and runs_data:
            runs_data[0] = dict(runs_data[0])
            runs_data[0]["text"] = "\u2022  " + runs_data[0]["text"]

        for rdata in runs_data:
            run = p.add_run()
            run.text = rdata.get("text", "")
            run.font.size = Pt(rdata.get("font_size", BODY_SIZE))
            run.font.bold = rdata.get("bold", False)
            run.font.italic = rdata.get("italic", False)
            run.font.color.rgb = rdata.get("color", BLACK)
            run.font.name = font_name

        if line_spacing != 1.0:
            fs = runs_data[0].get("font_size", BODY_SIZE) if runs_data else BODY_SIZE
            p.line_spacing = Pt(fs * line_spacing)

    return txBox


# ============================================================================
# Slide Components
# ============================================================================

def add_slide_title(slide, title, subtitle=None, color=BLACK):
    """Add a title (and optional subtitle) to a content slide.

    Title sits flush near the top for maximum content area.
    Respects USE_BOLD style flag.
    """
    placeholder = slide.shapes.title
    if placeholder is not None:
        _write_placeholder_title(placeholder, title, TITLE_SIZE)
        if subtitle:
            # Shorten the title box so that it ends where the subtitle starts.
            # The layout gives the box in template units. Convert them to the canvas.
            native = getattr(slide.part.package.presentation_part, "_template_native", None)
            sx = SLIDE_W / native[0] if native else 1.0
            sy = SLIDE_H / native[1] if native else 1.0
            left = int(placeholder.left * sx)
            top = int(placeholder.top * sy)
            width = int(placeholder.width * sx)
            placeholder.left, placeholder.top, placeholder.width = left, top, width
            placeholder.height = max(Inches(1.0) - top, Inches(0.3))
            add_textbox(slide, LEFT_MARGIN, Inches(1.0), CONTENT_W, Inches(0.4),
                        subtitle, font_size=SUBTITLE_SIZE, color=GREY, bold=False)
        return
    add_textbox(slide, LEFT_MARGIN, TITLE_TOP, CONTENT_W, Inches(0.65),
                title, font_size=TITLE_SIZE, bold=USE_BOLD, color=color)
    if subtitle:
        add_textbox(slide, LEFT_MARGIN, Inches(0.75), CONTENT_W, Inches(0.4),
                    subtitle, font_size=SUBTITLE_SIZE, color=GREY, bold=False)


def add_accent_line(slide, left=None, top=None, width=Inches(4.0),
                    color=None):
    """Add a thin horizontal accent line (default: below title)."""
    left = left or LEFT_MARGIN
    top = top or ACCENT_LINE_TOP
    color = color or BLUE
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, Pt(2))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    return shape


def add_figure(slide, fig_path, left, top, width=None, height=None):
    """Add an image, clamping to slide bounds so it never overflows.

    Returns the picture shape, or None if the file is missing.  If the
    requested (or native) size would extend past the right or bottom edge
    of the slide, the image is proportionally scaled down to fit.
    """
    fig_path = Path(fig_path)
    if not fig_path.exists():
        print(f"WARNING: Figure not found: {fig_path}")
        return None

    kwargs = {}
    if width:
        kwargs["width"] = width
    if height:
        kwargs["height"] = height

    pic = slide.shapes.add_picture(str(fig_path), left, top, **kwargs)

    # --- Clamp to slide bounds --------------------------------------------
    max_w = SLIDE_W - left
    max_h = SLIDE_H - top
    need_scale = False
    scale = 1.0

    if pic.width > max_w:
        scale = min(scale, max_w / pic.width)
        need_scale = True
    if pic.height > max_h:
        scale = min(scale, max_h / pic.height)
        need_scale = True

    if need_scale:
        pic.width = int(pic.width * scale)
        pic.height = int(pic.height * scale)

    return pic


def add_code_box(slide, left, top, width, height, text, font_size=None):
    """Add a monospace text box with light grey background."""
    if font_size is None:
        font_size = CODE_SIZE
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor(0xF8, 0xFA, 0xFC)
    shape.line.color.rgb = RGBColor(0xE5, 0xE7, 0xEB)
    shape.line.width = Pt(1)

    tf = shape.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.2)
    tf.margin_right = Inches(0.2)
    tf.margin_top = Inches(0.15)
    tf.margin_bottom = Inches(0.15)

    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.font.size = Pt(font_size)
        p.font.name = CODE_FONT
        p.font.color.rgb = RGBColor(0x37, 0x41, 0x51)
        p.space_after = Pt(0)
        p.space_before = Pt(0)
        p.line_spacing = Pt(font_size * 1.3)

    return shape


def add_callout_box(slide, left, top, width, height, label, text,
                    label_color=None, text_color=BLACK, font_size=20):
    """Add a callout/takeaway box.

    Respects CALLOUT_BG style flag:
    - "white": white fill + thin grey border (default, clean)
    - "accent": light accent-tinted fill + accent border
    """
    label_color = label_color or BLUE
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    shape.fill.solid()

    if CALLOUT_BG == "accent":
        # Light tint of accent color (mix ~10% accent with white)
        r = min(255, 0xF0 + (label_color[0] >> 4))
        g = min(255, 0xF0 + (label_color[1] >> 4))
        b = min(255, 0xF0 + (label_color[2] >> 4))
        shape.fill.fore_color.rgb = RGBColor(r, g, b)
        shape.line.color.rgb = label_color
        shape.line.width = Pt(1.5)
    else:
        # Default: white + thin grey border
        shape.fill.fore_color.rgb = WHITE
        shape.line.color.rgb = RGBColor(0xE5, 0xE7, 0xEB)
        shape.line.width = Pt(1)

    tf = shape.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.3)
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = label
    run.font.size = Pt(font_size)
    run.font.color.rgb = label_color
    run.font.name = FONT_NAME
    run.font.bold = False
    run = p.add_run()
    run.text = text
    run.font.size = Pt(font_size)
    run.font.color.rgb = text_color
    run.font.name = FONT_NAME
    run.font.bold = False
    return shape


def add_table(slide, left, top, width, height, rows, cols, data,
              col_widths=None, header_color=None, font_size=None,
              bold_rows=None, highlight_cells=None):
    """Add a styled table.

    Args:
        data: list of lists (row-major), first row is header.
        col_widths: list of Inches/Emu per column.
        bold_rows: set of row indices to render in medium weight (not true bold).
        highlight_cells: dict of (row, col) -> RGBColor for text color.
    """
    if header_color is None:
        header_color = LIGHT_GREY
    if font_size is None:
        font_size = TABLE_SIZE
    table_shape = slide.shapes.add_table(rows, cols, left, top, width, height)
    table = table_shape.table

    if col_widths:
        for i, w in enumerate(col_widths):
            table.columns[i].width = w

    bold_rows = bold_rows or set()
    highlight_cells = highlight_cells or {}

    for r in range(rows):
        for c in range(cols):
            cell = table.cell(r, c)
            cell.text = data[r][c] if r < len(data) and c < len(data[r]) else ""

            for paragraph in cell.text_frame.paragraphs:
                paragraph.font.size = Pt(font_size)
                paragraph.font.name = FONT_NAME
                paragraph.font.bold = False
                if (r, c) in highlight_cells:
                    paragraph.font.color.rgb = highlight_cells[(r, c)]
                elif r == 0:
                    paragraph.font.color.rgb = BLACK
                else:
                    paragraph.font.color.rgb = RGBColor(0x37, 0x41, 0x51)
                paragraph.alignment = PP_ALIGN.CENTER if c > 0 else PP_ALIGN.LEFT

            cell.fill.solid()
            cell.fill.fore_color.rgb = header_color if r == 0 else WHITE
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE

    return table_shape


# ============================================================================
# Bullet Helpers
# ============================================================================

def make_bullet_paragraphs(items, font_size=None, color=BLACK):
    """Convert a list of items into paragraphs_data for add_rich_textbox.

    Items can be:
        - str: simple bullet
        - (emphasis_part, rest): tuple — emphasis style depends on
          BULLET_EMPHASIS flag ("accent" = blue prefix, "bold" = bold prefix)
        - dict: passed through as-is
    """
    if font_size is None:
        font_size = BODY_SIZE
    paragraphs = []
    for item in items:
        if isinstance(item, str):
            paragraphs.append({
                "runs": [{"text": item, "font_size": font_size, "color": color}],
                "bullet": True,
                "space_after": Pt(8),
            })
        elif isinstance(item, tuple) and len(item) == 2:
            if BULLET_EMPHASIS == "bold":
                paragraphs.append({
                    "runs": [
                        {"text": item[0], "font_size": font_size,
                         "color": color, "bold": True},
                        {"text": item[1], "font_size": font_size, "color": color},
                    ],
                    "bullet": True,
                    "space_after": Pt(8),
                })
            else:
                # Default: accent color on emphasis prefix
                paragraphs.append({
                    "runs": [
                        {"text": item[0], "font_size": font_size, "color": BLUE},
                        {"text": item[1], "font_size": font_size, "color": color},
                    ],
                    "bullet": True,
                    "space_after": Pt(8),
                })
        elif isinstance(item, dict):
            paragraphs.append(item)
    return paragraphs


def add_bullets(slide, left, top, width, height, items, font_size=None,
                color=BLACK):
    """Convenience: add a bulleted list to a slide.

    Items can be str or (emphasis_prefix, rest) tuples.
    Emphasis style is controlled by the BULLET_EMPHASIS style flag.
    """
    if font_size is None:
        font_size = BODY_SIZE
    paras = make_bullet_paragraphs(items, font_size=font_size, color=color)
    return add_rich_textbox(slide, left, top, width, height, paras)


# ============================================================================
# Composite Slide Templates
# ============================================================================

def make_title_slide(slide, title, author, affiliation, date):
    """Build a title slide.

    Respects TITLE_SLIDE_BG style flag:
    - "white": white background, black text (default)
    - "dark": dark background (#1E293B), white text
    """
    if TITLE_SLIDE_BG == "dark":
        bg = RGBColor(0x1E, 0x29, 0x3B)
        text_color = WHITE
        sub_color = RGBColor(0x94, 0xA3, 0xB8)  # slate-400
    else:
        bg = WHITE
        text_color = BLACK
        sub_color = GREY

    layouts = _template_layouts(slide)
    if layouts:
        placeholder = _switch_template_layout(slide, layouts["title"])
        if placeholder is not None:
            placeholder.left = LEFT_MARGIN
            placeholder.top = Inches(3.2)
            placeholder.width = CONTENT_W
            placeholder.height = Inches(1.9)
            _write_placeholder_title(placeholder, title, TITLE_SIZE + 8)
            placeholder.text_frame.vertical_anchor = MSO_ANCHOR.BOTTOM
            placeholder.text_frame.word_wrap = True
        else:
            add_textbox(slide, LEFT_MARGIN, Inches(3.2), CONTENT_W, Inches(1.9),
                        title, font_size=TITLE_SIZE + 8, bold=USE_BOLD, color=text_color)
        for text, top, size, color in ((author, 5.3, SUBTITLE_SIZE, text_color),
                                       (affiliation, 5.8, FOOTNOTE_SIZE + 4, sub_color),
                                       (date, 6.2, FOOTNOTE_SIZE + 4, sub_color)):
            add_textbox(slide, LEFT_MARGIN, Inches(top), CONTENT_W, Inches(0.4),
                        text, font_size=size, color=color)
        return
    set_slide_bg(slide, bg)
    add_textbox(slide, Inches(1.0), Inches(1.8), Inches(11.3), Inches(1.6),
                title, font_size=TITLE_SIZE, bold=USE_BOLD, color=text_color,
                line_spacing=1.25)
    add_textbox(slide, Inches(1.0), Inches(4.6), Inches(11.0), Inches(0.4),
                author, font_size=SUBTITLE_SIZE, color=text_color)
    add_textbox(slide, Inches(1.0), Inches(5.15), Inches(11.0), Inches(0.4),
                affiliation, font_size=FOOTNOTE_SIZE + 4, color=sub_color)
    add_textbox(slide, Inches(1.0), Inches(5.6), Inches(11.0), Inches(0.4),
                date, font_size=FOOTNOTE_SIZE + 4, color=sub_color)


def make_content_slide(slide, title, subtitle=None):
    """Set up a standard content slide with title."""
    add_slide_title(slide, title, subtitle=subtitle)


def make_section_slide(slide, section_title, bg_color=None):
    """Build a section divider slide (large centered text)."""
    layouts = _template_layouts(slide)
    if layouts:
        placeholder = _switch_template_layout(slide, layouts["section"])
        if placeholder is not None:
            # A section title is twice the title size. On a 10 in template, the save
            # scales a 32 pt canvas title to 24 pt and this section title to 48 pt.
            _write_placeholder_title(placeholder, section_title, TITLE_SIZE * 2)
        else:
            add_slide_title(slide, section_title)
        return
    if bg_color:
        set_slide_bg(slide, bg_color)
    text_color = WHITE if bg_color else BLACK
    add_textbox(slide, Inches(1.0), Inches(2.5), Inches(11.3), Inches(2.0),
                section_title, font_size=TITLE_SIZE + 4, bold=USE_BOLD,
                color=text_color, alignment=PP_ALIGN.CENTER)


# ============================================================================
# Load bundled default style at import time
# ============================================================================
load_style()
