# sheets_handler.py
import logging
from datetime import datetime
from typing import Any

import gspread
from google.oauth2.service_account import Credentials

logger = logging.getLogger("sheets_handler")


class SheetsHandler:
    def __init__(self, credentials_file: str, spreadsheet_id: str):
        self.credentials_file = credentials_file
        self.spreadsheet_id = spreadsheet_id
        self.sheet = None
        self._init_sheets()

    def _init_sheets(self):
        """Инициализация подключения к Google Sheets. Ошибка не валит приложение."""
        try:
            creds = Credentials.from_service_account_file(
                self.credentials_file,
                scopes=["https://www.googleapis.com/auth/spreadsheets"]
            )
            gc = gspread.authorize(creds)
            self.sheet = gc.open_by_key(self.spreadsheet_id).sheet1
            logger.info("Google Sheets is configured")
        except Exception as e:
            logger.warning("Google Sheets initialization failed (sync will be retried later): %s", e.__class__.__name__)
            self.sheet = None

    def _ensure_sheet(self):
        if self.sheet is None:
            self._init_sheets()
        return self.sheet is not None

    @staticmethod
    def _format_timestamp(value: Any = None) -> str:
        if value is None:
            return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        return str(value)

    def upsert_user(self, user_id: str, name: str, phone: str, city: str = "", fish: str = "", created_at: Any = None):
        """Синхронизирует пользователя PostgreSQL -> Google Sheets по ID.

        Таблица: ID | Имя | Телефон | Регион | Рыба | Дата
        Если Google Sheets недоступен, возвращаем ok=False, но приложение продолжает работать.
        """
        try:
            user_id = (user_id or "").strip()
            if not user_id:
                return {"ok": False, "error": "user_id обязателен"}
            if not self._ensure_sheet():
                return {"ok": False, "error": "Google Sheets недоступен (нет подключения/ключей)"}

            timestamp = self._format_timestamp(created_at)
            row_values = [user_id, name, phone, city, fish, timestamp]

            cell = self.sheet.find(user_id, in_column=1)
            if cell:
                row = cell.row
                # RAW обязателен: телефон +7 иначе может быть воспринят как формула.
                self.sheet.update(f"A{row}:F{row}", [row_values], value_input_option="RAW")
                logger.info(f"✅ Пользователь {user_id} обновлён в Google Sheets")
            else:
                self.sheet.append_row(row_values, value_input_option="RAW")
                logger.info(f"✅ Пользователь {user_id} добавлен в Google Sheets")
            return {"ok": True, "user_id": user_id}
        except Exception as e:
            logger.exception("Google Sheets upsert failed")
            self.sheet = None
            return {"ok": False, "error": f"google_sheets_error:{e.__class__.__name__}"}



    def get_all_users(self):
        """Получение всех пользователей (для отладки)."""
        try:
            if not self._ensure_sheet():
                return []
            return self.sheet.get_all_records()
        except Exception:
            logger.exception("Google Sheets read failed")
            self.sheet = None
            return []

