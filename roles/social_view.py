import io
import os
import re
from datetime import datetime
import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps
from core.state_manager import IMAGE_EXTS, SOCIAL_TEMPLATES, UPLOAD_EXTS, instant_backup
from core.pdf_studio import (
    _open_image_safe,
    _paste_logo_no_crop,
    _render_unicode_text_image,
    get_newage_mal_fonts,
)


def _build_trimmed_social_card(
    headline,
    subtext="",
    page_tag="NEWAGE EXCLUSIVE",
    template_name="Broadsheet Lead Card",
    uploaded_img_bytes=None,
    info_stat="NEWAGE BUSINESS BRIEF",
    card_ratio="Mobile Vertical (1080x1350)",
):
    width = 1080
    max_height = 1920 if "9:16" in str(card_ratio or "") else 1350

    palettes = {
        "Broadsheet Lead Card": {
            "bg": (246, 243, 236),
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
    bold_p, body_p = get_newage_mal_fonts()

    def load_f(fp, sz):
        if fp and os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, sz)
            except Exception:
                pass
        return ImageFont.load_default()

    logo_f = load_f(bold_p, 42)
    badge_f = load_f(bold_p, 22)
    foot_f = load_f(bold_p, 22)

    canvas = Image.new("RGB", (width, max_height + 600), color=p["bg"])
    draw = ImageDraw.Draw(canvas)

    draw.rectangle([0, 0, width, 124], fill=p["top_bar"])
    draw.rounded_rectangle([24, 14, 330, 110], radius=10, fill=(255, 255, 255))
    _paste_logo_no_crop(canvas, draw, 30, 18, 294, 88, logo_f, badge_f, (249, 115, 22))

    dt_str = datetime.now().strftime("%d %b %Y").upper()
    tag_img = _render_unicode_text_image(
        f"{page_tag}  •  {dt_str}",
        width_px=680,
        font_path=bold_p or body_p,
        font_size_px=24,
        text_color=(251, 146, 60),
        bg_color=p["top_bar"],
        max_lines=1,
        font_weight=700,
    )
    if tag_img is not None:
        canvas.paste(tag_img, (354, 20))

    info_img = _render_unicode_text_image(
        str(info_stat or "NEWAGE BUSINESS BRIEF"),
        width_px=680,
        font_path=bold_p or body_p,
        font_size_px=26,
        text_color=(255, 255, 255),
        bg_color=p["top_bar"],
        max_lines=1,
        font_weight=700,
    )
    if info_img is not None:
        canvas.paste(info_img, (354, 62))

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
        canvas.paste(fitted, (40, y_cursor))
        draw.rectangle([40, y_cursor, width - 40, y_cursor + p_h], outline=p["top_bar"], width=3)
        y_cursor += p_h + 18

    inner_w = width - 128
    h_img = _render_unicode_text_image(
        headline,
        width_px=inner_w,
        font_path=bold_p or body_p,
        font_size_px=44 if photo is None else 38,
        text_color=p["head_fg"],
        bg_color=p["head_bg"],
        line_spacing=1.34,
        max_lines=5 if photo is None else 4,
        font_weight=800,
    )
    if h_img is not None:
        h_box_h = h_img.height + 32
        draw.rounded_rectangle(
            [40, y_cursor, width - 40, y_cursor + h_box_h],
            radius=12,
            fill=p["head_bg"],
            outline=p["top_bar"],
            width=2,
        )
        draw.rectangle([40, y_cursor, 54, y_cursor + h_box_h], fill=p["accent"])
        canvas.paste(h_img, (68, y_cursor + 16))
        y_cursor += h_box_h + 16

    if subtext and subtext.strip():
        s_img = _render_unicode_text_image(
            subtext.strip(),
            width_px=inner_w,
            font_path=body_p or bold_p,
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
            canvas.paste(s_img, (68, y_cursor + 15))
            y_cursor += s_box_h + 18

    foot_h = 66
    foot_top = y_cursor + 8
    final_h = foot_top + foot_h

    draw.rectangle([0, foot_top, width, final_h], fill=p["foot_bg"])
    draw.rectangle([0, foot_top, width, foot_top + 4], fill=p["strip_bg"])
    draw.text((44, foot_top + 20), "www.livenewage.com", fill=p["foot_fg"], font=foot_f)

    cropped = canvas.crop((0, 0, width, final_h))
    out = io.BytesIO()
    cropped.save(out, format="PNG", optimize=True)
    return out.getvalue()


def render_social_view(active_nav, current_user):
    st.subheader("📱 Social Media Editor — NEWAGE Card Studio")

    if active_nav != "Social Card Generator":
        return

    with st.expander("📝 Card Builder Controls (Expand / Minimize)", expanded=True):
        sc1, sc2 = st.columns([1.15, 1])
        with sc1:
            with st.container(border=True):
                sm_headline = st.text_area("News Headline (Required)", height=105, key="sm_headline_in")
                sm_body = st.text_area("News Content / Key Summary (Malayalam / Summary)", height=120, key="sm_body_in")
                sm_img = st.file_uploader(
                    "Upload Photo / Image (.avif, .webp, .png, .jpg) / Webpage File (Optional)",
                    type=UPLOAD_EXTS,
                    key="sm_card_img_up",
                )
                sm_ratio = st.selectbox(
                    "Card Format",
                    ["Mobile Vertical (1080x1350)", "Story / Reels Vertical (1080x1920)"],
                    index=0,
                    key="sm_ratio_sel",
                )
                sm_tpl = st.selectbox("Select Newspaper Style Template", SOCIAL_TEMPLATES, key="sm_tpl_sel")
                sm_tag = st.text_input("Section Badge", value="NEWAGE EXCLUSIVE", key="sm_tag_in")
                sm_info = st.text_input("Infographic Highlight / Metric", value="KERALA BUSINESS DESK", key="sm_info_in")

                if st.button("🎨 Generate NEWAGE Social Card", type="primary", use_container_width=True):
                    if sm_headline.strip():
                        img_raw = None
                        if sm_img is not None and sm_img.name.lower().endswith(IMAGE_EXTS):
                            img_raw = bytes(sm_img.getbuffer())
                        card_bytes = _build_trimmed_social_card(
                            headline=sm_headline.strip(),
                            subtext=sm_body.strip(),
                            page_tag=sm_tag.strip() or "NEWAGE EXCLUSIVE",
                            template_name=sm_tpl,
                            uploaded_img_bytes=img_raw,
                            info_stat=sm_info.strip() or "NEWAGE BUSINESS BRIEF",
                            card_ratio=sm_ratio,
                        )
                        st.session_state["last_social_card"] = card_bytes
                        st.session_state["last_social_headline"] = sm_headline.strip()
                        instant_backup(
                            "social_card",
                            {
                                "headline": sm_headline.strip(),
                                "template": sm_tpl,
                                "format": sm_ratio,
                                "info_stat": sm_info.strip(),
                                "user": current_user,
                            },
                        )
                        st.rerun()
                    else:
                        st.warning("Please enter a news headline.")

        with sc2:
            with st.container(border=True):
                card_img_bytes = st.session_state.get("last_social_card")
                if card_img_bytes:
                    hc1, hc2 = st.columns([5, 1])
                    with hc1:
                        st.markdown("##### 🖼️ Card Preview")
                    with hc2:
                        if st.button("✕", key="sm_close_prev_btn", help="Close Preview"):
                            st.session_state["last_social_card"] = None
                            st.rerun()

                    st.image(card_img_bytes, use_container_width=True)
                    fname_slug = re.sub(
                        r"[^A-Za-z0-9_-]+", "_", (st.session_state.get("last_social_headline") or "NewAge_Card")[:28]
                    ).strip("_") or "NewAge_Card"
                    st.download_button(
                        label="📥 Download Social Card (.PNG)",
                        data=card_img_bytes,
                        file_name=f"{fname_slug}_{datetime.now().strftime('%Y%m%d_%H%M')}.png",
                        mime="image/png",
                        type="primary",
                        use_container_width=True,
                    )
                else:
                    st.info("Enter a headline and news summary, choose a style, and click Generate.")