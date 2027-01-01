#!/usr/bin/env bash
# Publiceer het bijgewerkte schema naar GitHub Pages.
# Het ODS-bestand zelf wordt NOOIT gepusht (bevat persoonsgegevens).
set -e
cd "$(dirname "$0")/.."

python scripts/ods_to_json.py --with-availability

git add docs/data/schema.json
if git diff --cached --quiet; then
    echo "Geen wijzigingen in het schema."
else
    git commit -m "Schema bijgewerkt"
    git push
    echo "Gepusht. De site is over circa een minuut bijgewerkt:"
    echo "https://pbouten.github.io/vvkessel-schema/"
fi
