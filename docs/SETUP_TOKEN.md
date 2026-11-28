# Einmaliges Setup-Token in PetDiary

**Stable 0.0.6 (`skoun181/petdiary:0.0.6`): kein Setup-Token erforderlich.** Das Admin-Konto direkt im Browser erstellen.

**Develop (`ghcr.io/skoun181/petdiary:develop`):** Bei der ersten Einrichtung ohne Admin-Konto wird ein **„Einmaliges Setup-Token“** benötigt. PetDiary erzeugt es automatisch in `/data/setup-token`.

## Dockhand

1. **Dockhand → Containers** öffnen.
2. Container **petdiary-develop** wählen (oder deinen eigenen Containernamen).
3. **Terminal / Console** öffnen.
4. Folgenden Befehl eingeben:

```sh
cat /data/setup-token
```

5. Den Wert in der Setup-Maske eingeben und ein Admin-Konto mit starkem Passwort (12–256 Zeichen) erstellen.

## SSH auf dem Docker-Host

```sh
docker exec petdiary-develop cat /data/setup-token
```

Bei Containername `petdiary`:

```sh
docker exec petdiary cat /data/setup-token
```

Mit der offiziellen Develop-Compose-Vorlage:

```sh
docker compose -f deploy/compose.develop.yaml exec petdiary cat /data/setup-token
```

## Alternative und Fehlerbehebung

Wenn `PETDIARY_SETUP_TOKEN` vor dem ersten Start als Umgebungsvariable gesetzt ist, gilt das selbst konfigurierte Geheimnis. In diesem Fall muss die Token-Datei nicht existieren.

Wenn `cat /data/setup-token` „No such file“ meldet, überprüfe den Container und den Image-Tag: Stable 0.0.6 hat keine Token-Abfrage, oder das Token ist über die Umgebungsvariable konfiguriert. Ist bereits ein Admin-Konto vorhanden, ist keine neue Ersteinrichtung erforderlich. Bei „No such container“ den Containernamen anpassen. Wenn Setup nach einem Update erneut erscheint, das bisherige Datenvolume prüfen und keine leere neue Datenbank erstellen.

**Sicherheit:** Das Token nicht weitergeben, nicht in Screenshots oder öffentliche Konfigurationsdateien aufnehmen. Das Setup nur über ein vertrauenswürdiges lokales Netzwerk oder HTTPS aufrufen. Nach Abschluss der Ersteinrichtung ist das Token für spätere Anmeldungen nicht nötig. Das `/data`-Volume nicht löschen, nur um ein neues Token zu erzeugen.

[README](../README.md) · [Bedienungsanleitung](USER_GUIDE.md)
