@echo off
rem Publiceer het bijgewerkte schema naar GitHub Pages.
rem Gebruik: dubbelklik op dit bestand nadat je het ODS-bestand hebt bijgewerkt.
rem Het ODS-bestand zelf wordt NOOIT gepusht (bevat persoonsgegevens).
cd /d %~dp0..

python scripts/ods_to_json.py --with-availability
if errorlevel 1 (
    echo.
    echo Conversie mislukt. Controleer de foutmelding hierboven.
    pause
    exit /b 1
)

git add docs/data/schema.json
git diff --cached --quiet
if errorlevel 1 (
    git commit -m "Schema bijgewerkt"
    git push
    echo.
    echo Gepusht. De site is over circa een minuut bijgewerkt:
    echo https://pbouten.github.io/vvkessel-schema/
) else (
    echo Geen wijzigingen in het schema.
)
pause
