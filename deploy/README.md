# Пускане на системата (Docker)

Едни и същи Docker образи работят на собствен сървър и в облак. Нужни са само Docker и
Docker Compose.

```
браузър ──► web (nginx: React приложението + прокси) ──► backend (Django/gunicorn) ──► db
            единственият публикуван порт                  вътрешна мрежа              вътрешна мрежа
```

## Първо пускане

1. Копирай `deploy/.env.example` като `deploy/.env` и попълни стойностите
   (дълъг случаен `DJANGO_SECRET_KEY`, пароли за базата, домейн).
   За `PERSONAL_DATA_KEYS` и `PERSONAL_DATA_INDEX_KEY` пусни `python manage.py generate_data_keys` и сложи двата
   реда в `.env`. **Пази копие на сигурно място извън сървъра, отделно от копията на базата:** без тези ключове
   ЕГН и номерата на документи не могат да се прочетат никога повече.
2. Избери база и пусни:

   ```powershell
   cd deploy
   docker compose -f compose.yml -f compose.mysql.yml up -d --build      # MySQL 8.4
   # или
   docker compose -f compose.yml -f compose.postgres.yml up -d --build   # PostgreSQL 17
   ```

3. Суперадмин – един от двата начина:
   - попълни `DJANGO_SUPERADMIN_*` в `.env` преди първото пускане (паролата се сменя при първия вход,
     после я махни от файла), или
   - `docker compose -f compose.yml -f compose.mysql.yml exec backend python manage.py bootstrap_superadmin --email ... --first-name ... --last-name ...`

При всяко стартиране backend контейнерът изчаква базата и прилага миграциите автоматично.

## Ежедневни команди

(показани с MySQL; за PostgreSQL замени `compose.mysql.yml` с `compose.postgres.yml`)

| Действие | Команда |
|---|---|
| Състояние | `docker compose -f compose.yml -f compose.mysql.yml ps` |
| Логове | `docker compose -f compose.yml -f compose.mysql.yml logs -f backend` |
| Спиране (данните остават) | `docker compose -f compose.yml -f compose.mysql.yml down` |
| Обновяване до нова версия | `git pull`, после `... up -d --build` |
| Django команда | `docker compose -f compose.yml -f compose.mysql.yml exec backend python manage.py <команда>` |

**Внимание:** `down -v` изтрива и данните на базата.

## HTTPS

В продукция системата трябва да е само по HTTPS (`DJANGO_SECURE_SSL_REDIRECT=true`,
`DJANGO_SECURE_COOKIES=true`). Възможности:

- облачен load balancer / Cloudflare / reverse proxy пред контейнера `web`, който подава
  `X-Forwarded-Proto: https`; или
- сертификат (напр. Let's Encrypt) директно в nginx – ще се добави, когато е ясен сървърът и домейнът.

## Сигурност накратко

- Публикуван е само портът на nginx; базата и Django не са достъпни отвън.
- Django работи като непривилегирован потребител в контейнера.
- nginx: CSP, забрана за вграждане във frame, ограничение на опитите за вход.
- Swagger документацията на API-то не съществува в продукция.
- Backup на базата: обемът `mysql-data` / `postgres-data` (план за backup – в следваща стъпка).

## Тестове срещу двете бази

От корена на проекта:

```powershell
.\scripts\test-all-dbs.ps1
```

Пуска временни MySQL 8.4 и PostgreSQL 17 в Docker и изпълнява всички backend тестове срещу всяка.
