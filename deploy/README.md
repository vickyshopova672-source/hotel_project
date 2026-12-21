# Пускане на системата (Docker)

Едни и същи Docker образи работят на собствен сървър и в облак. Нужни са само Docker и
Docker Compose.

```
браузър ──► web (nginx: React приложението + прокси) ──► backend (Django/gunicorn) ──► db
            единственият публикуван порт                  вътрешна мрежа              вътрешна мрежа
```

С `compose.https.yml` пред `web` стои Caddy с HTTPS и тогава отвън се вижда само той. Отделно работят `jobs`
(ежедневните задачи) и `backup` (резервните копия).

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

В продукция системата работи само по HTTPS. Нужни са домейн, който сочи към сървъра, и отворени портове 80 и 443.

1. В `deploy/.env` попълни `DOMAIN`, същия домейн в `DJANGO_ALLOWED_HOSTS` и `https://домейна` в
   `DJANGO_CSRF_TRUSTED_ORIGINS`.
2. Към командите добави и третия файл:

   ```powershell
   docker compose -f compose.yml -f compose.mysql.yml -f compose.https.yml up -d --build
   ```

   Добавяйте го и към всички останали команди тук, иначе Docker ще спре HTTPS.

Caddy взима безплатен сертификат от Let's Encrypt и сам го подновява. Ако отпред вече има друг HTTPS (облачен
load balancer, Cloudflare), третият файл не е нужен: достатъчно е той да подава `X-Forwarded-Proto: https`.

## Резервации от сайта

Страницата за гости е на `https://домейна/book/<адрес>`. Включва се за всеки хотел поотделно в **Хотели** →
**Резервации от сайта**. В сайта на хотела се слага обикновен линк или бутон към нея: вграждане в рамка (iframe) е
забранено нарочно. С `?lang=en` се отваря на английски.

За писмата до гостите и до хотела попълни `EMAIL_*` и `DEFAULT_FROM_EMAIL` в `.env`. Без тях заявките пак се
записват, но никой не получава писмо. Ограниченията за един адрес са `THROTTLE_BOOKING_SEARCH` и
`THROTTLE_BOOKING_REQUEST`.

## Резервни копия

Контейнерът `backup` прави копие на базата всяка нощ в 3 часа в папка `deploy/backups` (`BACKUP_DIR`). Копията са
шифровани с `BACKUP_PASSWORD` и се пазят 30 дни. Всяко се прочита цялото, преди да се приеме за готово. Ако от
26 часа няма ново копие, `docker compose ... ps` показва `backup` като `unhealthy`.

**Извън сървъра** трябва да има:

- копие на папката с копията – копие на същия диск не помага, ако дискът се повреди;
- `BACKUP_PASSWORD`, `PERSONAL_DATA_KEYS` и `PERSONAL_DATA_INDEX_KEY` – на друго място от самите копия. Без тях
  копията не се отварят, а ЕГН и номерата на документи не се четат.

Командите (`DC` е `docker compose -f compose.yml -f compose.mysql.yml -f compose.https.yml`):

| Действие | Команда |
|---|---|
| Копие веднага | `DC exec backup bash /backup.sh now` |
| Списък | `DC exec backup bash /backup.sh list` |
| Проверка на файл | `DC exec backup bash /backup.sh check ФАЙЛ` |

**Връщане от копие.** Заменя цялата база, въведеното след копието се губи. Преди това скриптът сам прави копие на
сегашното състояние (`before-restore-...`).

1. `DC stop backend jobs`
2. `DC exec backup bash /backup.sh restore ФАЙЛ yes`
3. `DC up -d`

Опитайте връщане поне веднъж преди истинската работа и после няколко пъти в годината, на друг компютър.

## Преди първия истински работен ден

1. **Втори код.** `TWO_FACTOR_REQUIRED=true` в `.env`: всеки потребител включва втория код при първото си влизане.
   Резервните кодове на суперадмина се пазят разпечатани.
2. **Срокове за личните данни.** `GUEST_RETENTION_YEARS` и `CLIENT_RETENTION_YEARS`: след толкова години данните на
   гостите и на клиентите, с които не се работи, се заличават автоматично всеки ден. Това е **необратимо**. При 0 не
   се заличава нищо. Попитайте юрист или длъжностното лице по защита на данните какви срокове да сложите.
   Издадените фактури не се пипат. Старите резервни копия пазят данните още `BACKUP_KEEP_DAYS` дни.
3. **Чиста база.** Нова инсталация е чиста: има само номенклатурите. Ако в нея сте пробвали, а искате да запазите
   фирмите, хотелите, стаите, цените и потребителите, изтрийте само пробните резервации, гости, фактури и клиенти:

   ```powershell
   docker compose -f compose.yml -f compose.mysql.yml exec backup bash /backup.sh now
   ```

   ```powershell
   docker compose -f compose.yml -f compose.mysql.yml exec backend python manage.py clear_trial_data
   ```

   Втората команда само показва какво би изтрила. За да изтрие наистина, добавете `--database` и името на базата.
   С `--keep-clients` клиентите остават. Кочаните се връщат на номера, от който са започнали.
   **Никога след началото на истинската работа:** издадените фактури се пазят по закон.

## Сигурност накратко

- Публикуван е само портът на nginx; базата и Django не са достъпни отвън.
- Django работи като непривилегирован потребител в контейнера.
- nginx: CSP, забрана за вграждане във frame, ограничение на опитите за вход.
- Swagger документацията на API-то не съществува в продукция.
- Django admin няма собствен вход: влиза се само през системата, с паролата и втория код.
- Резервните копия са шифровани.

## Тестове срещу двете бази

От корена на проекта:

```powershell
.\scripts\test-all-dbs.ps1
```

Пуска временни MySQL 8.4 и PostgreSQL 17 в Docker и изпълнява всички backend тестове срещу всяка.
