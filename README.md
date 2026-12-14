# Вахта: аутентификация и RBAC на Flask

Flask + SQLite + SQLAlchemy. Нужен Python 3.10 или новее (python.org, при установке отметьте "Add python.exe to PATH").

## Структура

    flask-auth-v3/
    ├── run.py              запуск (сервер waitress)
    ├── config.py           настройки, читает .env
    ├── .env.example        шаблон секретов
    ├── requirements.txt
    ├── requirements-dev.txt
    ├── pytest.ini
    ├── app/
    │   ├── __init__.py     создание приложения, CSRF, заголовки, ошибки, create-admin
    │   ├── extensions.py
    │   ├── models.py       User, Role, хеширование Argon2id
    │   ├── forms.py        формы и валидация
    │   ├── decorators.py   @role_required
    │   ├── auth.py         регистрация, вход, выход, Google, лимиты
    │   ├── main.py         кабинет, разделы user и manager
    │   ├── admin.py        управление пользователями
    │   ├── templates/
    │   └── static/         style.css, app.js
    └── tests/test_app.py

База `instance/app.db` создаётся сама при первом запуске.

## Запуск в PowerShell

Распакуйте архив и перейдите в папку проекта (где лежит `run.py`):

    cd C:\путь\к\flask-auth-v3

1. Виртуальное окружение:

       py -m venv .venv
       Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
       .\.venv\Scripts\Activate.ps1

2. Зависимости:

       python -m pip install -r requirements.txt

3. Настройка `.env`:

       Copy-Item .env.example .env
       python -c "import secrets; print(secrets.token_hex(32))"
       notepad .env

   Скопируйте напечатанную строку после `SECRET_KEY=` и сохраните файл.

4. Первый администратор (пароль от 10 символов, буквы и цифры; при вводе не отображается):

       flask --app run create-admin

5. Запуск:

       python run.py

Откройте **http://localhost:5000** (именно `localhost`, не `127.0.0.1`, иначе вход через Google не сработает).

В новом окне PowerShell перед запуском снова выполните команды `Set-ExecutionPolicy ...` и `Activate.ps1`.

## Вход через Google (OAuth-клиент)

1. Откройте https://console.cloud.google.com/ и создайте проект (список проектов вверху, "New project").
2. Откройте **Google Auth Platform** (https://console.cloud.google.com/auth/overview) и нажмите **Get started**: название приложения, ваш email поддержки, аудитория **External**, контактный email, согласие с политикой.
3. Раздел **Audience**: пока приложение в статусе Testing, в **Test users** добавьте свой Gmail.
4. Раздел **Clients** → **Create client** → тип **Web application**.
5. В **Authorized redirect URIs** добавьте точно:

       http://localhost:5000/auth/google/callback

6. Нажмите **Create** и сразу скопируйте **Client ID** и **Client Secret**: секрет полностью показывается только один раз.
7. Впишите в `.env`:

       GOOGLE_CLIENT_ID=ваш-id.apps.googleusercontent.com
       GOOGLE_CLIENT_SECRET=ваш-секрет
       GOOGLE_REDIRECT_URI=http://localhost:5000/auth/google/callback

8. Перезапустите `python run.py`. Изменения в консоли Google иногда применяются не сразу (от 5 минут).

Ошибка `redirect_uri_mismatch` означает, что адрес в консоли и в `.env` различается хотя бы одним символом.

Если email уже зарегистрирован с паролем, Google не привязывается автоматически (иначе чужой человек мог бы заранее занять ваш адрес). Войдите по паролю и нажмите "Привязать Google" в кабинете.

## Права ролей

| Страница / действие | гость | user | manager | admin |
|---|---|---|---|---|
| /dashboard, /user (профиль) | вход | да | да | да |
| /manager (список клиентов) | вход | 403 | да | да |
| /admin/ (роли, блокировка, удаление) | вход | 403 | 403 | да |

## Проверка RBAC

1. Зарегистрируйте обычного пользователя. Откройте вручную http://localhost:5000/admin/ и `/manager`: будет **403**.
2. В другом браузере (или в окне инкогнито) войдите администратором и в админ-панели назначьте этому пользователю роль `manager`.
3. Пользователя выкинет из системы (старая сессия отозвана). После входа `/manager` открывается, `/admin/` по-прежнему 403.
4. Свою роль администратор изменить и себя удалить не может, поэтому без админа система не останется.

## Проверка CSRF

PowerShell, при запущенном сайте (запрос без токена):

    curl.exe -i -X POST http://localhost:5000/login -d "email=a@b.com&password=x"

Ожидается **400 BAD REQUEST**.

Для PUT/DELETE: войдите администратором, нажмите F12 → Console и выполните:

    fetch("/admin/users/2", {method: "DELETE"}).then(r => console.log(r.status))

Будет `400`, пользователь не удалится. Кнопки в интерфейсе работают, потому что передают токен в заголовке `X-CSRFToken` (см. `app/static/app.js`).

Ещё вариант: в DevTools → Elements измените значение скрытого поля `csrf_token` в любой форме и отправьте её.

## Автотесты

    python -m pip install -r requirements-dev.txt
    python -m pytest -q

Проверяются RBAC, CSRF, отзыв сессии при выходе, лимит входа, флаги куки и обработка ответа Google (с имитацией Google).

## Что реализовано для безопасности

- Пароли: только хеш Argon2id.
- Куки: HttpOnly, Secure, SameSite=Lax, срок 1 час с продлением при активности.
- Выход отзывает все сессии пользователя (на всех устройствах).
- Лимит неудачных входов: 5 за 15 минут на IP + email, 20 за 15 минут на IP, 30 в час на email.
- ORM-запросы без склейки SQL, валидация форм, защита от открытого редиректа, CSP и другие заголовки.

## Перед публикацией в интернете

Это настройка для локального запуска. Для сервера нужны: HTTPS (и новый redirect URI в Google), подтверждение email, восстановление пароля, хранилище лимитов Redis (сейчас счётчики в памяти и сбрасываются при перезапуске), настройка прокси (`ProxyFix`), если он есть.
