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

## Проверки сопровождения

`python tools/check_limits.py --area editing` показывает число строк по модулям,
вклад тестов и запас до обоих порогов. Затем выполняются все обычные проверки
размеров. См. [куда добавлять код](../docs/architecture.md#расширение-editing).

1. `python tools/maintenance_scope.py` показывает изменения относительно `HEAD`, включая
   новые файлы, и предлагает владельцев и тесты. Для диапазона задайте `--base <commit>`.
   Выбор опирается на структуру модулей, контракты и [явный список общих адаптеров](maintenance_scope.py).
   Проверьте потребителей, дополните `--module` и `--test`. Для каждого неизвестного
   или удалённого пути из `gaps` укажите `--covered <путь>` и добавьте тесты явно.
   Повторите команду с `--run --report ../quick.json` для запуска `quick`.
2. `python tools/maintenance_reads.py --repeats 9` запускает MCP из исходников и из
   `python/dist/` в разных профилях. Укажите `GODOT_AGENT_GODOT_BIN`. На временном
   проекте проверяются ответы поиска и `ask`, изменение с прежними размером и временем,
   удаление, восстановление и очистка. Время первого вызова и медиана повторов приведены
   в мс. Сравнивайте результаты на одной ОС при одинаковых версиях и нагрузке.
3. Для `patch` с `artifacts=both` заранее сохраните JSON с массивами `modules` (по
   алфавиту), `tests` (в порядке запуска) и `artifacts` (`["linux", "windows"]`).
   Числа случаев получите независимо через `pytest --collect-only` с учётом
   [исключений ОС](native_test_scope.py). Проверьте в Actions ветку, SHA коммита,
   успех запуска и SHA256 загруженных ZIP. Распакуйте каждый в одноимённый каталог
   за пределами checkout. После `quick` на тех же исходниках выполните:

```sh
python tools/patch_evidence.py ../fresh --selection ../selection.json --windows <число> --linux <число>
```

[`patch_evidence.py`](patch_evidence.py) проверяет локальные отчёты и кандидатов.
Для свежего Linux .NET добавьте `--dotnet`. После отдельной установки повторите
команду с `--installed`. После коммита только двух серверов и успешного `reuse_run_id`
укажите каталог нового запуска первым аргументом и добавьте `--previous ../fresh`.
Проверка включает исходные отчёты, содержимое и режимы файлов в Git. Команда ничего
не устанавливает и не публикует.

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
