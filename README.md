# SOFiSTiK CADINP Support v0.4

Der Build enthält die hochgeladenen vollständigen Keyword-Datenbanken:

- `data/commands/sofistik.2026.de.json`
- `data/commands/sofistik.2026.en.json`

Neu:

1. TEDDY-nahe Light-Theme-Farben über `SOFiSTiK TEDDY Light`.
2. Deutsche und englische Syntaxdatenbanken.
3. `sofistik.language = auto | de | en`, Standard: `auto`.
4. Syntax-Grammatik aus Union von DE/EN, damit `KOPF/ENDE/LF/BEZ/TYP` und `HEAD/END/LC/TITL/TYPE` beide markiert werden.
5. Completion, Hover, Inline Suggestions, Diagnostics und Navigation verwenden die erkannte Sprache, mit Fallback auf die andere Sprache.

Aktivieren der Farben:

`Ctrl+K Ctrl+T` -> `SOFiSTiK TEDDY Light`

Oder in `settings.json`:

```json
"workbench.colorTheme": "SOFiSTiK TEDDY Light"
```

Test: Ordner in VS Code öffnen, `F5`, im Extension Development Host `example.dat` öffnen.
