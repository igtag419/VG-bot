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
    """Vertical black-and-gold announcement sheet; height expands to fit all copy."""
    width = 1200
    margin = 92
    label_font, title_font, body_font, footer_font = _font(24, True), _font(52, True), _font(32), _font(21)
    scratch = Image.new("RGB", (width, 100), "#17191d")
    measure = ImageDraw.Draw(scratch)
    title_lines = _wrap(measure, title, title_font, width - 2 * margin)
    body_lines = _wrap(measure, message, body_font, width - 2 * margin)
    title_line_h, body_line_h = 70, 52
    top = 88
    body_start = top + 166 + len(title_lines) * title_line_h
    footer_y = body_start + len(body_lines) * body_line_h + 105
    height = max(1450, footer_y + 105)
    canvas, draw = _background(width, height)
    draw.text((margin, top), BRAND_NAME.upper(), font=label_font, fill="#d8c17a")
    draw.line((margin, top + 45, width - margin, top + 45), fill="#a88c42", width=2)
    y = top + 100
    for line in title_lines:
        draw.text((margin, y), line, font=title_font, fill="#f3e7bd")
        y += title_line_h
    y += 24
    draw.line((margin, y, width - margin, y), fill="#6c5a31", width=2)
    y += 42
    for line in body_lines:
        draw.text((margin, y), line, font=body_font, fill="#e6e2d7")
        y += body_line_h
    footer_y = height - 125
    draw.line((margin, footer_y, width - margin, footer_y), fill="#6c5a31", width=1)
    draw.text((margin, footer_y + 28), BRAND_SIGNATURE, font=footer_font, fill="#d8c17a")
    return _save(canvas)


def event_card(title: str, message: str, scheduled: bool = False) -> io.BytesIO:
    """Horizontal black-and-gold event sheet. Date/time are deliberately sent separately in the schedule."""
    width = 2400
    margin = 120
    label_font, title_font = _font(26, True), _font(58, True)
    body_font, footer_font = _font(26), _font(21)
    scratch = Image.new("RGB", (width, 100), "#17191d")
    measure = ImageDraw.Draw(scratch)
    title_lines = _wrap(measure, title, title_font, width - 2 * margin)
    top = 82
    title_start = 218
    title_end = title_start + len(title_lines) * 76
    body_top = title_end + 52
    inner_width = width - 2 * margin
    one_column = _wrap(measure, message, body_font, inner_width)
    multi_column = len(one_column) > 13
    if multi_column:
        column_gap = 48
        column_width = (inner_width - 2 * column_gap) // 3
        all_lines = _wrap(measure, message, body_font, column_width)
        chunk = (len(all_lines) + 2) // 3
        columns = [all_lines[i * chunk:(i + 1) * chunk] for i in range(3)]
        body_line_h = 43
        body_height = max((len(column) for column in columns), default=0) * body_line_h
    else:
        columns = [one_column]
        column_width = inner_width
        body_line_h = 50
        body_height = len(one_column) * body_line_h
    footer_y = body_top + body_height + 95
    height = max(850, footer_y + 110)
    canvas, draw = _background(width, height)
    draw.text((margin, top), BRAND_NAME.upper(), font=footer_font, fill="#d8c17a")
    label = "CRONOGRAMA OFICIAL" if scheduled else "CONVOCATORIA OFICIAL"
    draw.text((margin, 132), label, font=label_font, fill="#d8c17a")
    draw.line((margin, 178, width - margin, 178), fill="#a88c42", width=2)
    y = title_start
    for line in title_lines:
        draw.text((margin, y), line, font=title_font, fill="#f3e7bd")
        y += 76
    if multi_column:
        x_positions = [margin + i * (column_width + 48) for i in range(3)]
        for col_index, lines in enumerate(columns):
            y = body_top
            for line in lines:
                draw.text((x_positions[col_index], y), line, font=body_font, fill="#e6e2d7")
                y += body_line_h
    else:
        y = body_top
        for line in columns[0]:
            draw.text((margin, y), line, font=body_font, fill="#e6e2d7")
            y += body_line_h
    footer_y = body_top + body_height + 55
    draw.line((margin, footer_y, width - margin, footer_y), fill="#6c5a31", width=1)
    draw.text((margin, footer_y + 25), BRAND_SIGNATURE, font=footer_font, fill="#d8c17a")
    return _save(canvas)
