from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr


class Settings(BaseSettings):
    BOT_TOKEN: SecretStr
    ADMIN_ID: int = 9120467543                       # Bosh admin (Super Admin)
    MODERATOR_ADMIN_ID: int = 7927777183             # Yordamchi admin (Oddiy Admin)
    SUPER_ADMIN_IDS: list[int] = [9120467543, 6844763632]

    @property
    def super_admins(self) -> list[int]:
        """Bosh adminlar (Super Adminlar) ro'yxati"""
        admins = set(self.SUPER_ADMIN_IDS)
        if self.ADMIN_ID:
            admins.add(self.ADMIN_ID)
        return list(admins)

    @property
    def all_admin_ids(self) -> list[int]:
        """Barcha adminlar ro'yxati (Bosh adminlar + Yordamchi adminlar)"""
        admins = set(self.super_admins)
        if self.MODERATOR_ADMIN_ID:
            admins.add(self.MODERATOR_ADMIN_ID)
        return list(admins)

    DB_URL: str

    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379

    ENCRYPTION_KEY: SecretStr
    ORDERS_CHANNEL_ID: int

    # To'lov ma'lumotlari
    PAYMENT_CARD: str = "8600 0000 0000 0000"       # Karta raqami
    PAYMENT_CARD_OWNER: str = "Karta egasi"          # Karta egasining ismi
    PAYMENT_PHONE: str = ""                          # To'lov rekvizitlari telefoni
    SUPPORT_URL: str = "https://t.me/ENTELLI_SUPPORT" # Qo'llab-quvvatlash havolasi

    # Referal tizimi
    REFERRAL_BONUS_UZS: int = 2000                   # Referal bonusi (UZS)

    # Bot nomi (xabarlarda ko'rinadi)
    BOT_USERNAME: str = "entellibot"

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def database_url(self) -> str:
        url = self.DB_URL
        if "?" in url:
            url = url.split("?")[0]
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url


config = Settings()
