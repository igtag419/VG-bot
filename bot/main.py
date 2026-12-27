import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import discord
from discord import app_commands
from discord.ext import commands, tasks
from .config import DISCORD_TOKEN, LOGO_PATH, BRAND_NAME, BRAND_SIGNATURE, validate_config
from .database import Database
from .views import SetupHome, is_config_admin
from .graphics import monthly_chart, announcement_card, event_card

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

def has_event_permission(member: discord.Member, settings: dict) -> bool:
    if member.guild_permissions.administrator or member.guild_permissions.manage_guild:
        return True
    allowed = {int(x) for x in (settings.get("event_officer_role_ids") or [])}
    return bool(allowed) and any(role.id in allowed for role in member.roles)


def event_roles(guild: discord.Guild, settings: dict, role_ids=None):
    roles = []
    for raw_id in (role_ids if role_ids is not None else settings.get("event_role_ids")) or []:
        try:
            role = guild.get_role(int(raw_id))
        except (TypeError, ValueError):
            role = None
        if role and not role.is_default() and role not in roles:
            roles.append(role)
    return roles


def event_embed(title: str, message: str, event_at: datetime, scheduled: bool = False):
    embed = discord.Embed(
        title=title,
        description=message,
        color=0xC6A84A,
    )
    embed.add_field(
        name="FECHA Y HORA",
        value=f"<t:{int(event_at.timestamp())}:F>\n<t:{int(event_at.timestamp())}:R>",
        inline=False,
    )
    embed.set_author(name=f"{BRAND_NAME} · {'CRONOGRAMA OFICIAL' if scheduled else 'CONVOCATORIA OFICIAL'}")
    embed.set_footer(text=BRAND_SIGNATURE)
    return embed


async def publish_event_message(channel, guild, title, description, event_at, settings, scheduled=False, role_ids=None):
    # La misma selección de roles se aplica a eventos inmediatos y a las dos
    # publicaciones de un evento programado. En los programados se conserva
    # la selección guardada al crearlos.
    roles = event_roles(guild, settings, role_ids=role_ids)
    content = " ".join(role.mention for role in roles) or None
    allowed = discord.AllowedMentions(everyone=False, users=False, roles=roles, replied_user=False)
    # En Discord se publica únicamente el ping y el cartel adjunto: sin embed
    # duplicado, miniatura ni texto repetido fuera de la imagen.
    card = event_card(title, description, event_at, scheduled=scheduled)
    return await channel.send(
        content=content,
        file=discord.File(card, filename="evento_vanguardia.png"),
        allowed_mentions=allowed,
    )


@tasks.loop(seconds=30)
async def scheduled_event_worker():
    if db is None:
        return
    now = datetime.now(timezone.utc)
    try:
        for item in db.pending_scheduled_events():
            try:
                event_at = datetime.fromisoformat(item["event_at"].replace("Z", "+00:00"))
                if event_at.tzinfo is None:
                    event_at = event_at.replace(tzinfo=timezone.utc)
                guild = bot.get_guild(int(item["guild_id"]))
                if guild is None:
                    continue
                settings = db.get_settings(guild.id)
                if not item.get("schedule_sent"):
                    channel = guild.get_channel(int(item["schedule_channel_id"]))
                    if channel:
                        posted = await publish_event_message(channel, guild, item["title"], item["description"], event_at, settings, scheduled=True, role_ids=item.get("role_ids"))
                        db.schedule_message_deletion(guild.id, channel.id, posted.id, (event_at + timedelta(hours=12)).isoformat())
                        db.mark_event_stage(item["id"], schedule_sent=True)
                if not item.get("reminder_sent") and now < event_at and now >= event_at - timedelta(hours=4):
                    channel = guild.get_channel(int(item["event_channel_id"]))
                    if channel:
                        posted = await publish_event_message(channel, guild, item["title"], item["description"], event_at, settings, scheduled=True, role_ids=item.get("role_ids"))
                        db.schedule_message_deletion(guild.id, channel.id, posted.id, (event_at + timedelta(hours=12)).isoformat())
                        db.mark_event_stage(item["id"], reminder_sent=True)
                if now >= event_at:
                    db.mark_event_stage(item["id"], completed=True)
            except Exception:
                log.exception("Error procesando evento programado %s", item.get("id"))
        # Elimina publicaciones vencidas de forma persistente, incluso tras reinicios de Railway.
        for deletion in db.due_message_deletions(now.isoformat()):
            try:
                guild = bot.get_guild(int(deletion["guild_id"]))
                if guild is None:
                    continue
                channel = guild.get_channel(int(deletion["channel_id"]))
                if channel is None:
                    continue
                try:
                    message = await channel.fetch_message(int(deletion["message_id"]))
                    await message.delete()
                except discord.NotFound:
                    # Ya no existe: se limpia de la cola sin volver a intentarlo.
                    pass
                except discord.Forbidden:
                    # Se conserva para reintentar si se corrigen los permisos del bot.
                    log.warning("Sin permiso para borrar el mensaje %s; se reintentará.", deletion["message_id"])
                    continue
                db.remove_message_deletion(deletion["message_id"])
            except Exception:
                log.exception("No se pudo eliminar el mensaje programado %s", deletion.get("message_id"))
    except Exception:
        log.exception("No se pudieron consultar los eventos programados o las eliminaciones")


@scheduled_event_worker.before_loop
async def before_scheduled_event_worker():
    await bot.wait_until_ready()


@bot.event
async def on_ready():
    log.info("Conectado como %s (%s)", bot.user, bot.user.id)
    if not scheduled_event_worker.is_running():
        scheduled_event_worker.start()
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
            "bienvenida, eventos y permisos. Los cambios se guardan automáticamente."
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
    # Solo se envían las menciones configuradas y el cartel vertical adjunto.
    # El texto íntegro del anuncio está renderizado dentro de la imagen.
    card = announcement_card(titulo, mensaje)

    # Discord renders normal URLs as clickable links. Event URLs are clickable too;
    # the calendar reaction is a visual cue, not an RSVP action.
    import re
    event_link = bool(re.search(r"(discord\.com/events/|discord\.gg/)", mensaje, re.I))
    content = mentions if mentions else None
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        posted = await channel.send(content=content, file=discord.File(card, filename="comunicado_vanguardia.png"), allowed_mentions=allowed)
        if event_link:
            try:
                await posted.add_reaction("📅")
            except discord.HTTPException:
                pass
        await interaction.followup.send(f"Comunicado publicado correctamente en {channel.mention}.", ephemeral=True)
    except Exception:
        log.exception("Error publicando anuncio")
        await interaction.followup.send("No se pudo publicar el anuncio. Comprueba los permisos del bot en el canal.", ephemeral=True)

@bot.tree.command(name="evento", description="Publica un evento oficial de La Vanguardia")
@app_commands.guild_only()
@app_commands.describe(titulo="Título del evento", mensaje="Descripción e información del evento", fecha_hora="Fecha y hora: AAAA-MM-DD HH:MM, hora de Madrid")
async def evento(interaction: discord.Interaction, titulo: app_commands.Range[str, 1, 200], mensaje: app_commands.Range[str, 1, 3500], fecha_hora: str):
    settings = db.get_settings(interaction.guild_id)
    if not isinstance(interaction.user, discord.Member) or not has_event_permission(interaction.user, settings):
        await interaction.response.send_message("No tienes un rol de oficial autorizado para publicar eventos.", ephemeral=True); return
    channel_id = settings.get("event_channel_id")
    channel = interaction.guild.get_channel(int(channel_id)) if channel_id else None
    if channel is None:
        await interaction.response.send_message("Configura primero el canal de eventos en /setup → Eventos.", ephemeral=True); return
    try:
        tz = ZoneInfo(settings.get("timezone") or "Europe/Madrid")
        event_at = datetime.strptime(fecha_hora, "%Y-%m-%d %H:%M").replace(tzinfo=tz)
    except ValueError:
        await interaction.response.send_message("Formato incorrecto. Usa AAAA-MM-DD HH:MM, por ejemplo 2027-01-05 19:30.", ephemeral=True); return
    if event_at <= datetime.now(timezone.utc):
        await interaction.response.send_message("La fecha del evento debe estar en el futuro.", ephemeral=True); return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        posted = await publish_event_message(channel, interaction.guild, titulo, mensaje, event_at, settings)
        db.schedule_message_deletion(interaction.guild_id, channel.id, posted.id, (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat())
        await interaction.followup.send(f"Evento publicado correctamente en {channel.mention}. El mensaje se eliminará automáticamente dentro de 12 horas.", ephemeral=True)
    except Exception:
        log.exception("Error publicando evento")
        await interaction.followup.send("No se pudo publicar el evento. Comprueba los permisos del bot en ese canal.", ephemeral=True)


@bot.tree.command(name="programar-evento", description="Programa un evento y sus dos publicaciones automáticas")
@app_commands.guild_only()
@app_commands.describe(titulo="Título del evento", mensaje="Descripción e información del evento", fecha_hora="Fecha y hora: AAAA-MM-DD HH:MM, hora de Madrid")
async def programar_evento(interaction: discord.Interaction, titulo: app_commands.Range[str, 1, 200], mensaje: app_commands.Range[str, 1, 3500], fecha_hora: str):
    settings = db.get_settings(interaction.guild_id)
    if not isinstance(interaction.user, discord.Member) or not has_event_permission(interaction.user, settings):
        await interaction.response.send_message("No tienes un rol de oficial autorizado para programar eventos.", ephemeral=True); return
    schedule_id, event_id = settings.get("event_schedule_channel_id"), settings.get("event_channel_id")
    schedule_channel = interaction.guild.get_channel(int(schedule_id)) if schedule_id else None
    event_channel = interaction.guild.get_channel(int(event_id)) if event_id else None
    if schedule_channel is None or event_channel is None:
        await interaction.response.send_message("Configura los dos canales en /setup → Eventos: cronograma y recordatorios.", ephemeral=True); return
    try:
        tz = ZoneInfo(settings.get("timezone") or "Europe/Madrid")
        event_at = datetime.strptime(fecha_hora, "%Y-%m-%d %H:%M").replace(tzinfo=tz)
    except ValueError:
        await interaction.response.send_message("Formato incorrecto. Usa AAAA-MM-DD HH:MM, por ejemplo 2027-01-05 19:30.", ephemeral=True); return
    if event_at <= datetime.now(timezone.utc):
        await interaction.response.send_message("La fecha del evento debe estar en el futuro.", ephemeral=True); return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        saved = db.create_scheduled_event(interaction.guild_id, interaction.user.id, titulo, mensaje, event_at.astimezone(timezone.utc).isoformat(), schedule_channel.id, event_channel.id, [str(r.id) for r in event_roles(interaction.guild, settings)])
        if not saved:
            raise RuntimeError("Supabase no devolvió el evento creado")
        schedule_post = await publish_event_message(schedule_channel, interaction.guild, titulo, mensaje, event_at, settings, scheduled=True, role_ids=saved.get("role_ids"))
        db.schedule_message_deletion(interaction.guild_id, schedule_channel.id, schedule_post.id, (event_at + timedelta(hours=12)).isoformat())
        db.mark_event_stage(saved["id"], schedule_sent=True)
        # Si quedan cuatro horas o menos, el recordatorio se publica al programarlo; no se espera ni se duplica.
        if datetime.now(timezone.utc) >= event_at.astimezone(timezone.utc) - timedelta(hours=4):
            reminder_post = await publish_event_message(event_channel, interaction.guild, titulo, mensaje, event_at, settings, scheduled=True, role_ids=saved.get("role_ids"))
            db.schedule_message_deletion(interaction.guild_id, event_channel.id, reminder_post.id, (event_at + timedelta(hours=12)).isoformat())
            db.mark_event_stage(saved["id"], reminder_sent=True)
        await interaction.followup.send(f"Evento programado. Publicación inicial: {schedule_channel.mention}. Recordatorio: {event_channel.mention} cuando falten 4 horas.", ephemeral=True)
    except Exception:
        log.exception("Error programando evento")
        await interaction.followup.send("No se pudo programar el evento. Revisa Supabase y los permisos de ambos canales.", ephemeral=True)


@bot.tree.command(name="mis-eventos-programados", description="Muestra los próximos eventos programados")
@app_commands.guild_only()
async def mis_eventos_programados(interaction: discord.Interaction):
    settings = db.get_settings(interaction.guild_id)
    if not isinstance(interaction.user, discord.Member) or not has_event_permission(interaction.user, settings):
        await interaction.response.send_message("No tienes permiso para consultar el cronograma.", ephemeral=True); return
    rows = db.list_upcoming_events(interaction.guild_id)
    if not rows:
        await interaction.response.send_message("No hay eventos futuros pendientes.", ephemeral=True); return
    embed = discord.Embed(title="Próximos eventos programados", color=0xC6A84A)
    for row in rows[:10]:
        dt = datetime.fromisoformat(row["event_at"].replace("Z", "+00:00"))
        embed.add_field(name=row["title"], value=f"<t:{int(dt.timestamp())}:F> · <t:{int(dt.timestamp())}:R>\nCronograma: {'Publicado' if row.get('schedule_sent') else 'Pendiente'} · Recordatorio: {'Publicado' if row.get('reminder_sent') else 'Pendiente'}", inline=False)
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="vanguardia-ayuda", description="Muestra los comandos disponibles")
@app_commands.guild_only()
async def ayuda(interaction: discord.Interaction):
    embed = discord.Embed(title="Vanguardia Bot · Ayuda", color=0xC6A84A)
    embed.add_field(name="/setup", value="Abre la configuración administrativa.", inline=False)
    embed.add_field(name="/estadisticas", value="Publica la gráfica de entradas y salidas.", inline=False)
    embed.add_field(name="/anuncio", value="Publica un comunicado oficial con los roles configurados.", inline=False)
    embed.add_field(name="/evento", value="Publica un evento; requiere rango de oficial autorizado.", inline=False)
    embed.add_field(name="/programar-evento", value="Publica en el cronograma al programarlo y envía recordatorio 4 horas antes.", inline=False)
    embed.add_field(name="/mis-eventos-programados", value="Consulta los próximos eventos pendientes.", inline=False)
    await interaction.response.send_message(embed=embed, ephemeral=True)

def main():
    global db
    validate_config()
    db = Database()
    bot.run(DISCORD_TOKEN)

if __name__ == "__main__":
    main()
