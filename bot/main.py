import logging
from datetime import datetime
from zoneinfo import ZoneInfo
import discord
from discord import app_commands
from discord.ext import commands
from .config import DISCORD_TOKEN, LOGO_PATH, BRAND_NAME, BRAND_SIGNATURE, validate_config
from .database import Database
from .views import SetupHome, is_config_admin
from .graphics import monthly_chart, announcement_card

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("vanguardia")

intents = discord.Intents.default()
intents.members = True
intents.guilds = True
bot = commands.Bot(command_prefix="!", intents=intents)
db = None

DEFAULT_WELCOME = (
    "Bienvenido a la vanguardia, por favor, para ser incorporado correctamente, "
    "vaya al canal de tickets/soporte y solicite la formación básica, "
    "atentamente Comando Viper, gracias."
)

def check_admin(interaction: discord.Interaction, settings: dict) -> bool:
    if not isinstance(interaction.user, discord.Member):
        return False
    return is_config_admin(interaction.user, settings)

@bot.event
async def on_ready():
    log.info("Conectado como %s (%s)", bot.user, bot.user.id)
    try:
        synced = await bot.tree.sync()
        log.info("Comandos slash sincronizados: %s", len(synced))
    except Exception:
        log.exception("No se pudieron sincronizar los comandos")

@bot.event
async def on_member_join(member: discord.Member):
    try:
        db.record_member_event(member.guild.id, member.id, "join")
        settings = db.get_settings(member.guild.id)
        if not settings.get("welcome_enabled", True):
            return
        message = settings.get("welcome_message") or DEFAULT_WELCOME
        support_id = settings.get("support_channel_id")
        if support_id:
            message += f"\n\nCanal de tickets/soporte: <#{support_id}>"
        try:
            await member.send(message)
        except discord.Forbidden:
            log.info("No se pudo enviar bienvenida por DM a %s: DMs cerrados", member)
    except Exception:
        log.exception("Error procesando entrada de miembro")

@bot.event
async def on_member_remove(member: discord.Member):
    try:
        db.record_member_event(member.guild.id, member.id, "leave")
    except Exception:
        log.exception("Error registrando salida de miembro")

@bot.tree.command(name="setup", description="Abre el panel de configuración de Vanguardia Bot")
@app_commands.guild_only()
async def setup(interaction: discord.Interaction):
    settings = db.get_settings(interaction.guild_id)
    if not check_admin(interaction, settings):
        await interaction.response.send_message("No tienes permisos para configurar Vanguardia Bot.", ephemeral=True)
        return
    embed = discord.Embed(
        title="VANGUARDIA BOT · CENTRO DE CONFIGURACIÓN",
        description=(
            "Selecciona un apartado para configurar estadísticas, anuncios, "
            "bienvenida y permisos. Los cambios se guardan automáticamente."
        ),
        color=0xC6A84A
    )
    if LOGO_PATH.exists():
        embed.set_thumbnail(url="attachment://emblema_vanguardia.png")
        await interaction.response.send_message(
            embed=embed, view=SetupHome(db, interaction.guild_id, interaction.user.id),
            file=discord.File(LOGO_PATH, filename="emblema_vanguardia.png"), ephemeral=True
        )
    else:
        await interaction.response.send_message(embed=embed, view=SetupHome(db, interaction.guild_id, interaction.user.id), ephemeral=True)

@bot.tree.command(name="estadisticas", description="Publica las estadísticas mensuales de entradas y salidas")
@app_commands.guild_only()
async def estadisticas(interaction: discord.Interaction):
    settings = db.get_settings(interaction.guild_id)
    if not check_admin(interaction, settings):
        await interaction.response.send_message("No tienes permisos para publicar estadísticas.", ephemeral=True)
        return
    channel_id = settings.get("stats_channel_id")
    if not channel_id:
        await interaction.response.send_message("Primero configura el canal en /setup → Estadísticas.", ephemeral=True)
        return
    channel = interaction.guild.get_channel(int(channel_id))
    if channel is None:
        await interaction.response.send_message("El canal configurado ya no existe. Reconfigúralo en /setup.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        events = db.get_monthly_stats(interaction.guild_id, 12)
        chart, joins, leaves, current_joins, current_leaves = monthly_chart(events, 12)
        current_month = datetime.now(ZoneInfo(settings.get("timezone") or "Europe/Madrid")).strftime("%m/%Y")
        embed = discord.Embed(
            title=f"Estadísticas de personal · {current_month}",
            description=(
                f"**Entradas registradas (12 meses):** {joins}\n"
                f"**Salidas registradas (12 meses):** {leaves}\n"
                f"**Balance:** {joins - leaves:+d}\n\n"
                "La gráfica muestra el movimiento mensual de los últimos 12 meses."
            ),
            color=0xC6A84A
        )
        embed.set_image(url="attachment://estadisticas.png")
        embed.set_footer(text=BRAND_SIGNATURE)
        await channel.send(embed=embed, file=discord.File(chart, filename="estadisticas.png"))
        await interaction.followup.send(f"Informe publicado en {channel.mention}.", ephemeral=True)
    except Exception:
        log.exception("Error generando estadísticas")
        await interaction.followup.send("No se pudo generar el informe. Revisa los registros del bot y la conexión con Supabase.", ephemeral=True)

@bot.tree.command(name="anuncio", description="Publica un comunicado oficial de La Vanguardia")
@app_commands.guild_only()
@app_commands.describe(titulo="Título del comunicado", mensaje="Texto del comunicado; los enlaces serán clicables")
async def anuncio(interaction: discord.Interaction, titulo: app_commands.Range[str, 1, 200], mensaje: app_commands.Range[str, 1, 3500]):
    settings = db.get_settings(interaction.guild_id)
    if not check_admin(interaction, settings):
        await interaction.response.send_message("No tienes permisos para publicar anuncios.", ephemeral=True)
        return
    channel_id = settings.get("announcement_channel_id")
    if not channel_id:
        await interaction.response.send_message("Primero configura el canal de anuncios en /setup → Anuncios.", ephemeral=True)
        return
    channel = interaction.guild.get_channel(int(channel_id))
    if channel is None:
        await interaction.response.send_message("El canal configurado ya no existe. Reconfigúralo en /setup.", ephemeral=True)
        return

    roles = []
    for role_id in settings.get("announcement_role_ids") or []:
        role = interaction.guild.get_role(int(role_id))
        if role and role not in roles and not role.is_default():
            roles.append(role)

    mentions = " ".join(role.mention for role in roles)
    allowed = discord.AllowedMentions(everyone=False, users=False, roles=roles, replied_user=False)
    embed = discord.Embed(title=titulo, description=mensaje, color=int(settings.get("brand_color") or 0xC6A84A))
    embed.set_author(name=f"{BRAND_NAME} · COMUNICADO OFICIAL")
    embed.set_footer(text=BRAND_SIGNATURE)
    if LOGO_PATH.exists():
        embed.set_thumbnail(url="attachment://emblema_vanguardia.png")

    card = announcement_card(titulo, mensaje)
    embed.set_image(url="attachment://comunicado_vanguardia.png")
    files = [
        discord.File(card, filename="comunicado_vanguardia.png"),
        discord.File(LOGO_PATH, filename="emblema_vanguardia.png")
    ] if LOGO_PATH.exists() else [discord.File(card, filename="comunicado_vanguardia.png")]

    # Discord renders normal URLs as clickable links. Event URLs are clickable too;
    # the calendar reaction is a visual cue, not an RSVP action.
    import re
    event_link = bool(re.search(r"(discord\.com/events/|discord\.gg/)", mensaje, re.I))
    content = mentions if mentions else None
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        posted = await channel.send(content=content, embed=embed, files=files, allowed_mentions=allowed)
        if event_link:
            try:
                await posted.add_reaction("📅")
            except discord.HTTPException:
                pass
        await interaction.followup.send(f"Comunicado publicado correctamente en {channel.mention}.", ephemeral=True)
    except Exception:
        log.exception("Error publicando anuncio")
        await interaction.followup.send("No se pudo publicar el anuncio. Comprueba los permisos del bot en el canal.", ephemeral=True)

@bot.tree.command(name="vanguardia-ayuda", description="Muestra los comandos disponibles")
@app_commands.guild_only()
async def ayuda(interaction: discord.Interaction):
    embed = discord.Embed(title="Vanguardia Bot · Ayuda", color=0xC6A84A)
    embed.add_field(name="/setup", value="Abre la configuración administrativa.", inline=False)
    embed.add_field(name="/estadisticas", value="Publica la gráfica de entradas y salidas.", inline=False)
    embed.add_field(name="/anuncio", value="Publica un comunicado oficial con los roles configurados.", inline=False)
    await interaction.response.send_message(embed=embed, ephemeral=True)

def main():
    global db
    validate_config()
    db = Database()
    bot.run(DISCORD_TOKEN)

if __name__ == "__main__":
    main()
