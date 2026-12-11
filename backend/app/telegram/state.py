"""Çalışan botun paylaşılan durumu (route'lar bot çekirdeğini import etmeden okur)."""

from dataclasses import dataclass


@dataclass
class BotState:
    # `getMe` ile öğrenilir; bot çalışmıyorsa None (deep link üretilemez).
    username: str | None = None


bot_state = BotState()
