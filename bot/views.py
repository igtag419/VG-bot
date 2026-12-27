import discord
from discord import ui
from .database import Database


def is_config_admin(member: discord.Member, settings: dict) -> bool:
    if member.guild_permissions.administrator or member.guild_permissions.manage_guild:
        return True
    allowed = {int(x) for x in (settings.get("admin_role_ids") or [])}
    return any(role.id in allowed for role in member.roles)


class RolePickerView(ui.View):
    """Selector paginado que enumera los roles normales del servidor sin depender del RoleSelect nativo."""
    def __init__(self, db, guild: discord.Guild, setting_key: str, title: str):
        super().__init__(timeout=240)
        self.db, self.guild, self.setting_key, self.title = db, guild, setting_key, title
        self.roles = sorted([r for r in guild.roles if not r.is_default() and not r.managed], key=lambda r: r.position, reverse=True)
        self.selected = {int(x) for x in (db.get_settings(guild.id).get(setting_key) or [])}
        self.page = 0
        self.pages = max(1, (len(self.roles) + 24) // 25)
        self._refresh()

    def _refresh(self):
        self.clear_items()
        start = self.page * 25
        page_roles = self.roles[start:start + 25]
        options = [discord.SelectOption(label=r.name[:100], value=str(r.id), default=r.id in self.selected, description=f"ID: {r.id}") for r in page_roles]
        if options:
            select = ui.Select(placeholder=f"{self.title} · Página {self.page + 1}/{self.pages}", min_values=0, max_values=len(options), options=options, row=0)
            select.callback = self._select_callback
            self.add_item(select)
        prev = ui.Button(label="Anterior", style=discord.ButtonStyle.secondary, disabled=self.page == 0, row=1)
        prev.callback = self._prev
        self.add_item(prev)
        nxt = ui.Button(label="Siguiente", style=discord.ButtonStyle.secondary, disabled=self.page >= self.pages - 1, row=1)
        nxt.callback = self._next
        self.add_item(nxt)
        save = ui.Button(label="Guardar selección", style=discord.ButtonStyle.success, row=1)
        save.callback = self._save
        self.add_item(save)

    async def _select_callback(self, interaction: discord.Interaction):
        visible_ids = {r.id for r in self.roles[self.page * 25:(self.page + 1) * 25]}
        self.selected.difference_update(visible_ids)
        self.selected.update(int(v) for v in interaction.data.get("values", []))
        self._refresh()
        await interaction.response.edit_message(content=self._description(), view=self)

    async def _prev(self, interaction):
        self.page = max(0, self.page - 1); self._refresh()
        await interaction.response.edit_message(content=self._description(), view=self)

    async def _next(self, interaction):
        self.page = min(self.pages - 1, self.page + 1); self._refresh()
        await interaction.response.edit_message(content=self._description(), view=self)

    async def _save(self, interaction):
        valid = {r.id for r in self.roles}
        chosen = sorted(self.selected.intersection(valid))
        self.db.save_settings(self.guild.id, **{self.setting_key: [str(x) for x in chosen]})
        await interaction.response.edit_message(content=f"Selección guardada: **{len(chosen)} roles**.", view=None)

    def _description(self):
        return f"**{self.title}**\nSeleccionados: {len(self.selected)} · Página {self.page + 1}/{self.pages}. Marca los roles de esta página y pulsa Guardar selección cuando termines."


class SetupHome(ui.View):
    def __init__(self, db: Database, guild_id: int, owner_id: int):
        super().__init__(timeout=300); self.db, self.guild_id, self.owner_id = db, guild_id, owner_id

    async def interaction_check(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Este panel pertenece a otro administrador.", ephemeral=True); return False
        return True

    @ui.button(label="Estadísticas", emoji="📊", style=discord.ButtonStyle.primary, row=0)
    async def stats(self, interaction, button):
        await interaction.response.send_message("Selecciona el canal donde se publicarán los informes estadísticos.", view=StatsChannelView(self.db, self.guild_id), ephemeral=True)

    @ui.button(label="Anuncios", emoji="📢", style=discord.ButtonStyle.primary, row=0)
    async def announcements(self, interaction, button):
        await interaction.response.send_message("Configura el canal de anuncios y los roles que podrán ser mencionados.", view=AnnouncementSetupView(self.db, self.guild_id), ephemeral=True)

    @ui.button(label="Bienvenida", emoji="👋", style=discord.ButtonStyle.primary, row=1)
    async def welcome(self, interaction, button):
        settings = self.db.get_settings(self.guild_id); enabled = bool(settings.get("welcome_enabled", True))
        await interaction.response.send_message(f"Estado actual: **{'Activada' if enabled else 'Desactivada'}**.", view=WelcomeSetupView(self.db, self.guild_id), ephemeral=True)

    @ui.button(label="Permisos", emoji="🛡️", style=discord.ButtonStyle.secondary, row=1)
    async def permissions(self, interaction, button):
        await interaction.response.send_message("Selecciona los roles que podrán administrar este bot.", view=AdminRolesView(self.db, self.guild_id), ephemeral=True)

    @ui.button(label="Eventos", emoji="📅", style=discord.ButtonStyle.primary, row=2)
    async def events(self, interaction, button):
        await interaction.response.send_message("Configura los dos canales del cronograma, los roles mencionados y los oficiales autorizados para publicar eventos.", view=EventSetupView(self.db, self.guild_id), ephemeral=True)

    @ui.button(label="Ver configuración", emoji="⚙️", style=discord.ButtonStyle.secondary, row=2)
    async def summary(self, interaction, button):
        s = self.db.get_settings(self.guild_id)
        def channel(cid): return f"<#{cid}>" if cid else "No configurado"
        embed = discord.Embed(title="Configuración de Vanguardia Bot", color=0xC6A84A)
        embed.add_field(name="Canal de estadísticas", value=channel(s.get("stats_channel_id")))
        embed.add_field(name="Canal de anuncios", value=channel(s.get("announcement_channel_id")))
        embed.add_field(name="Roles de anuncios", value=self._roles(s.get("announcement_role_ids")), inline=False)
        embed.add_field(name="Cronograma inicial", value=channel(s.get("event_schedule_channel_id")))
        embed.add_field(name="Recordatorios de eventos", value=channel(s.get("event_channel_id")))
        embed.add_field(name="Roles de eventos", value=self._roles(s.get("event_role_ids")), inline=False)
        embed.add_field(name="Oficiales autorizados", value=self._roles(s.get("event_officer_role_ids")), inline=False)
        embed.add_field(name="Región horaria de eventos", value=s.get("timezone") or "Europe/Madrid", inline=False)
        embed.add_field(name="Canal de soporte", value=channel(s.get("support_channel_id")))
        embed.add_field(name="Roles administradores", value=self._roles(s.get("admin_role_ids")), inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @staticmethod
    def _roles(ids): return ", ".join(f"<@&{r}>" for r in (ids or [])) or "Ninguno"


class StatsChannelView(ui.View):
    def __init__(self, db, guild_id): super().__init__(timeout=180); self.db=db; self.guild_id=guild_id
    @ui.select(cls=ui.ChannelSelect, placeholder="Canal de estadísticas", channel_types=[discord.ChannelType.text])
    async def choose(self, interaction, select):
        self.db.save_settings(self.guild_id, stats_channel_id=str(select.values[0].id)); await interaction.response.send_message(f"Canal de estadísticas guardado: {select.values[0].mention}", ephemeral=True)


class AnnouncementSetupView(ui.View):
    def __init__(self, db, guild_id): super().__init__(timeout=180); self.db=db; self.guild_id=guild_id
    @ui.select(cls=ui.ChannelSelect, placeholder="Canal de anuncios", channel_types=[discord.ChannelType.text], row=0)
    async def choose_channel(self, interaction, select):
        self.db.save_settings(self.guild_id, announcement_channel_id=str(select.values[0].id)); await interaction.response.send_message(f"Canal de anuncios guardado: {select.values[0].mention}", ephemeral=True)
    @ui.button(label="Seleccionar roles mencionados", style=discord.ButtonStyle.secondary, row=1)
    async def choose_roles(self, interaction, button):
        await interaction.response.send_message("Selecciona los roles. Puedes recorrer todas las páginas y guardar al terminar.", view=RolePickerView(self.db, interaction.guild, "announcement_role_ids", "Roles mencionados en anuncios"), ephemeral=True)


class EventSetupView(ui.View):
    def __init__(self, db, guild_id): super().__init__(timeout=180); self.db=db; self.guild_id=guild_id
    @ui.select(cls=ui.ChannelSelect, placeholder="Canal donde se anuncia al programar", channel_types=[discord.ChannelType.text], row=0)
    async def schedule_channel(self, interaction, select):
        self.db.save_settings(self.guild_id, event_schedule_channel_id=str(select.values[0].id)); await interaction.response.send_message(f"Canal de cronograma guardado: {select.values[0].mention}", ephemeral=True)
    @ui.select(cls=ui.ChannelSelect, placeholder="Canal del recordatorio 4 horas antes", channel_types=[discord.ChannelType.text], row=1)
    async def event_channel(self, interaction, select):
        self.db.save_settings(self.guild_id, event_channel_id=str(select.values[0].id)); await interaction.response.send_message(f"Canal de recordatorios guardado: {select.values[0].mention}", ephemeral=True)
    @ui.button(label="Roles que recibirán ping", style=discord.ButtonStyle.secondary, row=2)
    async def roles(self, interaction, button):
        await interaction.response.send_message("Selecciona los rangos que recibirán ping tanto en /evento como en las publicaciones del cronograma y el aviso de cuatro horas. Esta selección se aplica a las tres publicaciones.", view=RolePickerView(self.db, interaction.guild, "event_role_ids", "Roles que recibirán ping en eventos y cronograma"), ephemeral=True)
    @ui.button(label="Oficiales autorizados", style=discord.ButtonStyle.secondary, row=2)
    async def officers(self, interaction, button):
        await interaction.response.send_message("Selecciona los rangos que podrán utilizar /evento y /programar-evento.", view=RolePickerView(self.db, interaction.guild, "event_officer_role_ids", "Oficiales autorizados"), ephemeral=True)
    @ui.select(placeholder="Región horaria para programar eventos", row=3, options=[
        discord.SelectOption(label="España peninsular · Madrid", value="Europe/Madrid"),
        discord.SelectOption(label="Canarias", value="Atlantic/Canary"),
        discord.SelectOption(label="Argentina · Buenos Aires", value="America/Argentina/Buenos_Aires"),
        discord.SelectOption(label="México · Ciudad de México", value="America/Mexico_City"),
        discord.SelectOption(label="Colombia · Bogotá", value="America/Bogota"),
        discord.SelectOption(label="Chile · Santiago", value="America/Santiago"),
        discord.SelectOption(label="Perú · Lima", value="America/Lima"),
        discord.SelectOption(label="Venezuela · Caracas", value="America/Caracas"),
        discord.SelectOption(label="Uruguay · Montevideo", value="America/Montevideo"),
        discord.SelectOption(label="Brasil · São Paulo", value="America/Sao_Paulo"),
        discord.SelectOption(label="Estados Unidos · Nueva York", value="America/New_York"),
        discord.SelectOption(label="Estados Unidos · Los Ángeles", value="America/Los_Angeles"),
        discord.SelectOption(label="Reino Unido · Londres", value="Europe/London"),
        discord.SelectOption(label="Francia · París", value="Europe/Paris"),
        discord.SelectOption(label="UTC", value="UTC"),
    ])
    async def timezone_select(self, interaction: discord.Interaction, select: ui.Select):
        from zoneinfo import ZoneInfo
        timezone_name = select.values[0]
        ZoneInfo(timezone_name)
        self.db.save_settings(self.guild_id, timezone=timezone_name)
        await interaction.response.send_message(f"Región horaria guardada: **{timezone_name}**. Las fechas introducidas en /programar-evento se interpretarán con esta región.", ephemeral=True)


class WelcomeMessageModal(ui.Modal, title="Editar mensaje de bienvenida"):
    def __init__(self, db, guild_id, current_message):
        super().__init__(timeout=180); self.db, self.guild_id = db, guild_id
        self.message_input = ui.TextInput(label="Texto del mensaje privado", style=discord.TextStyle.paragraph, default=current_message, max_length=1800, required=True); self.add_item(self.message_input)
    async def on_submit(self, interaction):
        self.db.save_settings(self.guild_id, welcome_message=str(self.message_input.value)); await interaction.response.send_message("Texto de bienvenida actualizado.", ephemeral=True)


class WelcomeSetupView(ui.View):
    def __init__(self, db, guild_id): super().__init__(timeout=180); self.db=db; self.guild_id=guild_id
    @ui.button(label="Activar", style=discord.ButtonStyle.success, row=0)
    async def enable(self, interaction, button): self.db.save_settings(self.guild_id, welcome_enabled=True); await interaction.response.send_message("Mensajes de bienvenida activados.", ephemeral=True)
    @ui.button(label="Desactivar", style=discord.ButtonStyle.danger, row=0)
    async def disable(self, interaction, button): self.db.save_settings(self.guild_id, welcome_enabled=False); await interaction.response.send_message("Mensajes de bienvenida desactivados.", ephemeral=True)
    @ui.button(label="Editar mensaje", style=discord.ButtonStyle.secondary, row=0)
    async def edit_message(self, interaction, button):
        settings=self.db.get_settings(self.guild_id)
        await interaction.response.send_modal(WelcomeMessageModal(self.db, self.guild_id, settings.get("welcome_message") or "Bienvenido a la vanguardia, por favor, para ser incorporado correctamente, vaya al canal de tickets/soporte y solicite la formación básica, atentamente Comando Viper, gracias."))
    @ui.select(cls=ui.ChannelSelect, placeholder="Canal de tickets/soporte", channel_types=[discord.ChannelType.text], row=1)
    async def support_channel(self, interaction, select): self.db.save_settings(self.guild_id, support_channel_id=str(select.values[0].id)); await interaction.response.send_message(f"Canal de soporte guardado: {select.values[0].mention}", ephemeral=True)


class AdminRolesView(ui.View):
    def __init__(self, db, guild_id): super().__init__(timeout=180); self.db=db; self.guild_id=guild_id
    @ui.button(label="Seleccionar roles administradores", style=discord.ButtonStyle.secondary)
    async def choose(self, interaction, button):
        await interaction.response.send_message("Selecciona los roles que podrán administrar el bot.", view=RolePickerView(self.db, interaction.guild, "admin_role_ids", "Roles administradores"), ephemeral=True)


class PublicDocumentView(ui.View):
    """Public first page; each reader starts a private, independently navigable copy."""
    def __init__(self, pages, filename: str):
        super().__init__(timeout=7 * 24 * 60 * 60)
        self.pages = pages
        self.filename = filename

        previous = ui.Button(
            label="Anterior", emoji="◀️",
            style=discord.ButtonStyle.secondary, disabled=True
        )
        following = ui.Button(
            label="Siguiente", emoji="▶️",
            style=discord.ButtonStyle.primary, disabled=len(pages) <= 1
        )
        following.callback = self._open_private_navigation
        self.add_item(previous)
        self.add_item(following)

    async def _open_private_navigation(self, interaction: discord.Interaction):
        import io
        # The public first page remains untouched. Each click creates a separate
        # ephemeral paginator starting at page 2 for the interacting member.
        view = PrivateDocumentView(self.pages, self.filename, interaction.user.id, 1)
        await interaction.response.send_message(
            content=view.status(),
            file=discord.File(io.BytesIO(self.pages[1]), filename=self.filename),
            view=view,
            ephemeral=True,
        )


class PrivateDocumentView(ui.View):
    """Paginator bound to one user and one ephemeral message; never edits the public post."""
    def __init__(self, pages, filename: str, owner_id: int, page: int = 0):
        super().__init__(timeout=15 * 60)
        self.pages, self.filename, self.owner_id, self.page = pages, filename, owner_id, page
        self._refresh()

    def status(self):
        return f"📄 **Página {self.page + 1} de {len(self.pages)}**"

    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Esta navegación privada pertenece a otra persona. Cada miembro dispone de su propia copia.", ephemeral=True)
            return False
        return True

    def _refresh(self):
        self.clear_items()
        previous = ui.Button(label="Anterior", emoji="◀️", style=discord.ButtonStyle.secondary, disabled=self.page == 0)
        following = ui.Button(label="Siguiente", emoji="▶️", style=discord.ButtonStyle.primary, disabled=self.page >= len(self.pages) - 1)
        previous.callback = self._previous
        following.callback = self._next
        self.add_item(previous)
        self.add_item(following)

    async def _show_page(self, interaction):
        import io
        self._refresh()
        await interaction.response.edit_message(
            content=self.status(),
            attachments=[discord.File(io.BytesIO(self.pages[self.page]), filename=self.filename)],
            view=self,
        )

    async def _previous(self, interaction):
        self.page = max(0, self.page - 1)
        await self._show_page(interaction)

    async def _next(self, interaction):
        self.page = min(len(self.pages) - 1, self.page + 1)
        await self._show_page(interaction)
