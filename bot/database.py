from supabase import create_client, Client
from .config import SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY

class Database:
    def __init__(self):
        self.client: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

    def get_settings(self, guild_id: int) -> dict:
        response = self.client.table("guild_settings").select("*").eq("guild_id", str(guild_id)).limit(1).execute()
        if response.data:
            return response.data[0]
        return {
            "guild_id": str(guild_id), "stats_channel_id": None,
            "announcement_channel_id": None, "welcome_enabled": True,
            "welcome_channel_id": None,
            "welcome_message": "Bienvenido a la vanguardia, por favor, para ser incorporado correctamente, vaya al canal de tickets/soporte y solicite la formación básica, atentamente Comando Viper, gracias.",
            "support_channel_id": None, "announcement_role_ids": [], "admin_role_ids": [],
            "event_schedule_channel_id": None, "event_channel_id": None,
            "event_role_ids": [], "event_officer_role_ids": [],
            "brand_color": 0xC6A84A, "timezone": "Europe/Madrid",
        }

    def save_settings(self, guild_id: int, **values):
        return self.client.table("guild_settings").upsert({"guild_id": str(guild_id), **values}, on_conflict="guild_id").execute()

    def record_member_event(self, guild_id: int, user_id: int, event_type: str):
        return self.client.table("member_events").insert({"guild_id": str(guild_id), "user_id": str(user_id), "event_type": event_type}).execute()

    def get_monthly_stats(self, guild_id: int, months: int = 12):
        from datetime import datetime, timedelta, timezone
        since = datetime.now(timezone.utc) - timedelta(days=months * 31 + 5)
        response = self.client.table("member_events").select("event_type,created_at").eq("guild_id", str(guild_id)).gte("created_at", since.isoformat()).order("created_at").execute()
        return response.data or []

    def create_scheduled_event(self, guild_id: int, creator_id: int, title: str, description: str, event_at: str, schedule_channel_id: int, event_channel_id: int, role_ids: list[str]):
        response = self.client.table("scheduled_events").insert({
            "guild_id": str(guild_id), "creator_id": str(creator_id), "title": title,
            "description": description, "event_at": event_at,
            "schedule_channel_id": str(schedule_channel_id), "event_channel_id": str(event_channel_id),
            "role_ids": role_ids, "schedule_sent": False, "reminder_sent": False, "completed": False,
        }).execute()
        return response.data[0] if response.data else None

    def pending_scheduled_events(self):
        response = self.client.table("scheduled_events").select("*").eq("completed", False).execute()
        return response.data or []

    def mark_event_stage(self, event_id: str, **values):
        return self.client.table("scheduled_events").update(values).eq("id", event_id).execute()

    def list_upcoming_events(self, guild_id: int, limit: int = 10):
        from datetime import datetime, timezone
        response = self.client.table("scheduled_events").select("*").eq("guild_id", str(guild_id)).eq("completed", False).gte("event_at", datetime.now(timezone.utc).isoformat()).order("event_at").limit(limit).execute()
        return response.data or []
    def schedule_message_deletion(self, guild_id: int, channel_id: int, message_id: int, delete_at: str):
        return self.client.table("event_message_deletions").upsert({
            "guild_id": str(guild_id), "channel_id": str(channel_id),
            "message_id": str(message_id), "delete_at": delete_at,
        }, on_conflict="message_id").execute()

    def due_message_deletions(self, now_iso: str):
        response = self.client.table("event_message_deletions").select("*").lte("delete_at", now_iso).order("delete_at").limit(100).execute()
        return response.data or []

    def remove_message_deletion(self, message_id: str):
        return self.client.table("event_message_deletions").delete().eq("message_id", str(message_id)).execute()

