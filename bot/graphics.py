from datetime import datetime
from pathlib import Path
from collections import defaultdict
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

    labels = []
    joins, leaves = [], []
    for key in keys:
        dt = datetime.strptime(key, "%Y-%m")
        month_names = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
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
    for spine in ax.spines.values():
        spine.set_color("#555a63")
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

def announcement_card(title: str, message: str) -> io.BytesIO:
    # A branded banner with the supplied crest used as a translucent watermark.
    width, height = 1200, 675
    canvas = Image.new("RGB", (width, height), "#17191d")
    draw = ImageDraw.Draw(canvas)
    for y in range(height):
        shade = int(25 + 13 * (y / height))
        draw.line((0, y, width, y), fill=(shade, shade, shade + 2))
    draw.rectangle((38, 38, width-38, height-38), outline="#b99b49", width=3)
    draw.rectangle((52, 52, width-52, height-52), outline="#51452a", width=1)

    try:
        font_bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 46)
        font_regular = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 27)
        font_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
    except OSError:
        font_bold = font_regular = font_small = ImageFont.load_default()

    if LOGO_PATH.exists():
        emblem = Image.open(LOGO_PATH).convert("RGBA")
        emblem.thumbnail((430, 430))
        alpha = emblem.getchannel("A").point(lambda p: int(p * 0.20))
        emblem.putalpha(alpha)
        canvas_rgba = canvas.convert("RGBA")
        canvas_rgba.alpha_composite(emblem, (width - emblem.width - 80, height - emblem.height - 70))
        canvas = canvas_rgba.convert("RGB")
        draw = ImageDraw.Draw(canvas)

    draw.text((82, 88), BRAND_NAME, font=font_small, fill="#d8c17a")
    draw.line((82, 128, width-82, 128), fill="#a88c42", width=2)
    safe_title = title[:90]
    draw.text((82, 175), safe_title, font=font_bold, fill="#f3e7bd")
    # Keep banner readable; full message remains in the Discord embed.
    preview = message.replace("\n", " ")
    if len(preview) > 160:
        preview = preview[:157] + "..."
    words, lines, line = preview.split(), [], ""
    for word in words:
        candidate = (line + " " + word).strip()
        if draw.textbbox((0, 0), candidate, font=font_regular)[2] > 980:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    for idx, text_line in enumerate(lines[:3]):
        draw.text((84, 270 + idx*46), text_line, font=font_regular, fill="#e1e1e1")
    draw.line((82, height-115, width-82, height-115), fill="#6c5a31", width=1)
    draw.text((82, height-92), BRAND_SIGNATURE, font=font_small, fill="#d8c17a")
    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer
