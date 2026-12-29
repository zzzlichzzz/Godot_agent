# Инструменты разработчика

Запускайте команды из корня репозитория. [Порядок приёмки](../docs/development.md)
описывает выбор `quick`, `patch`, `full` и `release`, требования к платформам
и условия повторного использования отчётов.

| Задача | Инструменты |
|---|---|
| Проверить изменение и получить отчёт | [`verify.py`](verify.py) запускает выбранный профиль, [`run_tests.py`](run_tests.py) проверяет результаты pytest по JUnit |
| Воспроизвести запрос и проверить владельца | [`probe.py`](probe.py) вызывает один инструмент, [`selfcheck.py`](selfcheck.py) проверяет регистрацию, тесты и корпус модуля |
| Проверить зависимости, размеры и безопасность | [`lint_arch.py`](lint_arch.py), [`check_limits.py`](check_limits.py), [`security_audit.py`](security_audit.py) |
| Сверить схемы инструментов | [`gen_contract.py`](gen_contract.py) с `--check`; [как обновлять схемы](../contract/README.md) |
| Сравнить ответы с эталоном | [`snapshot_diff.py`](snapshot_diff.py) читает [корпус](../fixtures/README.md). [`snapshot_record.py`](snapshot_record.py) предназначен для снятия независимого эталона |

## Сборка сервера и архивов

[`build_http_exe.py`](build_http_exe.py) собирает сервер для текущей ОС из
[`exe_entry.py`](../python/channels/http/exe_entry.py) с помощью PyInstaller.
Пример с новым каталогом вне репозитория:

```sh
python tools/build_http_exe.py --candidate --work ../server-build
```

После проверки и установки соответствующего сервера в `python/dist/`
[`build_addon_release.py`](build_addon_release.py) упаковывает отслеживаемые
файлы аддона и создаёт файл SHA256. Пример для Windows:

```sh
python tools/build_addon_release.py --platform windows-x86_64 --output ../packages
python tools/build_addon_release.py --platform windows-x86_64 --output ../packages --manual
```

Для Linux укажите `linux-x86_64`. Первая команда собирает архив для панели,
вторая — [для ручной установки](../docs/releases.md#ручная-установка) с корневым
`plugin.gd.uid`. Используйте новый каталог вывода: готовые архивы защищены от
перезаписи. Сборка не публикует релиз.

Для нового модуля см. [правила R-02 и R-05](../RULES.md#устройство-аддона).
Генератора модулей в поставке нет.
