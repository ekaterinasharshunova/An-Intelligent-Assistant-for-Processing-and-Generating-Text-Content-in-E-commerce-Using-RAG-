"""
Модуль интеграции с API маркетплейса Ozon.

Этот модуль предоставляет готовый каркас для подключения
к Ozon Seller API. Позволяет получать список товаров,
информацию о товаре и обновлять описания.

Для работы необходимо указать в файле .env:
    OZON_CLIENT_ID  -- идентификатор клиента (числовой)
    OZON_API_KEY    -- ключ API продавца

Получить ключи можно в личном кабинете продавца на Ozon:
    Настройки -> API-ключи

Документация Ozon Seller API:
    https://docs.ozon.ru/api/seller/

Примечание: этот модуль подготовлен как возможность для будущего расширения.
При необходимости его можно расширить дополнительными
методами API (загрузка изображений, работа с ценами и т.д.).
"""

import httpx
from typing import Optional

from app.config import settings


# Базовый адрес API Ozon для продавцов
OZON_API_BASE = "https://api-seller.ozon.ru"


class OzonClient:
    """
    Клиент для работы с Ozon Seller API.

    Все запросы к API требуют заголовки Client-Id и Api-Key,
    которые берутся из настроек приложения (.env файл).

    Пример использования:
        client = OzonClient()
        products = await client.get_products(limit=10)
    """

    def __init__(self) -> None:
        """
        Инициализация клиента.

        Проверяет, что ключи API указаны в настройках.
        Без них запросы к Ozon работать не будут.
        """
        self.client_id = settings.ozon_client_id
        self.api_key = settings.ozon_api_key
        self.headers = {
            "Client-Id": self.client_id,
            "Api-Key": self.api_key,
            "Content-Type": "application/json",
        }

    def is_configured(self) -> bool:
        """
        Проверяет, настроена ли интеграция с Ozon.

        Возвращает True, если оба ключа (client_id и api_key)
        указаны в файле .env. Если хотя бы один пустой,
        интеграция считается ненастроенной.
        """
        return bool(self.client_id and self.api_key)

    async def get_products(self, limit: int = 100, offset: int = 0) -> dict:
        """
        Получает список товаров из личного кабинета Ozon.

        Аргументы:
            limit  -- максимальное количество товаров (до 1000)
            offset -- смещение для постраничной навигации

        Возвращает:
            Словарь с данными от API Ozon, содержащий список товаров.
            В случае ошибки возвращает словарь с ключом "error".
        """
        if not self.is_configured():
            return {"error": "Интеграция с Ozon не настроена. Укажите OZON_CLIENT_ID и OZON_API_KEY в файле .env"}

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{OZON_API_BASE}/v2/product/list",
                    headers=self.headers,
                    json={
                        "filter": {},
                        "limit": limit,
                        "last_id": "",
                    },
                    timeout=30,
                )
                response.raise_for_status()
                return response.json()

        except httpx.HTTPStatusError as e:
            return {"error": f"Ozon API вернул ошибку: {e.response.status_code} {e.response.text}"}
        except Exception as e:
            return {"error": f"Ошибка соединения с Ozon API: {str(e)}"}

    async def get_product_info(self, product_id: int) -> dict:
        """
        Получает подробную информацию об одном товаре.

        Аргументы:
            product_id -- числовой идентификатор товара в системе Ozon

        Возвращает:
            Словарь с полной информацией о товаре (название, описание,
            характеристики, цена, остатки и т.д.)
        """
        if not self.is_configured():
            return {"error": "Интеграция с Ozon не настроена"}

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{OZON_API_BASE}/v2/product/info",
                    headers=self.headers,
                    json={"product_id": product_id},
                    timeout=30,
                )
                response.raise_for_status()
                return response.json()

        except httpx.HTTPStatusError as e:
            return {"error": f"Ozon API вернул ошибку: {e.response.status_code}"}
        except Exception as e:
            return {"error": f"Ошибка соединения с Ozon API: {str(e)}"}

    async def update_description(self, product_id: int, description: str) -> dict:
        """
        Обновляет описание товара на Ozon.

        Аргументы:
            product_id  -- числовой идентификатор товара
            description -- новый текст описания

        Возвращает:
            Ответ API Ozon с результатом обновления.

        Важно: после обновления описание проходит модерацию Ozon,
        которая может занять от нескольких минут до нескольких часов.
        """
        if not self.is_configured():
            return {"error": "Интеграция с Ozon не настроена"}

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{OZON_API_BASE}/v1/product/update",
                    headers=self.headers,
                    json={
                        "product_id": product_id,
                        "description": description,
                    },
                    timeout=30,
                )
                response.raise_for_status()
                return response.json()

        except httpx.HTTPStatusError as e:
            return {"error": f"Ozon API вернул ошибку: {e.response.status_code}"}
        except Exception as e:
            return {"error": f"Ошибка соединения с Ozon API: {str(e)}"}


def get_ozon_client() -> OzonClient:
    """
    Возвращает экземпляр клиента Ozon API.
    """
    return OzonClient()
