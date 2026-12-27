import discord
from discord import ui
from .database import Database

def is_config_admin(member: discord.Member, settings: dict) -> bool:
    if member.guild_permissions.administrator or member.guild_permissions.manage_guild:
        return True
    allowed = {int(x) for x in (settings.get("admin_role_ids") or [])}
    return any(role.id in allowed for role in member.roles)

class SetupHome(ui.View):
    def __init__(self, db: Database, guild_id: int, owner_id: int):
        super().__init__(timeout=300)
        self.db, self.guild_id, self.owner_id = db, guild_id, owner_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Este panel pertenece a otro administrador.", ephemeral=True)
            return False
        return True

    @ui.button(label="Estadísticas", emoji="📊", style=discord.ButtonStyle.primary, row=0)
    async def stats(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_message(
            "Selecciona el canal donde se publicarán los informes estadísticos.",
            view=StatsChannelView(self.db, self.guild_id), ephemeral=True
        )

    @ui.button(label="Anuncios", emoji="📢", style=discord.ButtonStyle.primary, row=0)
    async def announcements(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_message(
            "Configura el canal de anuncios y los roles que podrán ser mencionados.",
            view=AnnouncementSetupView(self.db, self.guild_id), ephemeral=True
        )

    @ui.button(label="Bienvenida", emoji="👋", style=discord.ButtonStyle.primary, row=1)
    async def welcome(self, interaction: discord.Interaction, button: ui.Button):
        settings = self.db.get_settings(self.guild_id)
        enabled = bool(settings.get("welcome_enabled", True))
        await interaction.response.send_message(
            f"Estado actual: **{'Activada' if enabled else 'Desactivada'}**. "
            "Usa los controles para cambiarlo y elegir el canal de soporte.",
            view=WelcomeSetupView(self.db, self.guild_id), ephemeral=True
        )

    @ui.button(label="Permisos", emoji="🛡️", style=discord.ButtonStyle.secondary, row=1)
    async def permissions(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_message(
            "Selecciona los roles que podrán administrar este bot.",
            view=AdminRolesView(self.db, self.guild_id), ephemeral=True
        )

    @ui.button(label="Ver configuración", emoji="⚙️", style=discord.ButtonStyle.secondary, row=2)
    async def summary(self, interaction: discord.Interaction, button: ui.Button):
        s = self.db.get_settings(self.guild_id)
        def channel(cid):
            return f"<#{cid}>" if cid else "No configurado"
        roles = ", ".join(f"<@&{r}>" for r in (s.get("announcement_role_ids") or [])) or "Ninguno"
        admins = ", ".join(f"<@&{r}>" for r in (s.get("admin_role_ids") or [])) or "Administradores nativos"
        embed = discord.Embed(title="Configuración de Vanguardia Bot", color=0xC6A84A)
        embed.add_field(name="Canal de estadísticas", value=channel(s.get("stats_channel_id")))
        embed.add_field(name="Canal de anuncios", value=channel(s.get("announcement_channel_id")))
        embed.add_field(name="Roles mencionados", value=roles, inline=False)
        embed.add_field(name="Canal de soporte", value=channel(s.get("support_channel_id")))
        embed.add_field(name="Roles administradores", value=admins, inline=False)
        embed.add_field(name="Mensajes privados", value="Activados" if s.get("welcome_enabled", True) else "Desactivados")
        await interaction.response.send_message(embed=embed, ephemeral=True)

class StatsChannelView(ui.View):
    def __init__(self, db, guild_id):
        super().__init__(timeout=180); self.db=db; self.guild_id=guild_id
    @ui.select(cls=ui.ChannelSelect, placeholder="Canal de estadísticas", channel_types=[discord.ChannelType.text])
    async def choose(self, interaction, select):
        self.db.save_settings(self.guild_id, stats_channel_id=str(select.values[0].id))
        await interaction.response.send_message(f"Canal de estadísticas guardado: {select.values[0].mention}", ephemeral=True)

class AnnouncementSetupView(ui.View):
    def __init__(self, db, guild_id):
        super().__init__(timeout=180); self.db=db; self.guild_id=guild_id
    @ui.select(cls=ui.ChannelSelect, placeholder="Canal de anuncios", channel_types=[discord.ChannelType.text], row=0)
    async def choose_channel(self, interaction, select):
        self.db.save_settings(self.guild_id, announcement_channel_id=str(select.values[0].id))
        await interaction.response.send_message(f"Canal de anuncios guardado: {select.values[0].mention}", ephemeral=True)
    @ui.select(cls=ui.RoleSelect, placeholder="Roles que se mencionarán en los anuncios", min_values=0, max_values=25, row=1)
    async def choose_roles(self, interaction, select):
        self.db.save_settings(self.guild_id, announcement_role_ids=[str(r.id) for r in select.values])
        await interaction.response.send_message(
            "Roles de notificación guardados: " + (", ".join(r.mention for r in select.values) or "ninguno"),
            ephemeral=True
        )

class WelcomeMessageModal(ui.Modal, title="Editar mensaje de bienvenida"):
    def __init__(self, db, guild_id, current_message):
        super().__init__(timeout=180)
        self.db, self.guild_id = db, guild_id
        self.message_input = ui.TextInput(
            label="Texto del mensaje privado",
            style=discord.TextStyle.paragraph,
            default=current_message,
            max_length=1800,
            required=True
        )
        self.add_item(self.message_input)

    async def on_submit(self, interaction: discord.Interaction):
        self.db.save_settings(self.guild_id, welcome_message=str(self.message_input.value))
        await interaction.response.send_message("Texto de bienvenida actualizado.", ephemeral=True)


class WelcomeSetupView(ui.View):
    def __init__(self, db, guild_id):
        super().__init__(timeout=180); self.db=db; self.guild_id=guild_id
    @ui.button(label="Activar", style=discord.ButtonStyle.success, row=0)
    async def enable(self, interaction, button):
        self.db.save_settings(self.guild_id, welcome_enabled=True)
        await interaction.response.send_message("Mensajes de bienvenida activados.", ephemeral=True)
    @ui.button(label="Desactivar", style=discord.ButtonStyle.danger, row=0)
    async def disable(self, interaction, button):
        self.db.save_settings(self.guild_id, welcome_enabled=False)
        await interaction.response.send_message("Mensajes de bienvenida desactivados.", ephemeral=True)
    @ui.button(label="Editar mensaje", style=discord.ButtonStyle.secondary, row=0)
    async def edit_message(self, interaction, button):
        settings = self.db.get_settings(self.guild_id)
        await interaction.response.send_modal(
            WelcomeMessageModal(self.db, self.guild_id, settings.get("welcome_message") or
                "Bienvenido a la vanguardia, por favor, para ser incorporado correctamente, vaya al canal de tickets/soporte y solicite la formación básica, atentamente Comando Viper, gracias.")
        )
    @ui.select(cls=ui.ChannelSelect, placeholder="Canal de tickets/soporte", channel_types=[discord.ChannelType.text], row=1)
    async def support_channel(self, interaction, select):
        self.db.save_settings(self.guild_id, support_channel_id=str(select.values[0].id))
        await interaction.response.send_message(f"Canal de soporte guardado: {select.values[0].mention}", ephemeral=True)

class AdminRolesView(ui.View):
    def __init__(self, db, guild_id):
        super().__init__(timeout=180); self.db=db; self.guild_id=guild_id
    @ui.select(cls=ui.RoleSelect, placeholder="Roles autorizados para usar /setup y /anuncio", min_values=0, max_values=25)
    async def choose(self, interaction, select):
        self.db.save_settings(self.guild_id, admin_role_ids=[str(r.id) for r in select.values])
        await interaction.response.send_message(
            "Permisos guardados. Los administradores nativos de Discord siempre conservan acceso.",
            ephemeral=True
        )
