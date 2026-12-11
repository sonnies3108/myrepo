# Емулятор датчиків

Три датчики різного типу (+ камера) надсилають вимірювання HTTP `POST` на `…/ingest`.

| Датчик | Тип | Параметр | Інтервал за замовчуванням |
|---|---|---|---|
| `temp-01` | `temperature` | °C | 20 мс |
| `hum-01` | `humidity` | % | 50 мс |
| `light-01` | `light` | lx | 100 мс |
| `cam-01` | `camera` | знімок (bytes) | 15 с |

Інтервали задаються в конфігурації: **20–100 мс** для скалярних датчиків, 10–30 с для камери. Запити
надсилаються за фіксованим графіком і не чекають на відповідь попереднього, тому частота не залежить від затримки мережі.
Раз на 5 с (і в кінці) у журнал пишеться: `sent=<прийнято сервером> errors=<помилки> in_flight=<у польоті>` і розбивка за датчиками.
Іноді (~0,2 % значень) датчик видає викид — щоб було видно аномалії.

## Конфігурація

`config.yaml` (копія [config.example.yaml](config.example.yaml); у `.gitignore`). Адреса й ключ можна передати змінними середовища —
вони мають пріоритет над файлом:

| Змінна | Значення |
|---|---|
| `BASE_URL` | корінь API, напр. `https://abc123.execute-api.eu-central-1.amazonaws.com` (без `/ingest`) |
| `API_KEY` | ключ доступу (заголовок `x-api-key`) |
| `RUN_SECONDS` | скільки працювати; `0` — до Ctrl+C |
| `CONFIG_FILE` | шлях до файлу конфігурації |

## Запуск

Локально (PowerShell):

```powershell
cd emulator
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy config.example.yaml config.yaml          # відредагувати base_url і api_key
python emulator.py -c config.yaml
```

Перевірка без хмари — на локальному приймачі:

```powershell
python tools\local_receiver.py --port 8080 --key change-me     # термінал 1
$env:BASE_URL="http://localhost:8080"; $env:API_KEY="change-me"; python emulator.py   # термінал 2
```

Docker:

```powershell
docker build -t iot-emulator emulator
docker run --rm -e BASE_URL=$api -e API_KEY=$env:API_KEY -e RUN_SECONDS=300 iot-emulator
# свій конфіг:  docker run --rm -v ${PWD}\emulator\config.yaml:/app/config.yaml:ro iot-emulator
```

Для демонстрації запускайте на 5–10 хвилин (`RUN_SECONDS=300`…`600`) і зупиняйте (Ctrl+C), щоб не вийти за безкоштовні ліміти.
Типове навантаження при інтервалах 20/50/100 мс — близько 80 повідомлень на секунду.

## Тести

```powershell
pip install pytest ; python -m pytest tests
```
