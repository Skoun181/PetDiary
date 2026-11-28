# Einmaliges Setup-Token – PetDiary Ersteinrichtung

**Wichtig: Stable 0.0.6 auf Docker Hub benötigt kein Setup-Token.** Bei der Stable-Installation kannst du direkt den Admin-Benutzernamen und dein Passwort (12–256 Zeichen) im Browser anlegen.

**Die Develop-Version** (`ghcr.io/skoun181/petdiary:develop`) schützt die erstmalige Admin-Einrichtung mit einem einmaligen Setup-Token. Es wird bei einem neuen Container ohne Admin-Konto automatisch erzeugt und im Datenvolume unter **`/data/setup-token`** gespeichert.

## 1. Setup-Token in Dockhand abrufen

1. **Dockhand → Containers** öffnen.
2. **petdiary-develop** wählen (oder deinen eigenen Containernamen).
3. **Terminal / Console** öffnen.
4. Folgenden Befehl ausführen:

```sh
cat /data/setup-token
```

5. Den angezeigten Wert in der PetDiary-Maske **„Einmaliges Setup-Token“** einfügen.
6. Eigenen Admin-Benutzernamen und starkes Passwort mit **12–256 Zeichen** festlegen.

## 2. Per SSH / Docker-Host abrufen

```sh
docker exec petdiary-develop cat /data/setup-token
```

Falls der Container stattdessen `petdiary` heißt:

```sh
docker exec petdiary cat /data/setup-token
```

Für die mitgelieferte Develop-Compose-Vorlage:

```sh
docker compose -f deploy/compose.develop.yaml exec petdiary cat /data/setup-token
```

Der Pfad `/data/setup-token` liegt **im Container**, nicht notwendigerweise direkt auf dem Host.

## 3. Alternative: selbst definiertes Setup-Token

Beim ersten Start kannst du in der Develop-Installation ein eigenes langes, zufälliges Geheimnis über **`PETDIARY_SETUP_TOKEN`** als Container-Umgebungsvariable setzen. Dann wird der konfigurierte Wert für die Ersteinrichtung verwendet; die automatisch erzeugte Datei muss nicht existieren. Geheimnisse niemals in einem öffentlichen Repository hinterlegen.

## 4. Häufige Probleme

- **Datei nicht gefunden:** Prüfe den verwendeten Container, den tatsächlichen Image-Tag und ob `PETDIARY_SETUP_TOKEN` gesetzt ist. Stable 0.0.6 verlangt kein Token.
- **`No such container`:** Den echten Containernamen in Dockhand ablesen und den Befehl anpassen.
- **Token ungültig:** Den Wert ohne Leerzeichen/Zeilenumbruch verwenden und prüfen, ob er zum richtigen Container und zum richtigen Datenvolume gehört.
- **Setup erscheint nach Update erneut:** Überprüfe zuerst, ob das bisherige `/data`-Volume wirklich gemountet ist. Lege nicht versehentlich ein neues Konto in einer leeren Datenbank an.

**Sicherheit:** Behandle das Token wie ein Passwort. Nicht an andere weitergeben, nicht in Screenshots zeigen und nicht in GitHub/Docker Hub veröffentlichen. Die Ersteinrichtung nur im vertrauten lokalen Netz oder hinter HTTPS durchführen. Nach Einrichtung des Kontos wird das Token für spätere Anmeldungen **nicht mehr benötigt**. Das Datenvolume nicht löschen, um ein neues Token zu erzwingen.

[README](../README.md) · [Bedienungsanleitung](USER_GUIDE.md) · [Docker Hub](https://hub.docker.com/r/skoun181/petdiary)
