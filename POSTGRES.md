# Подключение PostgreSQL (Windows)

Сервер умеет работать с двумя базами данных без правки кода. Если в файле `.env` или переменных окружения задан `DATABASE_URL` с префиксом `postgresql://`, используется PostgreSQL. Если строки нет, сервер автоматически работает на SQLite (`data/app.db`).

## 1. Установка PostgreSQL на Windows

1. Скачайте официальный установщик EDB с сайта https://www.postgresql.org/download/windows/ (версия 17 или 18).
2. Запустите установщик:
   - Компоненты: оставьте PostgreSQL Server, Command Line Tools (psql) и pgAdmin 4.
   - Порт: оставьте стандартный `5432`.
   - Пароль суперпользователя `postgres`: придумайте и запомните.
   - Locale: можно оставить `Default locale`.
3. В конце установки снимите галочку Stack Builder, он не нужен.

## 2. Создание пользователя и базы данных

Откройте программу **SQL Shell (psql)** из меню «Пуск» (или PowerShell, если `psql` добавлен в PATH), нажмите Enter на Server, Database, Port, Username (`postgres`) и введите пароль суперпользователя.

Выполните в `psql` две команды (замените `PASSWORD` на свой пароль):

```sql
CREATE USER notamedia WITH PASSWORD 'PASSWORD';
CREATE DATABASE notamedia OWNER notamedia;
\q
```

## 3. Установка драйвера для Python

Основной драйвер `psycopg[binary]` (версия 3.3.10+ имеет готовые колёса под Windows для Python 3.10-3.15, компилятор не нужен):

```powershell
pip install "psycopg[binary]"
```

Если по какой-то причине `psycopg[binary]` не поставится, `backend/db.py` автоматически подхватит запасной драйвер на чистом Python:

```powershell
pip install pg8000
```

## 4. Настройка .env и запуск сервера

Добавьте строку в файл `.env` в корне проекта (замените `PASSWORD` на пароль пользователя `notamedia`):

```env
DATABASE_URL=postgresql://notamedia:PASSWORD@127.0.0.1:5432/notamedia
```

Запустите сервер как обычно:

```powershell
python backend/server.py
```

При первом старте сервер сам создаст таблицы `sites`, `tasks`, `attempts`, `audit_log`, внешние ключи, индексы и загрузит учебные задачи T1-T8.

## 5. Перенос существующих данных из SQLite

Если в `data/app.db` уже есть карточки, попытки и журнал, их можно перенести в PostgreSQL с сохранением всех `id`:

```powershell
python scripts/migrate_sqlite_to_pg.py
```

Если сервер уже успел запустить и заполнить PostgreSQL базовыми задачами, добавьте флаг `--truncate` (он очистит таблицы в PostgreSQL перед переносом):

```powershell
python scripts/migrate_sqlite_to_pg.py --truncate
```

Можно также указать пути вручную:

```powershell
python scripts/migrate_sqlite_to_pg.py --sqlite data/app.db --pg postgresql://notamedia:PASSWORD@127.0.0.1:5432/notamedia --truncate
```

## 6. Как вернуть SQLite

Просто удалите или закомментируйте строку `DATABASE_URL=...` в файле `.env` и перезапустите сервер. Он снова начнёт читать и писать в `data/app.db`.
