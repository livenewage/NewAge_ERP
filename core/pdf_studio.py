import base64
import io
import os
from datetime import datetime
import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps
from fpdf import FPDF

try:
    import fitz
except ImportError:
    fitz = None

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_FONTS_DIR = os.path.join(_BASE_DIR, "fonts")

_LEGACY_ASCII_FONTS = ("neonewage", "newagebody", "ml-tt", "mltt", "karthika_old")


def _is_unicode_font(font_path):
    if not font_path or not os.path.exists(font_path) or not os.path.isfile(font_path):
        return False
    low = os.path.basename(font_path).lower()
    return not any(bad in low for bad in _LEGACY_ASCII_FONTS)


def resolve_font_path(candidates):
    for p in candidates:
        try:
            if _is_unicode_font(p) and p.lower().endswith((".ttf", ".otf")):
                return p
        except Exception:
            continue

    search_roots = [
        r"C:\Windows\Fonts",
        _FONTS_DIR,
        os.path.join(os.getcwd(), "fonts"),
        "/usr/share/fonts",
    ]
    keywords = ("nirmala", "noto", "malayalam", "rachana", "meera", "anjali", "gayathri", "chilanka")
    for root_dir in search_roots:
        if not root_dir or not os.path.isdir(root_dir):
            continue
        try:
            for cur_root, _, files in os.walk(root_dir):
                for fn in files:
                    low = fn.lower()
                    if low.endswith((".ttf", ".otf")) and any(k in low for k in keywords):
                        full_p = os.path.join(cur_root, fn)
                        if _is_unicode_font(full_p):
                            return full_p
        except Exception:
            continue
    return None


def get_newage_mal_fonts():
    bold_p = resolve_font_path([
        r"C:\Windows\Fonts\NirmalaB.ttf",
        r"C:\Windows\Fonts\Nirmala.ttf",
        os.path.join(_FONTS_DIR, "NotoSansMalayalam-Bold.ttf"),
        os.path.join(os.getcwd(), "fonts", "NotoSansMalayalam-Bold.ttf"),
    ])
    body_p = resolve_font_path([
        r"C:\Windows\Fonts\Nirmala.ttf",
        r"C:\Windows\Fonts\NirmalaB.ttf",
        os.path.join(_FONTS_DIR, "NotoSansMalayalam-Regular.ttf"),
        os.path.join(os.getcwd(), "fonts", "NotoSansMalayalam-Regular.ttf"),
    ])
    return bold_p, body_p


def find_newage_logo_file():
    direct_candidates = [
        "newage_logo.png",
        "newage_logo.jpg",
        "newage_logo.jpeg",
        "newage_logo.webp",
        "logo.png",
        "logo.jpg",
        "WhatsApp Image 2025-03-27 at 8.59.12 PM.jpg",
        os.path.join(_BASE_DIR, "newage_logo.png"),
        os.path.join(_BASE_DIR, "newage_logo.jpg"),
        os.path.join(_BASE_DIR, "WhatsApp Image 2025-03-27 at 8.59.12 PM.jpg"),
        os.path.join(_BASE_DIR, "assets", "newage_logo.png"),
        os.path.join(_BASE_DIR, "assets", "logo.png"),
        os.path.join(os.getcwd(), "assets", "newage_logo.png"),
        os.path.join(os.getcwd(), "assets", "logo.png"),
    ]
    for cand in direct_candidates:
        try:
            if cand and os.path.exists(cand) and os.path.isfile(cand):
                return cand
        except Exception:
            continue

    for folder in [_BASE_DIR, os.getcwd(), os.path.join(_BASE_DIR, "assets")]:
        if not folder or not os.path.isdir(folder):
            continue
        try:
            for fname in os.listdir(folder):
                low = fname.lower()
                if low.endswith((".png", ".jpg", ".jpeg", ".webp")) and (
                    "logo" in low or "newage" in low or "whatsapp image 2025-03-27" in low
                ):
                    p = os.path.join(folder, fname)
                    if os.path.isfile(p):
                        return p
        except Exception:
            continue
    return None


def _open_image_safe(img_bytes):
    if not img_bytes:
        raise ValueError("Empty image bytes")
    im = Image.open(io.BytesIO(img_bytes))
    if getattr(im, "is_animated", False):
        im.seek(0)
    return im.convert("RGB")


def _load_pil_font(font_path, size):
    sz = max(14, int(size or 22))
    if _is_unicode_font(font_path):
        try:
            return ImageFont.truetype(font_path, sz)
        except Exception:
            pass
    b_p, m_p = get_newage_mal_fonts()
    for alt in [b_p, m_p, r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]:
        if alt and os.path.exists(alt):
            try:
                return ImageFont.truetype(alt, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def _has_non_latin(text):
    return any(ord(ch) > 255 for ch in str(text or ""))


def _rgb_to_hex(rgb):
    r, g, b = (rgb or (15, 23, 42))[:3]
    return f"#{int(r):02x}{int(g):02x}{int(b):02x}"


def _render_shaped_text_via_fitz(
    text,
    width_px,
    font_path,
    font_size_px=36,
    text_color=(15, 23, 42),
    bg_color=(255, 255, 255),
    line_spacing=1.38,
    max_lines=None,
    align="left",
    font_weight=700,
):
    if fitz is None:
        return None
    clean_text = str(text or "").strip()
    if not clean_text:
        return None

    lines_list = [ln.strip() for ln in clean_text.splitlines() if ln.strip()]
    if max_lines is not None and len(lines_list) > max_lines:
        lines_list = lines_list[:max_lines]

    fg_hex = _rgb_to_hex(text_color)
    bg_hex = _rgb_to_hex(bg_color)
    css_align = "center" if align == "center" else ("right" if align == "right" else "left")

    font_face_css = ""
    font_family_css = "'Nirmala UI', 'Noto Sans Malayalam', 'Segoe UI', sans-serif"
    if _is_unicode_font(font_path):
        f_uri = "file:///" + os.path.abspath(font_path).replace("\\", "/")
        font_face_css = f"""
        @font-face {{
            font-family: 'MalCardFont';
            src: url('{f_uri}');
            font-weight: 100 900;
        }}
        """
        font_family_css = "'MalCardFont', 'Nirmala UI', 'Noto Sans Malayalam', sans-serif"

    safe_w = max(120, int(width_px or 400))
    pt_size = max(11.0, round(float(font_size_px) * 0.75, 1))
    page_w_pt = max(90.0, round(float(safe_w) * 0.75, 1))
    page_h_pt = max(160.0, round(pt_size * line_spacing * max(3, len(lines_list) + 3) * 1.8, 1))

    paragraphs_html = "".join(
        f"<p style='margin:0 0 {round(pt_size * max(0.22, line_spacing - 1.0), 1)}pt 0; text-align:{css_align};'>{ln}</p>"
        for ln in lines_list
    )
    html_doc = f"""
    <html>
    <head>
    <meta charset="utf-8">
    <style>
    {font_face_css}
    body {{
        margin: 0;
        padding: 4pt 6pt;
        background-color: {bg_hex};
        color: {fg_hex};
        font-family: {font_family_css};
        font-size: {pt_size}pt;
        line-height: {line_spacing};
        font-weight: {int(font_weight)};
    }}
    </style>
    </head>
    <body>{paragraphs_html}</body>
    </html>
    """
    try:
        story = fitz.Story(html=html_doc)
        out_buf = io.BytesIO()
        writer = fitz.DocumentWriter(out_buf)
        where = fitz.Rect(0, 0, page_w_pt, page_h_pt)
        dev = writer.begin_page(fitz.Rect(0, 0, page_w_pt, page_h_pt))
        story.place(where)
        story.draw(dev)
        writer.end_page()
        writer.close()

        rendered_doc = fitz.open(stream=out_buf.getvalue(), filetype="pdf")
        try:
            if len(rendered_doc) == 0:
                return None
            pix = rendered_doc[0].get_pixmap(dpi=160)
            pil_out = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
            gray = pil_out.convert("L")
            bg_lum = int(0.299 * bg_color[0] + 0.587 * bg_color[1] + 0.114 * bg_color[2])
            arr = [abs(px - bg_lum) for px in gray.getdata()]
            w_px, h_px = pil_out.size
            last_row = 24
            for r_i in range(h_px - 1, -1, -1):
                if any(v > 12 for v in arr[r_i * w_px : (r_i + 1) * w_px]):
                    last_row = min(h_px, r_i + 12)
                    break
            target_h = max(26, int(last_row * (safe_w / float(max(1, w_px)))))
            return pil_out.crop((0, 0, w_px, last_row)).resize((safe_w, target_h), Image.Resampling.LANCZOS)
        finally:
            rendered_doc.close()
    except Exception:
        return None


def _render_unicode_text_image(
    text,
    width_px,
    font_path,
    font_size_px=34,
    text_color=(15, 23, 42),
    bg_color=(255, 255, 255),
    line_spacing=1.4,
    max_lines=None,
    align="left",
    font_weight=700,
):
    clean_text = str(text or "").strip()
    if not clean_text:
        return None

    if fitz is not None:
        shaped = _render_shaped_text_via_fitz(
            clean_text,
            width_px=width_px,
            font_path=font_path,
            font_size_px=font_size_px,
            text_color=text_color,
            bg_color=bg_color,
            line_spacing=line_spacing,
            max_lines=max_lines,
            align=align,
            font_weight=font_weight,
        )
        if shaped is not None:
            return shaped

    safe_w = max(80, int(width_px or 240))
    fnt = _load_pil_font(font_path, font_size_px)
    scratch = Image.new("RGB", (safe_w, 200), color=bg_color)
    draw = ImageDraw.Draw(scratch)

    wrapped_lines = []
    for para in clean_text.splitlines():
        words = para.split()
        if not words:
            wrapped_lines.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            test = f"{cur} {w}"
            bb = draw.textbbox((0, 0), test, font=fnt)
            if (bb[2] - bb[0]) <= (safe_w - 16):
                cur = test
            else:
                wrapped_lines.append(cur)
                cur = w
        wrapped_lines.append(cur)

    if max_lines is not None and len(wrapped_lines) > max_lines:
        wrapped_lines = wrapped_lines[:max_lines]

    sample_bb = draw.textbbox((0, 0), "ആകലMgy", font=fnt)
    base_h = max(22, sample_bb[3] - sample_bb[1])
    step_y = int(base_h * line_spacing)
    total_h = max(step_y + 14, len(wrapped_lines) * step_y + 16)

    canvas = Image.new("RGB", (safe_w, total_h), color=bg_color)
    c_draw = ImageDraw.Draw(canvas)
    y = 6
    for ln in wrapped_lines:
        if ln:
            bb = c_draw.textbbox((0, 0), ln, font=fnt)
            lw = bb[2] - bb[0]
            if align == "center":
                x = max(4, (safe_w - lw) // 2)
            elif align == "right":
                x = max(4, safe_w - lw - 6)
            else:
                x = 4
            c_draw.text((x, y), ln, fill=text_color, font=fnt)
        y += step_y

    return canvas


def _embed_pil_in_pdf(pdf, pil_img, x_mm, y_mm, w_mm, tag="blk"):
    if pil_img is None:
        return 0.0
    px_w, px_h = pil_img.size
    if px_w <= 0 or px_h <= 0:
        return 0.0
    h_mm = w_mm * (px_h / float(px_w))
    tmp_path = os.path.join(_BASE_DIR, f"temp_pdf_{tag}_{os.getpid()}.jpg")
    try:
        pil_img.save(tmp_path, format="JPEG", quality=94)
        pdf.image(tmp_path, x=x_mm, y=y_mm, w=w_mm, h=h_mm)
    except Exception:
        return 0.0
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
    return h_mm


def draw_newage_logo_badge(
    draw,
    x,
    y,
    logo_font=None,
    badge_font=None,
    pill_bg=(249, 115, 22),
    text_dark=(15, 23, 42),
    badge_fg=(255, 255, 255),
    width=340,
    height=78,
    label="ന്യൂഏജ്",
):
    try:
        draw.rounded_rectangle([x, y, x + width, y + height], radius=10, fill=pill_bg, outline=text_dark, width=2)
    except Exception:
        draw.rectangle([x, y, x + width, y + height], fill=pill_bg, outline=text_dark, width=2)

    fnt = logo_font or badge_font or _load_pil_font(None, 42)
    bbox = draw.textbbox((0, 0), label, font=fnt)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = x + max(12, (width - tw) // 2)
    ty = y + max(6, (height - th) // 2 - bbox[1])
    draw.text((tx, ty), label, fill=text_dark, font=fnt)


def _paste_logo_no_crop(target_img, draw, x, y, box_w, box_h, logo_font, badge_font, badge_bg=(249, 115, 22)):
    logo_path = find_newage_logo_file()
    if logo_path:
        try:
            with open(logo_path, "rb") as lf:
                src_im = _open_image_safe(lf.read())
            fitted = ImageOps.contain(src_im, (box_w, box_h), method=Image.Resampling.LANCZOS)
            paste_x = x + max(0, (box_w - fitted.width) // 2)
            paste_y = y + max(0, (box_h - fitted.height) // 2)
            target_img.paste(fitted, (paste_x, paste_y))
            return
        except Exception:
            pass
    draw_newage_logo_badge(
        draw,
        x,
        y,
        logo_font=logo_font,
        badge_font=badge_font,
        pill_bg=badge_bg,
        text_dark=(15, 23, 42),
        badge_fg=(255, 255, 255),
        width=box_w,
        height=box_h,
        label="ന്യൂഏജ്",
    )


def _wrap_lines_by_width(pdf, text, max_w):
    words = str(text or "").replace("\r\n", "\n").split()
    if not words:
        return []
    lines = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        if pdf.get_string_width(test) <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def generate_social_media_card(
    headline,
    subtext="",
    page_tag="NEWAGE EXCLUSIVE",
    template_name="Broadsheet Lead Card",
    uploaded_img_bytes=None,
    info_stat="KERALA BUSINESS DESK",
    trim_free_space=True,
):
    width, max_height = 1080, 1350
    palettes = {
        "Broadsheet Lead Card": {
            "bg": (245, 242, 235),
            "top_bar": (15, 23, 42),
            "strip_bg": (249, 115, 22),
            "strip_fg": (15, 23, 42),
            "head_bg": (255, 255, 255),
            "head_fg": (15, 23, 42),
            "body_bg": (255, 253, 248),
            "body_fg": (30, 41, 59),
            "accent": (220, 38, 38),
            "foot_bg": (15, 23, 42),
            "foot_fg": (255, 255, 255),
        },
        "Executive Dark & Gold": {
            "bg": (10, 15, 28),
            "top_bar": (15, 23, 42),
            "strip_bg": (245, 158, 11),
            "strip_fg": (15, 23, 42),
            "head_bg": (20, 29, 48),
            "head_fg": (255, 255, 255),
            "body_bg": (17, 24, 39),
            "body_fg": (226, 232, 240),
            "accent": (245, 158, 11),
            "foot_bg": (9, 13, 22),
            "foot_fg": (251, 191, 36),
        },
        "Crimson Editorial Card": {
            "bg": (254, 242, 242),
            "top_bar": (127, 29, 29),
            "strip_bg": (249, 115, 22),
            "strip_fg": (15, 23, 42),
            "head_bg": (255, 255, 255),
            "head_fg": (127, 29, 29),
            "body_bg": (255, 250, 250),
            "body_fg": (31, 41, 55),
            "accent": (185, 28, 28),
            "foot_bg": (127, 29, 29),
            "foot_fg": (255, 255, 255),
        },
        "Emerald Market Infographic": {
            "bg": (240, 253, 250),
            "top_bar": (6, 78, 59),
            "strip_bg": (16, 185, 129),
            "strip_fg": (6, 44, 38),
            "head_bg": (255, 255, 255),
            "head_fg": (6, 78, 59),
            "body_bg": (248, 255, 253),
            "body_fg": (15, 23, 42),
            "accent": (5, 150, 105),
            "foot_bg": (6, 78, 59),
            "foot_fg": (209, 250, 229),
        },
    }
    p = palettes.get(template_name, palettes["Broadsheet Lead Card"])
    img = Image.new("RGB", (width, max_height + 600), color=p["bg"])
    draw = ImageDraw.Draw(img)

    bold_font_path, body_font_path = get_newage_mal_fonts()
    logo_txt_f = _load_pil_font(bold_font_path, 42)
    badge_f = _load_pil_font(bold_font_path, 22)
    foot_f = _load_pil_font(bold_font_path, 22)

    draw.rectangle([0, 0, width, 124], fill=p["top_bar"])
    draw.rounded_rectangle([24, 14, 330, 110], radius=10, fill=(255, 255, 255))
    _paste_logo_no_crop(img, draw, 30, 18, 294, 88, logo_txt_f, badge_f, (249, 115, 22))

    dt_str = datetime.now().strftime("%d %b %Y").upper()
    hdr_top_img = _render_unicode_text_image(
        f"{page_tag}  •  {dt_str}",
        width_px=680,
        font_path=bold_font_path or body_font_path,
        font_size_px=24,
        text_color=(251, 146, 60),
        bg_color=p["top_bar"],
        max_lines=1,
        font_weight=700,
    )
    if hdr_top_img is not None:
        img.paste(hdr_top_img, (354, 20))

    hdr_sub_img = _render_unicode_text_image(
        str(info_stat or "NEWAGE BUSINESS BRIEF"),
        width_px=680,
        font_path=bold_font_path or body_font_path,
        font_size_px=26,
        text_color=(255, 255, 255),
        bg_color=p["top_bar"],
        max_lines=1,
        font_weight=700,
    )
    if hdr_sub_img is not None:
        img.paste(hdr_sub_img, (354, 62))

    draw.rectangle([0, 124, width, 172], fill=p["strip_bg"])
    draw.text((44, 135), f"NEWAGE EDITION DESK  ▸  {dt_str}", fill=p["strip_fg"], font=badge_f)

    y_cursor = 190
    photo = None
    if uploaded_img_bytes:
        try:
            photo = _open_image_safe(uploaded_img_bytes)
        except Exception:
            photo = None

    if photo is not None:
        p_h = 390
        fitted = ImageOps.fit(photo, (width - 80, p_h), method=Image.Resampling.LANCZOS)
        img.paste(fitted, (40, y_cursor))
        draw.rectangle([40, y_cursor, width - 40, y_cursor + p_h], outline=p["top_bar"], width=3)
        y_cursor += p_h + 18

    inner_w = width - 128
    h_img = _render_unicode_text_image(
        headline,
        width_px=inner_w,
        font_path=bold_font_path or body_font_path,
        font_size_px=44 if photo is None else 38,
        text_color=p["head_fg"],
        bg_color=p["head_bg"],
        line_spacing=1.34,
        max_lines=5 if photo is None else 4,
        font_weight=800,
    )
    if h_img is not None:
        h_box_h = h_img.height + 32
        draw.rounded_rectangle([40, y_cursor, width - 40, y_cursor + h_box_h], radius=12, fill=p["head_bg"], outline=p["top_bar"], width=2)
        draw.rectangle([40, y_cursor, 54, y_cursor + h_box_h], fill=p["accent"])
        img.paste(h_img, (68, y_cursor + 16))
        y_cursor += h_box_h + 16

    if subtext and subtext.strip():
        s_img = _render_unicode_text_image(
            subtext.strip(),
            width_px=inner_w,
            font_path=body_font_path or bold_font_path,
            font_size_px=30 if photo is None else 26,
            text_color=p["body_fg"],
            bg_color=p["body_bg"],
            line_spacing=1.38,
            max_lines=8 if photo is None else 6,
            font_weight=600,
        )
        if s_img is not None:
            s_box_h = s_img.height + 30
            draw.rounded_rectangle(
                [40, y_cursor, width - 40, y_cursor + s_box_h],
                radius=12,
                fill=p["body_bg"],
                outline=p["accent"],
                width=2,
            )
            img.paste(s_img, (68, y_cursor + 15))
            y_cursor += s_box_h + 18

    foot_h = 66
    foot_top = y_cursor + 8 if trim_free_space else max(y_cursor + 16, max_height - foot_h)
    final_h = foot_top + foot_h

    draw.rectangle([0, foot_top, width, final_h], fill=p["foot_bg"])
    draw.rectangle([0, foot_top, width, foot_top + 4], fill=p["strip_bg"])
    draw.text((44, foot_top + 20), "www.livenewage.com", fill=p["foot_fg"], font=foot_f)

    cropped = img.crop((0, 0, width, final_h))
    buf = io.BytesIO()
    cropped.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def generate_newage_payment_invoice_pdf(bill_dict):
    """Exact grid-aligned A4 Payment Invoice (12mm to 198mm = 186mm common width)."""
    bill_dict = bill_dict or {}
    pdf = FPDF(unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    bold_mal, body_mal = get_newage_mal_fonts()
    left_x = 12.0
    total_w = 186.0
    right_x = left_x + total_w  # 198.0

    def safe_ascii(val):
        s = str(val or "").strip()
        s = s.replace("\u2014", " - ").replace("\u2013", " - ").replace("\u20b9", "Rs. ")
        return s.encode("latin-1", "replace").decode("latin-1")

    def draw_box_text(
        text_val,
        x_mm,
        y_mm,
        w_mm,
        max_h_mm,
        font_pt=7.6,
        bold=False,
        align="L",
        line_h=3.8,
        tag="fld",
        center_vertically=False,
    ):
        raw = str(text_val or "").strip()
        if not raw:
            return 0.0
        if _has_non_latin(raw) and (bold_mal or body_mal):
            px_w = max(80, int(w_mm * 11.81))
            px_sz = max(16, int(font_pt * 3.5))
            pil_txt = _render_unicode_text_image(
                raw,
                width_px=px_w,
                font_path=bold_mal if bold else (body_mal or bold_mal),
                font_size_px=px_sz,
                text_color=(15, 23, 42),
                bg_color=(255, 255, 255),
                line_spacing=1.2,
                max_lines=max(1, int(max_h_mm / max(2.5, line_h))),
                align="center" if align == "C" else ("right" if align == "R" else "left"),
                font_weight=700 if bold else 500,
            )
            if pil_txt is not None:
                est_h = w_mm * (pil_txt.height / float(max(1, pil_txt.width)))
                adj_y = y_mm
                if center_vertically and est_h < max_h_mm:
                    adj_y = y_mm + (max_h_mm - est_h) / 2.0
                return _embed_pil_in_pdf(pdf, pil_txt, x_mm, adj_y, w_mm, tag=tag)

        pdf.set_font("Helvetica", "B" if bold else "", font_pt)
        pdf.set_text_color(15, 23, 42)
        lines = _wrap_lines_by_width(pdf, safe_ascii(raw), w_mm)
        max_l = max(1, int(max_h_mm / max(2.5, line_h)))
        shown = lines[:max_l]
        block_h = len(shown) * line_h
        used_y = y_mm + ((max_h_mm - block_h) / 2.0) if (center_vertically and block_h < max_h_mm) else y_mm
        start_y_used = used_y
        for ln in shown:
            pdf.set_xy(x_mm, used_y)
            pdf.cell(w_mm, line_h, ln, align=align, ln=0)
            used_y += line_h
        return (used_y - start_y_used) if not center_vertically else min(max_h_mm, block_h)

    # 1. Header Masthead (y: 8 to 24)
    logo_file = find_newage_logo_file()
    logo_used = False
    if logo_file:
        tmp_l = os.path.join(_BASE_DIR, f"temp_inv_logo_{os.getpid()}.jpg")
        try:
            with open(logo_file, "rb") as lf:
                l_im = _open_image_safe(lf.read())
            l_fitted = ImageOps.contain(l_im, (420, 150), method=Image.Resampling.LANCZOS)
            l_fitted.save(tmp_l, format="JPEG", quality=92)
            pdf.image(tmp_l, x=left_x, y=8.0, w=38.0, h=14.0)
            logo_used = True
        except Exception:
            logo_used = False
        finally:
            try:
                if os.path.exists(tmp_l):
                    os.remove(tmp_l)
            except Exception:
                pass

    if not logo_used:
        pdf.set_xy(left_x, 9.0)
        pdf.set_font("Helvetica", "B", 16)
        pdf.cell(38.0, 12.0, "newage", align="L", ln=0)

    if bold_mal or body_mal:
        mal_title_img = _render_unicode_text_image(
            "ന്യൂഏജ്",
            width_px=360,
            font_path=bold_mal or body_mal,
            font_size_px=48,
            text_color=(15, 23, 42),
            bg_color=(255, 255, 255),
            max_lines=1,
            font_weight=800,
        )
        _embed_pil_in_pdf(pdf, mal_title_img, 52.0, 9.0, 30.0, tag="inv_mal_brand")

    addr_lines = [
        "1st Floor, Alunkal Sreenivas Building, Azad Road,",
        "Kaloor, Kochi - 682017.",
        "Email: advtnewage@gmail.com  |  Phone: 0484 3135566",
    ]
    ay = 8.0
    for aln in addr_lines:
        pdf.set_xy(98.0, ay)
        pdf.set_font("Helvetica", "", 7.3)
        pdf.set_text_color(30, 41, 59)
        pdf.cell(100.0, 3.6, aln, align="R", ln=0)
        ay += 3.6

    pdf.set_draw_color(15, 23, 42)
    pdf.set_line_width(0.6)
    pdf.line(left_x, 24.5, right_x, 24.5)

    # 2. Title & GST Bar (y: 26 to 31)
    pdf.set_xy(left_x, 26.0)
    pdf.set_font("Helvetica", "B", 9.8)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(110.0, 5.0, "PAYMENT INVOICE - NEWAGE BUSINESS DAILY", align="L", ln=0)

    pdf.set_xy(122.0, 26.0)
    pdf.set_font("Helvetica", "B", 7.6)
    pdf.cell(76.0, 5.0, "GSTIN: 32AAOFN6860F1Z4  |  PAN: AAOFN6860F", align="R", ln=0)

    # 3. Party & Bill Info Boxes (y: 32.5 to 71.5, height = 39.0)
    y_top = 32.5
    box_h = 39.0
    left_box_w = 108.0
    right_box_w = total_w - left_box_w  # 78.0

    pdf.set_draw_color(100, 116, 139)
    pdf.set_line_width(0.35)
    pdf.rect(left_x, y_top, left_box_w, box_h)
    pdf.rect(left_x + left_box_w, y_top, right_box_w, box_h)

    pdf.set_xy(left_x + 2.0, y_top + 1.5)
    pdf.set_font("Helvetica", "B", 7.8)
    pdf.cell(left_box_w - 4.0, 4.0, "To:", align="L", ln=0)

    to_title = str(bill_dict.get("billed_to") or bill_dict.get("client_name") or "").strip()
    to_addr = str(bill_dict.get("client_address") or bill_dict.get("client_address_gstin") or "").strip()
    to_gst = safe_ascii(bill_dict.get("client_gstin") or "")

    cur_ty = y_top + 6.0
    max_to_bottom = y_top + box_h - 1.5
    used_title = draw_box_text(
        to_title,
        left_x + 2.0,
        cur_ty,
        left_box_w - 4.0,
        min(8.5, max(3.5, max_to_bottom - cur_ty)),
        font_pt=8.0,
        bold=True,
        line_h=3.8,
        tag="inv_to",
    )
    cur_ty += max(4.2, min(8.5, used_title + 0.8))

    if to_gst and cur_ty + 4.0 <= max_to_bottom:
        pdf.set_xy(left_x + 2.0, cur_ty)
        pdf.set_font("Helvetica", "", 7.4)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(left_box_w - 4.0, 3.8, f"GSTIN: {to_gst}", align="L", ln=0)
        cur_ty += 4.2

    if to_addr and cur_ty + 3.5 <= max_to_bottom:
        draw_box_text(
            f"Address: {to_addr}",
            left_x + 2.0,
            cur_ty,
            left_box_w - 4.0,
            max(3.5, max_to_bottom - cur_ty),
            font_pt=7.3,
            bold=False,
            line_h=3.6,
            tag="inv_addr",
        )

    right_x0 = left_x + left_box_w + 2.0
    label_w = 22.0
    val_w = right_box_w - label_w - 4.0
    right_rows = [
        ("Bill No:", str(bill_dict.get("invoice_no") or ""), False),
        ("Bill Date:", str(bill_dict.get("invoice_date") or ""), False),
        ("R.O. No:", str(bill_dict.get("ro_number") or "N/A"), False),
        ("Advertiser:", str(bill_dict.get("advertiser") or bill_dict.get("client_name") or "")[:36], True),
        ("Caption:", str(bill_dict.get("caption") or bill_dict.get("description") or "")[:40], True),
    ]
    row_step_r = 7.2
    cell_h_r = 6.6
    ry = y_top + 1.5
    for idx_r, (lbl, rval, allow_u) in enumerate(right_rows):
        pdf.set_xy(right_x0, ry)
        pdf.set_font("Helvetica", "B", 7.4)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(label_w, cell_h_r, lbl, align="L", ln=0)
        if allow_u and _has_non_latin(rval):
            draw_box_text(
                rval,
                right_x0 + label_w,
                ry,
                val_w,
                cell_h_r,
                font_pt=7.2,
                bold=False,
                line_h=3.4,
                tag=f"inv_r_{idx_r}",
                center_vertically=True,
            )
        else:
            pdf.set_xy(right_x0 + label_w, ry)
            pdf.set_font("Helvetica", "", 7.4)
            pdf.cell(val_w, cell_h_r, safe_ascii(rval)[:34], align="L", ln=0)
        ry += row_step_r

    # 4. 10-Column Item Table (Exact sum = 186.0mm)
    yt = y_top + box_h + 3.0
    pdf.set_fill_color(241, 245, 249)
    pdf.set_font("Helvetica", "B", 7.2)
    cols = [
        ("Edition", 24.0),
        ("Pub. Date", 24.0),
        ("Page", 13.0),
        ("Col", 11.0),
        ("Cm", 12.0),
        ("Space", 17.0),
        ("Rate", 19.0),
        ("Amount", 25.0),
        ("Premium", 16.0),
        ("Total", 21.0),
    ]
    cx = left_x
    for title, w in cols:
        pdf.set_xy(cx, yt)
        pdf.cell(w, 6.0, title, border=1, align="C", fill=True, ln=0)
        cx += w

    base_amt = float(bill_dict.get("base_amount") or 0.0)
    premium_amt = float(bill_dict.get("premium_amount") or 0.0)
    discount_amt = float(bill_dict.get("discount_amount") or 0.0)
    gst_rate = float(bill_dict.get("gst_rate") or 5.0)
    taxable_amt = max(0.0, base_amt + premium_amt - discount_amt)
    gst_amt = float(bill_dict.get("gst_amount") or round(taxable_amt * gst_rate / 100.0, 2))
    net_amt = float(bill_dict.get("net_amount") or round(taxable_amt + gst_amt, 2))

    row_y = yt + 6.0
    row_vals = [
        (safe_ascii(bill_dict.get("edition") or "All Kerala"), 24.0, "C"),
        (safe_ascii(bill_dict.get("publish_date") or bill_dict.get("invoice_date")), 24.0, "C"),
        (safe_ascii(bill_dict.get("page_no") or "1"), 13.0, "C"),
        (safe_ascii(bill_dict.get("cols") or "8"), 11.0, "C"),
        (safe_ascii(bill_dict.get("cms") or "50"), 12.0, "C"),
        (safe_ascii(bill_dict.get("space") or "400"), 17.0, "C"),
        (safe_ascii(bill_dict.get("rate") or f"{base_amt:,.2f}"), 19.0, "R"),
        (f"{base_amt:,.2f}", 25.0, "R"),
        (f"{premium_amt:,.2f}", 16.0, "R"),
        (f"{base_amt + premium_amt:,.2f}", 21.0, "R"),
    ]
    cx = left_x
    pdf.set_font("Helvetica", "", 7.2)
    for rtxt, w, aln in row_vals:
        pdf.set_xy(cx, row_y)
        pdf.cell(w, 7.0, rtxt, border=1, align=aln, ln=0)
        cx += w

    # 5. Bank & Summary Boxes (Exact total width = 186.0mm: 104.0 + 82.0)
    yb = row_y + 9.5
    sum_h = 34.0
    bank_w = 104.0
    summary_w = total_w - bank_w  # 82.0

    pdf.rect(left_x, yb, bank_w, sum_h)
    pdf.rect(left_x + bank_w, yb, summary_w, sum_h)

    pdf.set_xy(left_x + 2.0, yb + 2.0)
    pdf.set_font("Helvetica", "B", 7.8)
    pdf.cell(bank_w - 4.0, 4.2, "Bank Details - NEW AGE NEWS", align="L", ln=0)

    bank_lines = [
        "Account Number: 14210200014115",
        "Bank: Federal Bank - Ernakulam/Kaloor Branch",
        "IFSC: FDRL0001421",
    ]
    by = yb + 7.5
    for bln in bank_lines:
        pdf.set_xy(left_x + 2.0, by)
        pdf.set_font("Helvetica", "", 7.4)
        pdf.cell(bank_w - 4.0, 4.2, bln, align="L", ln=0)
        by += 4.3

    half_gst = round(gst_amt / 2.0, 2)
    half_rate = round(gst_rate / 2.0, 2)
    summary_rows = [
        ("Gross Amount", f"{base_amt + premium_amt:,.2f}"),
        ("Trade Discount", f"-{discount_amt:,.2f}"),
        (f"CGST ({half_rate}%)", f"{half_gst:,.2f}"),
        (f"SGST ({half_rate}%)", f"{half_gst:,.2f}"),
        ("Net Amount", f"{net_amt:,.2f}"),
    ]
    sum_x0 = left_x + bank_w
    curr_sy = yb + 1.0
    for idx_s, (lbl, val_s) in enumerate(summary_rows):
        is_last = idx_s == len(summary_rows) - 1
        pdf.set_font("Helvetica", "B" if is_last else "", 7.4)
        pdf.set_xy(sum_x0 + 2.0, curr_sy)
        pdf.cell(44.0, 6.2, lbl, border="B" if not is_last else "TB", align="L", ln=0)
        pdf.set_xy(sum_x0 + 46.0, curr_sy)
        pdf.cell(34.0, 6.2, val_s, border="B" if not is_last else "TB", align="R", ln=0)
        curr_sy += 6.4

    # 6. Chargeable Amount, Terms & Signatory (Aligned strictly within 12mm..198mm)
    yn = yb + sum_h + 3.5
    pdf.set_xy(left_x, yn)
    pdf.set_font("Helvetica", "B", 8.0)
    pdf.cell(total_w, 4.5, f"Amount Chargeable (INR): Rs. {net_amt:,.2f}", align="L", ln=0)

    note_lines = [
        "Note:",
        "1. Remittance should be paid by NEFT/Cheque/DD in favor of New Age News.",
        "2. Only official receipts issued by us will be binding on us.",
        "3. Please quote the Bill Number in all future correspondence.",
        "4. Errors if any should be brought to our notice within 7 days from receipt of this bill.",
        "5. All disputes relating to this bill shall be subject to Ernakulam Jurisdiction.",
    ]
    ny = yn + 5.5
    for idx_n, nln in enumerate(note_lines):
        pdf.set_xy(left_x, ny)
        pdf.set_font("Helvetica", "B" if idx_n == 0 else "", 7.1)
        pdf.cell(total_w, 3.6, nln, align="L", ln=0)
        ny += 3.6

    sign_y = ny + 3.0
    pdf.set_xy(left_x, sign_y)
    pdf.set_font("Helvetica", "B", 8.0)
    pdf.cell(total_w / 2.0, 5.0, "E and OE", align="L", ln=0)
    pdf.set_xy(left_x + total_w / 2.0, sign_y)
    pdf.cell(total_w / 2.0, 5.0, "For New Age News - Authorized Signatory", align="R", ln=0)

    return bytes(pdf.output())


def render_newage_layout_html(page_title, issue_date_obj, articles_list, variant_idx=0):
    date_inner = issue_date_obj.strftime("%Y %B %d %A")
    if "Page 1" in page_title:
        top_html = (
            f'<div class="real-p1-top">'
            f'<div class="real-p1-left">{issue_date_obj.strftime("%Y")}<br>{issue_date_obj.strftime("%B").upper()}<br>{issue_date_obj.strftime("%d")}<br>{issue_date_obj.strftime("%A").upper()}<br>VOL 17 | ALL KERALA ₹10.00</div>'
            f'<div class="real-p1-center"><span class="real-p1-brand">newage</span><span class="real-p1-mal">ന്യൂ ഏജ്</span></div>'
            f'<div class="real-p1-right">www.fb.com/livenewage<br>teamnewage@gmail.com<br>www.livenewage.com</div>'
            f'</div>'
        )
    elif "Page 3" in page_title or "Editorial" in page_title:
        top_html = f'<div class="real-inner-top"><span>{date_inner}</span><span style="font-size:18px; letter-spacing:1px;">Editorial | ന്യൂഏജ്</span><span>Page 3</span></div>'
    elif "Page 8" in page_title or "Bussinestate" in page_title:
        top_html = f'<div class="real-bussinestate-top"><span style="font-size:20px; font-weight:900;">08 <span style="color:#dc2626;">ന്യൂഏജ്</span></span><span style="font-size:22px; font-weight:900; color:#1e3a8a; letter-spacing:1px;">Bussinestate</span><span style="font-size:12px; font-weight:700;">{date_inner}</span></div>'
    else:
        pg_num = "".join(filter(str.isdigit, page_title)) or "2"
        sec_name = page_title.split("(")[-1].replace(")", "") if "(" in page_title else page_title
        top_html = f'<div class="real-inner-top"><span>Page {pg_num} &nbsp;|&nbsp; <span style="color:#dc2626;">{sec_name}</span></span><span>{date_inner}</span></div>'

    items = list(articles_list or [])
    if variant_idx > 0 and len(items) > 1:
        shift = variant_idx % len(items)
        items = items[shift:] + items[:shift]

    body_grid_html = '<div class="np-8col-grid">'
    for idx, art in enumerate(items):
        art_id = str((art or {}).get("id", idx))
        img_b64 = st.session_state.get("article_images", {}).get(art_id)
        h_txt = str((art or {}).get("headline", "")).replace("<", "&lt;").replace(">", "&gt;")
        b_txt = str((art or {}).get("body", "")).replace("<", "&lt;").replace(">", "&gt;")

        if "Page 3" in page_title or "Editorial" in page_title:
            img_tag = (
                f'<img src="data:image/jpeg;base64,{img_b64}" style="width:100%; max-height:140px; object-fit:cover; margin-bottom:6px;">'
                if img_b64
                else ""
            )
            if idx == 0:
                body_grid_html += f'<div class="np-col-span-3" style="background:#fffbeb; padding:10px;"><div class="np-lead-headline">{h_txt}</div>{img_tag}<div class="np-ed-highlight">{b_txt[:180]}...</div><div class="np-single-col-body">{b_txt[:1400]}</div></div>'
            elif idx == 1:
                body_grid_html += f'<div class="np-col-span-3">{img_tag}<div class="np-sub-headline">{h_txt}</div><div class="np-multi-col-body">{b_txt[:1300]}</div></div>'
            else:
                body_grid_html += f'<div class="np-col-span-2-last">{img_tag}<div class="np-sub-headline">{h_txt}</div><div class="np-single-col-body">{b_txt[:700]}</div><div class="np-quotes-box"><div class="np-quotes-hdr">Quotes</div><div class="np-quotes-txt">"We have to learn to live with fewer imports and more exports, promoting national production."</div></div></div>'
        else:
            if idx == 0:
                img_tag = (
                    f'<img src="data:image/jpeg;base64,{img_b64}" style="width:100%; max-height:240px; object-fit:cover; margin-bottom:8px;">'
                    if img_b64
                    else ""
                )
                body_grid_html += f'<div class="np-col-span-4">{img_tag}<div class="np-lead-headline">{h_txt}</div><div class="np-multi-col-body">{b_txt[:1500]}</div></div>'
            else:
                col_cls = (
                    "np-col-span-2-last"
                    if (idx == 2 or (idx > 2 and (idx - 2) % 4 == 0))
                    else "np-col-span-2"
                )
                img_tag = (
                    f'<img src="data:image/jpeg;base64,{img_b64}" style="width:100%; max-height:135px; object-fit:cover; margin-bottom:6px;">'
                    if img_b64
                    else ""
                )
                body_grid_html += f'<div class="{col_cls}">{img_tag}<div class="np-sub-headline">{h_txt}</div><div class="np-single-col-body">{b_txt[:850]}</div></div>'
    body_grid_html += "</div>"

    total_pgs = len(st.session_state.get("custom_pages", []))
    if "Page 1" in page_title:
        foot_html = f'<div class="real-np-footer"><span>www.livenewage.com</span><span style="font-size:13px; font-weight:800;">0{total_pgs} Pages</span></div>'
    elif "Page 8" in page_title:
        foot_html = '<div class="real-np-footer"><span>Editorial & Marketing Office: SKRA-155, Katlakara West Road, Kaloor, Kochi-17 | RNI NO: KERMAL/2008/26584</span></div>'
    else:
        foot_html = '<div class="real-np-footer"><span>NewAge Business Daily | Kochi Edition</span><span>www.livenewage.com</span></div>'

    return f'<div class="real-np-sheet">{top_html}{body_grid_html}{foot_html}</div>'


def _template_page_to_pil(template_pdf_path, page_index):
    if fitz is None or not template_pdf_path or not os.path.exists(template_pdf_path):
        return None
    doc = None
    try:
        doc = fitz.open(template_pdf_path)
        if page_index < 0 or page_index >= len(doc):
            return None
        pix = doc[page_index].get_pixmap(dpi=150)
        return Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    except Exception:
        return None
    finally:
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass


def build_edition_pdf(confirmed_dict, issue_date_obj, template_pdf_path=None):
    confirmed_dict = confirmed_dict or {}
    pdf = FPDF(unit="mm", format=(350, 560))
    pdf.set_auto_page_break(auto=False)

    bold_mal_path, body_mal_path = get_newage_mal_fonts()
    head_fp = bold_mal_path or body_mal_path
    body_fp = body_mal_path or bold_mal_path

    date_label = issue_date_obj.strftime("%Y %B %d %A").upper()
    total_pg_count = len(st.session_state.get("custom_pages", []))
    logo_file = find_newage_logo_file()

    sorted_pages = sorted(confirmed_dict.keys())
    for p_idx, page_name in enumerate(sorted_pages):
        page_data = confirmed_dict.get(page_name) or {}
        articles = list(page_data.get("articles", []))
        variant_idx = page_data.get("variant", 0)
        if variant_idx > 0 and len(articles) > 1:
            shift = variant_idx % len(articles)
            articles = articles[shift:] + articles[:shift]

        pdf.add_page()
        tpl_img = _template_page_to_pil(template_pdf_path, p_idx) if page_data.get("keep_template", True) else None

        if tpl_img is not None:
            tmp_tpl = os.path.join(_BASE_DIR, f"temp_tpl_{p_idx}_{os.getpid()}.jpg")
            try:
                tpl_fitted = ImageOps.fit(tpl_img, (2480, 3968), method=Image.Resampling.LANCZOS)
                tpl_fitted.save(tmp_tpl, format="JPEG", quality=92)
                pdf.image(tmp_tpl, x=0, y=0, w=350, h=560)
            except Exception:
                pass
            finally:
                try:
                    if os.path.exists(tmp_tpl):
                        os.remove(tmp_tpl)
                except Exception:
                    pass

            if articles:
                overlay_x = 16
                overlay_y = 382
                overlay_w = 318
                overlay_h = 148
                pdf.set_fill_color(255, 255, 255)
                pdf.set_draw_color(15, 23, 42)
                pdf.set_line_width(0.5)
                pdf.rect(overlay_x, overlay_y, overlay_w, overlay_h, style="FD")

                slot_w = (overlay_w - 12) / 2.0
                for art_i, art in enumerate(articles[:2]):
                    sx = overlay_x + 4 + art_i * (slot_w + 4)
                    sy = overlay_y + 4
                    art_id = str((art or {}).get("id", art_i))
                    img_b64 = st.session_state.get("article_images", {}).get(art_id)

                    if img_b64:
                        tmp_ov = os.path.join(_BASE_DIR, f"temp_ov_{p_idx}_{art_i}_{os.getpid()}.jpg")
                        try:
                            im_b = _open_image_safe(base64.b64decode(img_b64))
                            im_b.save(tmp_ov, format="JPEG", quality=92)
                            pdf.image(tmp_ov, x=sx, y=sy, w=slot_w, h=48)
                            sy += 50
                        except Exception:
                            pass
                        finally:
                            try:
                                if os.path.exists(tmp_ov):
                                    os.remove(tmp_ov)
                            except Exception:
                                pass

                    h_img = _render_unicode_text_image(
                        (art or {}).get("headline", ""),
                        width_px=int(slot_w * 11.81),
                        font_path=head_fp,
                        font_size_px=48,
                        text_color=(0, 0, 0),
                        max_lines=3,
                    )
                    sy += _embed_pil_in_pdf(pdf, h_img, sx, sy, slot_w, tag=f"tpl_h_{p_idx}_{art_i}") + 2

                    rem_h_mm = max(14.0, (overlay_y + overlay_h - 4) - sy)
                    b_img = _render_unicode_text_image(
                        (art or {}).get("body", ""),
                        width_px=int(slot_w * 11.81),
                        font_path=body_fp,
                        font_size_px=34,
                        text_color=(30, 41, 59),
                        max_lines=max(2, int(rem_h_mm / 4.2)),
                    )
                    _embed_pil_in_pdf(pdf, b_img, sx, sy, slot_w, tag=f"tpl_b_{p_idx}_{art_i}")
            continue

        pdf.set_fill_color(255, 255, 255)
        pdf.rect(0, 0, 350, 560, style="F")

        pdf.set_draw_color(148, 163, 184)
        pdf.set_line_width(0.35)
        pdf.rect(9, 27.5, 332, 505)

        if "Page 1" in page_name:
            pdf.set_xy(10, 8.5)
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(30, 41, 59)
            pdf.cell(90, 4.5, f"{issue_date_obj.strftime('%Y %B %d').upper()}", ln=2)
            pdf.cell(90, 4.5, f"{issue_date_obj.strftime('%A').upper()} | VOL 17", ln=2)
            pdf.cell(90, 4.5, "ALL KERALA Rs. 10.00", ln=0)

            if logo_file:
                tmp_p1_l = os.path.join(_BASE_DIR, f"temp_p1_logo_{os.getpid()}.jpg")
                try:
                    with open(logo_file, "rb") as lf:
                        l_im = _open_image_safe(lf.read())
                    l_im.save(tmp_p1_l, format="JPEG", quality=92)
                    pdf.image(tmp_p1_l, x=132, y=5, w=86, h=20)
                except Exception:
                    b_img = _render_unicode_text_image("newage ന്യൂഏജ്", 1400, head_fp, 110, align="center", max_lines=1)
                    _embed_pil_in_pdf(pdf, b_img, 115, 6, 120, tag="p1_brand")
                finally:
                    try:
                        if os.path.exists(tmp_p1_l):
                            os.remove(tmp_p1_l)
                    except Exception:
                        pass
            else:
                b_img = _render_unicode_text_image("newage ന്യൂഏജ്", 1400, head_fp, 110, align="center", max_lines=1)
                _embed_pil_in_pdf(pdf, b_img, 115, 6, 120, tag="p1_brand")

            pdf.set_xy(250, 8.5)
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(30, 41, 59)
            pdf.cell(90, 4.5, "www.fb.com/livenewage", align="R", ln=2)
            pdf.cell(90, 4.5, "teamnewage@gmail.com", align="R", ln=2)
            pdf.cell(90, 4.5, "www.livenewage.com", align="R", ln=0)
        else:
            pdf.set_xy(11, 14)
            pdf.set_font("Helvetica", "B", 13)
            pdf.set_text_color(15, 23, 42)
            pdf.cell(165, 7, page_name.upper(), ln=0)
            pdf.set_font("Helvetica", "B", 11)
            pdf.cell(163, 7, date_label, align="R", ln=1)

        pdf.set_draw_color(15, 23, 42)
        pdf.set_line_width(1.0)
        pdf.line(9, 27.5, 341, 27.5)

        start_y = 31.5
        col_w = 79.0
        col_x = [11, 94.5, 178, 261.5]
        col_y = [start_y, start_y, start_y, start_y]

        pdf.set_draw_color(203, 213, 225)
        pdf.set_line_width(0.3)
        for lx in [92.5, 176, 259.5]:
            pdf.line(lx, start_y, lx, 530)

        for idx, art in enumerate(articles):
            art_id = str((art or {}).get("id", idx))
            img_b64 = st.session_state.get("article_images", {}).get(art_id)
            headline_txt = str((art or {}).get("headline", ""))
            body_txt = str((art or {}).get("body", ""))

            if idx == 0:
                x = col_x[0]
                y = col_y[0]
                lead_w = 162.5
                if img_b64:
                    tmp_img = os.path.join(_BASE_DIR, f"temp_lead_{art_id}_{os.getpid()}.jpg")
                    try:
                        img_bytes = base64.b64decode(img_b64)
                        pil_im = _open_image_safe(img_bytes)
                        pil_im.save(tmp_img, format="JPEG", quality=92)
                        pdf.image(tmp_img, x=x, y=y, w=lead_w, h=82)
                        y += 85
                    except Exception:
                        pass
                    finally:
                        try:
                            if os.path.exists(tmp_img):
                                os.remove(tmp_img)
                        except Exception:
                            pass

                h_pil = _render_unicode_text_image(
                    headline_txt,
                    width_px=int(lead_w * 11.81),
                    font_path=head_fp,
                    font_size_px=74,
                    text_color=(0, 0, 0),
                    max_lines=4,
                )
                y += _embed_pil_in_pdf(pdf, h_pil, x, y, lead_w, tag=f"lh_{p_idx}_{idx}") + 3

                mid_point = len(body_txt) // 2
                part1 = body_txt[:mid_point][:1100]
                part2 = body_txt[mid_point:][:1100]

                b1_pil = _render_unicode_text_image(
                    part1,
                    width_px=int(col_w * 11.81),
                    font_path=body_fp,
                    font_size_px=38,
                    text_color=(30, 41, 59),
                    max_lines=28,
                )
                b2_pil = _render_unicode_text_image(
                    part2,
                    width_px=int(col_w * 11.81),
                    font_path=body_fp,
                    font_size_px=38,
                    text_color=(30, 41, 59),
                    max_lines=28,
                )
                h0 = _embed_pil_in_pdf(pdf, b1_pil, col_x[0], y, col_w, tag=f"lb1_{p_idx}_{idx}")
                h1 = _embed_pil_in_pdf(pdf, b2_pil, col_x[1], y, col_w, tag=f"lb2_{p_idx}_{idx}")

                col_y[0] = y + h0 + 7
                col_y[1] = y + h1 + 7
            else:
                c_idx = col_y.index(min(col_y))
                x = col_x[c_idx]
                y = col_y[c_idx]
                if y > 500:
                    continue
                if y > start_y + 5:
                    pdf.set_draw_color(156, 163, 175)
                    pdf.set_line_width(0.4)
                    pdf.line(x, y - 3, x + col_w, y - 3)

                if img_b64:
                    tmp_img = os.path.join(_BASE_DIR, f"temp_std_{art_id}_{os.getpid()}.jpg")
                    try:
                        img_bytes = base64.b64decode(img_b64)
                        pil_im = _open_image_safe(img_bytes)
                        pil_im.save(tmp_img, format="JPEG", quality=92)
                        pdf.image(tmp_img, x=x, y=y, w=col_w, h=46)
                        y += 49
                    except Exception:
                        pass
                    finally:
                        try:
                            if os.path.exists(tmp_img):
                                os.remove(tmp_img)
                        except Exception:
                            pass

                sh_pil = _render_unicode_text_image(
                    headline_txt,
                    width_px=int(col_w * 11.81),
                    font_path=head_fp,
                    font_size_px=52,
                    text_color=(15, 23, 42),
                    max_lines=4,
                )
                y += _embed_pil_in_pdf(pdf, sh_pil, x, y, col_w, tag=f"sh_{p_idx}_{idx}") + 2

                rem_space = max(20.0, 524.0 - y)
                sb_pil = _render_unicode_text_image(
                    body_txt[:1150],
                    width_px=int(col_w * 11.81),
                    font_path=body_fp,
                    font_size_px=36,
                    text_color=(30, 41, 59),
                    max_lines=max(3, int(rem_space / 4.6)),
                )
                bh = _embed_pil_in_pdf(pdf, sb_pil, x, y, col_w, tag=f"sb_{p_idx}_{idx}")
                col_y[c_idx] = y + bh + 7

        pdf.set_draw_color(15, 23, 42)
        pdf.set_line_width(0.8)
        pdf.line(9, 532.5, 341, 532.5)
        pdf.set_xy(10, 536)
        if "Page 1" in page_name:
            pdf.set_font("Helvetica", "B", 11)
            pdf.cell(330, 6, f"0{total_pg_count} Pages", align="R")
        elif "Page 8" in page_name:
            pdf.set_font("Helvetica", "", 8)
            pdf.cell(
                330,
                5,
                "Editorial & Marketing Office: SKRA-155, Katlakara West Road, Kaloor, Kochi-17 | RNI NO: KERMAL/2008/26584",
                align="C",
            )
        else:
            pdf.set_font("Helvetica", "", 8.5)
            pdf.cell(330, 5, "NEWAGE ERP SUITE  |  www.livenewage.com", align="C")

    return bytes(pdf.output())