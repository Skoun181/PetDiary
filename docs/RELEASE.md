# PetDiary – Entwicklung und Releases

## Branches
- stable: produktiver Quellcode, nur geprüfte Releases. Standardbranch.
- develop: laufende Entwicklung. Pushes führen Tests aus und veröffentlichen nach erfolgreichen Tests das separate GHCR-Image `ghcr.io/skoun181/petdiary:develop`; Docker Hub bleibt bis zum Stable-Merge unverändert.

Temporäre Arbeitsbranches dürfen nach dem Merge gelöscht werden. Versionshistorie über unveränderliche Git-Tags und GitHub Releases, keine dauerhaften Release-Branches.

## Neue Version
1. Änderungen auf develop durchführen und testen. VERSION erhöhen (z. B. 0.0.2 → 0.0.3); für neue Features gegebenenfalls Minor/Major erhöhen. Die Versionsangabe im Dockerfile und die Dokumentation anpassen, CHANGELOG.md ergänzen.
2. Einen Pull Request von develop nach stable öffnen. Tests unter Checks abwarten und Änderungen prüfen.
3. Merge durchführen (Merge Commit empfohlen, damit beide dauerhaften Branches eine gemeinsame Historie behalten).
4. Die GitHub Action testet stable, baut linux/amd64 und linux/arm64 und veröffentlicht das Image auf Docker Hub unter dem Versions-Tag (z. B. 0.0.3) sowie latest und stable. Erst nach erfolgreichem Push legt sie das GitHub Release und den Git-Tag v0.0.3 an.
5. Unter Actions, Releases und Docker Hub Tags den Erfolg kontrollieren; danach Dockhand/Portainer aktualisieren. Vorher das bestehende Datenvolume sichern.

VERSION muss für jede neue veröffentlichte Code-Version erhöht werden. Wenn ein Release bereits existiert, überspringt die Pipeline das Veröffentlichen. Reine Dokumentationsänderungen ohne Versionswechsel sind möglich. Keine bestehenden Versions-Tags verschieben oder erneut veröffentlichen. Nicht mehrere Versionsmerges gleichzeitig durchführen.

## Einmalige Konfiguration
In GitHub Settings → Secrets and variables → Actions müssen die Repository Secrets DOCKERHUB_USERNAME und DOCKERHUB_TOKEN (Docker Hub Read & Write) vorhanden sein. Die Pipeline verwendet den integrierten GITHUB_TOKEN mit contents: write nur im Release-Job. Keine Geheimnisse im Repository speichern.

Standardbranch auf stable setzen. Branch-Regeln für stable: Pull Requests voraussetzen, Force Push und Löschen blockieren, Test-Job als Pflichtcheck erst nach einem erfolgreichen Durchlauf konfigurieren; bei Einzelentwicklung 0 erforderliche Freigaben. Keine Regel darf die automatische Erstellung neuer Versions-Tags durch den Workflow verhindern.

## Fehlerbehebung
Unter [Actions](https://github.com/Skoun181/PetDiary/actions) den fehlgeschlagenen Schritt öffnen. Bei einem Fehler vor dem GitHub Release kann der fehlgeschlagene Job nach Behebung erneut ausgeführt werden. Wenn ein Docker-Versionstag bereits veröffentlicht wurde, aber das GitHub Release fehlt, zuerst prüfen, ob Image, Commit und VERSION zusammengehören; dann fehlendes Release für genau diesen Commit nachtragen. Nicht blind bestehende Tags überschreiben. Manuell gestartete Workflows veröffentlichen ausschließlich vom Branch stable.

[Releases](https://github.com/Skoun181/PetDiary/releases) · [Docker Hub](https://hub.docker.com/r/skoun181/petdiary/tags)

## Version 0.0.5

Die ZIP-Export-/Importfunktion wurde nach erfolgreichen Integrationstests und Docker-Smoke-Test aus `develop` über einen Pull Request nach `stable` übernommen. Der Release-Workflow erstellt die GitHub-Version `v0.0.5` und Docker-Hub-Tags `0.0.5`, `latest` und `stable`. Ein Umzug vorhandener produktiver Instanzen ist ausschließlich nach einer separaten Sicherung und Erhalt des bisherigen Volumes zu empfehlen. Für ältere 0.0.4-Installationen steht der einmalige Offline-Konverter in [BACKUP_MIGRATION.md](BACKUP_MIGRATION.md) bereit.


## Version 0.0.6

Kostenverwaltung mit Mehrfachverknüpfungen, PDF-Gesundheitsakte und Dark Mode. SQLite-Schema 3 wird beim Start automatisch angelegt; bestehende Einzelverknüpfungen werden übernommen. Portable ZIPs aus Schema 1 und 2 sind importierbar. Vor dem Update ein externes Backup erstellen und das bestehende Volume beibehalten. Für einen Downgrade eine Sicherung aus der früheren Version und ein separates Volume verwenden.

## Version 0.0.7

Optionales authentik-SSO, SSO-Übersicht, integrierte Hilfe und konfigurierbare Sitzungsgrenzen. Setup-Token schützt neue Installationen. Schema 4 erhält die dokumentierte Medikamentenhistorie. Vor dem Update eine separate SQLite-Sicherung anlegen; bestehendes Volume und lokale Zugangsdaten beibehalten. Erneut anmelden. Alte Schema-1–3-ZIPs bleiben importierbar.

## Version 0.0.8

- Termine fassen Impfungen, Untersuchungen und weitere Untereinträge zusammen. Jeder Eintrag bleibt in seiner Kategorie sichtbar und kann eine eigene Erinnerung haben.
- Neue Termine erfordern das Gewicht in kg. Bestehende Termine können ohne Nachtrag bearbeitet werden.
- Die Terminauswahl zeigt den Tiernamen und berücksichtigt nur Termine desselben Tieres.
- SQLite-Schema 5 speichert die Zuordnung. ZIP-Sicherungen aus Schema 1 bis 4 bleiben importierbar. Vor dem Update eine separate Sicherung erstellen und das bestehende Volume beibehalten.
