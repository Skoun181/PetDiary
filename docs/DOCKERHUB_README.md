# 🐾 PetDiary – digitale Gesundheitsakte für Haustiere

**Self-hosted · Docker · SQLite · Home Assistant**

Verwalte Tierprofile, Impfungen, Medikamentenpläne und Tierarztbesuche auf deinem eigenen Docker-Server. Deine Tierdaten bleiben bei dir.

## Funktionen

- 🐱🐶 Mehrere Haustiere mit eigenen Profilen und Gesundheitsakten
- 💉 Impfpass, Impfungen, Behandlungen und dokumentierte Befunde
- 💊 Medikamente, Einnahmepläne und Erinnerungen
- 💰 Kostenverwaltung einschließlich Erstattungen und mehreren Aktenverknüpfungen pro Rechnung
- 📄 Export der Gesundheitsakte als PDF
- 🖼️ Anhänge, Datenexport und Import als ZIP
- 🌙 Dark Mode
- 🏠 Home-Assistant-Anbindung mit integrierter Hilfe
- 🔐 Optionales authentik-SSO, lokaler Login weiterhin verfügbar
- ⏱️ Automatische Abmeldung (30 Minuten Inaktivität / maximal 8 Stunden)
- 💊 Medikamentenhistorie bleibt bei Planänderungen erhalten

## Installation über Docker Compose

Für Docker Hub Stable **0.0.7**:

```yaml
services:
  petdiary:
    image: skoun181/petdiary:0.0.7
    container_name: petdiary
    restart: unless-stopped
    ports:
      - "8080:8080"
    volumes:
      - petdiary-data:/data
    read_only: true
    tmpfs:
      - /tmp:size=64m,mode=1777
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
    init: true
volumes:
  petdiary-data:
```

Stack in Dockhand oder Portainer deployen, dann `http://SERVER-IP:8080` aufrufen. Vor einem Update ein Backup erstellen und das bestehende `/data`-Volume weiterverwenden. **Nicht `docker compose down -v` verwenden.**

## 🔑 Einmaliges Setup-Token – wo finde ich es?

**Stable 0.0.7 und Develop:** Bei einer frischen Installation erscheint **„Einmaliges Setup-Token“**. Es wird im Container automatisch als `/data/setup-token` erstellt. Ältere Stable-Versionen bis 0.0.6 benötigen kein Token. Bestehende Admin-Konten bleiben gültig.

**In Dockhand:**
1. **Containers → petdiary-develop → Terminal / Console** öffnen.
2. Diesen Befehl ausführen:

```sh
cat /data/setup-token
```

3. Den ausgegebenen Wert in PetDiary einfügen und dein Admin-Konto erstellen.

**Per SSH auf dem Docker-Host:**

```sh
docker exec petdiary-develop cat /data/setup-token
```

Bei anderem Containernamen z. B. `docker exec petdiary cat /data/setup-token` verwenden.

**Alternative:** Es kann ein eigenes Token per Umgebungsvariable `PETDIARY_SETUP_TOKEN` gesetzt werden; dann muss die Datei nicht existieren. Nach abgeschlossener Ersteinrichtung wird kein neues Setup-Token benötigt.

**Sicherheit:** Das Setup-Token vertraulich behandeln – niemals öffentlich teilen oder in Screenshots zeigen.

[📖 Vollständige Anleitung: Setup-Token, Dockhand und Fehlerbehebung](https://github.com/Skoun181/PetDiary/blob/stable/docs/SETUP_TOKEN.md)

## Optional: authentik-SSO

Unter Einstellungen → SSO / authentik findest du Konfigurationsstatus und eine Anleitung über **?**. Die Einrichtung erfolgt über Docker-Umgebungsvariablen und HTTPS. Der lokale Login bleibt verfügbar. Nur ausdrücklich berechtigte Gruppenmitglieder erhalten Zugriff auf die gemeinsamen Tierdaten. [SSO-Anleitung](https://github.com/Skoun181/PetDiary/blob/stable/docs/AUTHENTIK.md).

## Stable und Develop

| Kanal | Image |
| --- | --- |
| Stable 0.0.7 | `skoun181/petdiary:0.0.7` |
| Aktuelles Stable-Tag | `skoun181/petdiary:stable` |
| Entwicklerversion (separat testen) | `ghcr.io/skoun181/petdiary:develop` |

Develop sollte ein **eigenes Datenvolume** erhalten. Stable und Develop niemals gleichzeitig schreibend mit derselben SQLite-Datei verbinden.

## Projekt und Dokumentation

- [GitHub / README](https://github.com/Skoun181/PetDiary)
- [Installationsanleitung / Dockhand](https://github.com/Skoun181/PetDiary#installation)
- [Setup-Token im Detail](https://github.com/Skoun181/PetDiary/blob/stable/docs/SETUP_TOKEN.md)
- [Backup und Umzug](https://github.com/Skoun181/PetDiary/blob/stable/docs/BACKUP_MIGRATION.md)
- [Releases](https://github.com/Skoun181/PetDiary/releases)
- [Docker Hub Tags](https://hub.docker.com/r/skoun181/petdiary/tags)
