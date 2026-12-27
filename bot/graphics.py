from datetime import datetime
from collections import defaultdict
from zoneinfo import ZoneInfo
import io
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont
from .config import LOGO_PATH, BRAND_NAME, BRAND_SIGNATURE


def monthly_chart(events, months=12):
    now = datetime.now().astimezone()
    keys = []
    cursor = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    for offset in range(months - 1, -1, -1):
        year = cursor.year
        month = cursor.month - offset
        while month <= 0:
            year -= 1
            month += 12
        keys.append(f"{year:04d}-{month:02d}")
    totals = defaultdict(lambda: {"join": 0, "leave": 0})
    for item in events:
        try:
            dt = datetime.fromisoformat(item["created_at"].replace("Z", "+00:00")).astimezone()
            key = dt.strftime("%Y-%m")
            if key in keys:
                totals[key][item["event_type"]] += 1
        except (ValueError, KeyError, TypeError):
            continue
    labels, joins, leaves = [], [], []
    month_names = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    for key in keys:
        dt = datetime.strptime(key, "%Y-%m")
        labels.append(f"{month_names[dt.month - 1]} {dt.strftime('%y')}")
        joins.append(totals[key]["join"])
        leaves.append(totals[key]["leave"])
    plt.rcParams.update({"font.family": "DejaVu Sans"})
    fig, ax = plt.subplots(figsize=(11, 5.8), dpi=160)
    fig.patch.set_facecolor("#17191d")
    ax.set_facecolor("#202329")
    x = list(range(len(labels)))
    width = 0.36
    ax.bar([i - width/2 for i in x], joins, width, label="Entradas", color="#58b58a")
    ax.bar([i + width/2 for i in x], leaves, width, label="Salidas", color="#c96d6d")
    ax.set_xticks(x, labels, color="#e8e8e8")
    ax.tick_params(axis="y", colors="#c8c8c8")
    ax.grid(axis="y", alpha=0.16, color="white")
    ax.set_axisbelow(True)
    for spine in ax.spines.values(): spine.set_color("#555a63")
    ax.set_title("MOVIMIENTO DE PERSONAL · LA VANGUARDIA", color="#f0d98a", pad=18, fontsize=14, weight="bold")
    ax.set_ylabel("Número de miembros", color="#d5d5d5")
    ax.legend(facecolor="#202329", edgecolor="#555a63", labelcolor="white")
    fig.tight_layout(pad=2)
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)
    buffer.seek(0)
    current_key = keys[-1]
    return buffer, sum(joins), sum(leaves), totals[current_key]["join"], totals[current_key]["leave"]


def _font(size, bold=False):
    candidates = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"]
        if bold else
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf"]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()


def _wrap(draw, text, font, max_width):
    """Wrap without dropping text; preserve explicit paragraph breaks."""
    result = []
    for paragraph in str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not paragraph:
            result.append("")
            continue
        line = ""
        for word in paragraph.split():
            candidate = (line + " " + word).strip()
            if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width:
                line = candidate
            else:
                if line:
                    result.append(line)
                    line = ""
                # Even a single unusually long token is split instead of clipped.
                chunk = ""
                for char in word:
                    test = chunk + char
                    if chunk and draw.textbbox((0, 0), test, font=font)[2] > max_width:
                        result.append(chunk)
                        chunk = char
                    else:
                        chunk = test
                line = chunk
        if line:
            result.append(line)
    return result or [""]


def _background(width, height):
    canvas = Image.new("RGB", (width, height), "#17191d")
    draw = ImageDraw.Draw(canvas)
    for y in range(height):
        shade = int(24 + 14 * (y / max(height, 1)))
        draw.line((0, y, width, y), fill=(shade, shade, shade + 2))
    draw.rectangle((38, 38, width - 38, height - 38), outline="#b99b49", width=3)
    draw.rectangle((53, 53, width - 53, height - 53), outline="#51452a", width=1)
    if LOGO_PATH.exists():
        emblem = Image.open(LOGO_PATH).convert("RGBA")
        emblem.thumbnail((min(width // 3, 440), min(height // 3, 440)))
        emblem.putalpha(emblem.getchannel("A").point(lambda value: int(value * 0.13)))
        rgba = canvas.convert("RGBA")
        rgba.alpha_composite(emblem, (width - emblem.width - 85, height - emblem.height - 75))
        canvas = rgba.convert("RGB")
    return canvas, ImageDraw.Draw(canvas)


def _save(canvas):
    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG", optimize=True)
    buffer.seek(0)
    return buffer


def announcement_card(title: str, message: str) -> io.BytesIO:
    """Vertical black-and-gold announcement sheet with large, readable, untruncated copy."""
    # Narrower portrait canvas + larger fixed fonts: long copy increases canvas height,
    # never reduces typography to fit a fixed poster size.
    width = 1100
    margin = 88
    label_font, title_font, body_font, footer_font = _font(34, True), _font(86, True), _font(66), _font(30)
    scratch = Image.new("RGB", (width, 100), "#17191d")
    measure = ImageDraw.Draw(scratch)
    title_lines = _wrap(measure, title, title_font, width - 2 * margin)
    body_lines = _wrap(measure, message, body_font, width - 2 * margin)
    title_line_h, body_line_h = 108, 94
    top = 110
    body_start = top + 210 + len(title_lines) * title_line_h
    footer_y = body_start + len(body_lines) * body_line_h + 135
    height = max(1900, footer_y + 150)
    canvas, draw = _background(width, height)
    draw.text((margin, top), BRAND_NAME.upper(), font=label_font, fill="#d8c17a")
    draw.line((margin, top + 55, width - margin, top + 55), fill="#a88c42", width=3)
    y = top + 120
    for line in title_lines:
        draw.text((margin, y), line, font=title_font, fill="#f3e7bd")
        y += title_line_h
    y += 30
    draw.line((margin, y, width - margin, y), fill="#6c5a31", width=2)
    y += 55
    for line in body_lines:
        draw.text((margin, y), line, font=body_font, fill="#e6e2d7")
        y += body_line_h
    footer_y = height - 145
    draw.line((margin, footer_y, width - margin, footer_y), fill="#6c5a31", width=2)
    draw.text((margin, footer_y + 35), BRAND_SIGNATURE, font=footer_font, fill="#d8c17a")
    return _save(canvas)

def event_card(title: str, message: str, scheduled: bool = False) -> io.BytesIO:
    """Large horizontal black-and-gold event sheet; all copy stays readable and visible."""
    # Wide landscape event canvas. Font sizes remain fixed regardless of copy length;
    # only the canvas height grows when additional lines are needed.
    width = 2200
    margin = 145
    label_font, title_font = _font(38, True), _font(104, True)
    body_font, footer_font = _font(70), _font(32)
    scratch = Image.new("RGB", (width, 100), "#17191d")
    measure = ImageDraw.Draw(scratch)
    title_lines = _wrap(measure, title, title_font, width - 2 * margin)
    body_lines = _wrap(measure, message, body_font, width - 2 * margin)
    top = 95
    title_start = 255
    title_line_h = 126
    body_top = title_start + len(title_lines) * title_line_h + 85
    body_line_h = 102
    body_height = len(body_lines) * body_line_h
    footer_y = body_top + body_height + 100
    height = max(1120, footer_y + 140)
    canvas, draw = _background(width, height)
    draw.text((margin, top), BRAND_NAME.upper(), font=footer_font, fill="#d8c17a")
    label = "CRONOGRAMA OFICIAL" if scheduled else "CONVOCATORIA OFICIAL"
    draw.text((margin, 155), label, font=label_font, fill="#d8c17a")
    draw.line((margin, 215, width - margin, 215), fill="#a88c42", width=3)
    y = title_start
    for line in title_lines:
        draw.text((margin, y), line, font=title_font, fill="#f3e7bd")
        y += title_line_h
    y = body_top
    for line in body_lines:
        draw.text((margin, y), line, font=body_font, fill="#e6e2d7")
        y += body_line_h
    footer_y = body_top + body_height + 60
    draw.line((margin, footer_y, width - margin, footer_y), fill="#6c5a31", width=2)
    draw.text((margin, footer_y + 30), BRAND_SIGNATURE, font=footer_font, fill="#d8c17a")
    return _save(canvas)



def _paginate_text(text: str, width: int, font, max_lines: int):
    scratch = Image.new("RGB", (width, 100), "#17191d")
    draw = ImageDraw.Draw(scratch)
    lines = _wrap(draw, text, font, width)
    return ["\n".join(lines[i:i + max_lines]) for i in range(0, len(lines), max_lines)] or [""]


def announcement_pages(title: str, message: str):
    """Return fixed-typography portrait pages; overflow continues on its own page."""
    width, margin = 1100, 88
    body_font = _font(66)
    chunks = _paginate_text(message, width - 2 * margin, body_font, 13)
    total = len(chunks)
    pages = []
    for index, chunk in enumerate(chunks, 1):
        page_title = title if index == 1 else f"{title} · CONTINUACIÓN"
        card = announcement_card(page_title, chunk)
        pages.append(card.getvalue())
    return pages


def event_pages(title: str, message: str, scheduled: bool = False):
    """Return fixed-typography landscape pages; each page preserves the full copy."""
    width, margin = 2200, 145
    body_font = _font(70)
    chunks = _paginate_text(message, width - 2 * margin, body_font, 7)
    pages = []
    for index, chunk in enumerate(chunks, 1):
        page_title = title if index == 1 else f"{title} · CONTINUACIÓN"
        card = event_card(page_title, chunk, scheduled=scheduled)
        pages.append(card.getvalue())
    return pages
