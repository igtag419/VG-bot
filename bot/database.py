from supabase import create_client, Client
from .config import SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY

class Database:
    def __init__(self):
        self.client: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

    def get_settings(self, guild_id: int) -> dict:
        response = (
            self.client.table("guild_settings")
            .select("*")
            .eq("guild_id", str(guild_id))
            .limit(1)
            .execute()
        )
        if response.data:
            return response.data[0]
        return {
            "guild_id": str(guild_id),
            "stats_channel_id": None,
            "announcement_channel_id": None,
            "welcome_enabled": True,
            "welcome_channel_id": None,
            "welcome_message": (
                "Bienvenido a la vanguardia, por favor, para ser incorporado "
                "correctamente, vaya al canal de tickets/soporte y solicite la "
                "formación básica, atentamente Comando Viper, gracias."
            ),
            "support_channel_id": None,
            "announcement_role_ids": [],
            "admin_role_ids": [],
            "brand_color": 0xC6A84A,
            "timezone": "Europe/Madrid",
        }

    def save_settings(self, guild_id: int, **values):
        payload = {"guild_id": str(guild_id), **values}
        return (
            self.client.table("guild_settings")
            .upsert(payload, on_conflict="guild_id")
            .execute()
        )

    def record_member_event(self, guild_id: int, user_id: int, event_type: str):
        return (
            self.client.table("member_events")
            .insert({
                "guild_id": str(guild_id),
                "user_id": str(user_id),
                "event_type": event_type,
            })
            .execute()
        )

    def get_monthly_stats(self, guild_id: int, months: int = 12):
        # Retrieve a bounded history and aggregate in Python to keep this portable.
        from datetime import datetime, timedelta, timezone
        since = datetime.now(timezone.utc) - timedelta(days=months * 31 + 5)
        response = (
            self.client.table("member_events")
            .select("event_type,created_at")
            .eq("guild_id", str(guild_id))
            .gte("created_at", since.isoformat())
            .order("created_at")
            .execute()
        )
        return response.data or []
