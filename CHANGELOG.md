# Changelog

## 0.0.8 – Termine mit Untereinträgen

- Termine fassen Impfungen, Untersuchungen und weitere Untereinträge zusammen. Jeder Eintrag bleibt in seiner Kategorie sichtbar und kann eine eigene Erinnerung haben.
- Neue Termine erfordern das Gewicht in kg. Bestehende Termine können ohne Nachtrag bearbeitet werden.
- Die Terminauswahl zeigt den Tiernamen und berücksichtigt nur Termine desselben Tieres.
- SQLite-Schema 5 speichert die Zuordnung. ZIP-Sicherungen aus Schema 1 bis 4 bleiben importierbar. Vor dem Update eine separate Sicherung erstellen und das bestehende Volume beibehalten.

## 0.0.7 – authentik, Sitzungsbegrenzung und Medikamentenhistorie (4. Dezember 2026)

- Optionales OIDC-SSO mit Gruppenfreigabe, PKCE, State und ID-Token-Prüfung; lokaler Login bleibt verfügbar.
- Einstellungsübersicht für SSO und integrierte Hilfe für authentik und Home Assistant.
- Serverseitiger Auto-Logout nach 30 Minuten Inaktivität oder maximal 480 Minuten; beide Werte konfigurierbar.
- Einmaliges Setup-Token für neue Installationen und Begrenzung von Anmeldeversuchen.
- Additive Schema-4-Migration und Erhalt dokumentierter Medikamentengaben bei Planänderungen. Portable ZIPs aus Schema 1–3 bleiben importierbar.
- Vor Upgrade externe Sicherung anlegen, bestehendes Volume behalten. Erneut anmelden.

## 0.0.6 – Kosten, Gesundheitsakte als PDF und Dark Mode

- Kostenverwaltung je Tier mit Kategorien, Jahresfilter, Erstattungen, Eigenanteil, Diagrammbalken und optionaler Verknüpfung zu Akteneinträgen/Rechnungsanhängen.
- Lokal generiertes PDF der Gesundheitsakte pro Tier; Anhänge namentlich aufgeführt, keine eingebetteten Dateien.
- Hell/Dunkel/System, browserlokal gespeichert.
- SQLite-Schema 3: mehrere Aktenverknüpfungen pro Kosteneintrag, einmalige Betragszählung, Migration bestehender Einzelverknüpfungen; Backup und Import einschließlich aller Verknüpfungen; ältere Schema-1/2-ZIPs bleiben importierbar.

## 0.0.5 – Portables Backup, Import und Serverumzug

- ZIP-Export über Einstellungen mit SQLite Online-Backup, Metadaten, Prüfsumme und vollständigen Bildern/PDFs.
- Administratorpasswort-Hash, API-Token-Hash, Session-Geheimnis und Kontodaten bleiben aus portablen Exporten ausgeschlossen; nach dem Import gelten ausschließlich die Zugänge der Zielinstanz.
- ZIP-Import mit Integritäts-, Schema-, Größen- und Pfadprüfung, automatischem internen Sicherheitsbackup und atomarem Datenersatz.
- Separate Dockhand-Testinstallation mit eigenem Volume und Port 8081; die produktive Stable-Installation lässt sich ebenfalls ohne Datenverlust aktualisieren, sofern das bestehende Volume erhalten bleibt.
- Vollständige Schritt-für-Schritt-Anleitung für Export, Import, alte 0.0.4-Versionen und Dockhand-Umzüge.


## 0.0.4 – Jahresvorschau für Erinnerungen

- Dashboard zeigt offene Erinnerungen der nächsten 365 Tage inklusive überfälliger Einträge.
- Erinnerungs-API nutzt 365 Tage als Standard; individuelle days-Parameter (0–3650) bleiben möglich.
- Home-Assistant-Beispiele, API-Einstellungen und Anleitung aktualisiert. Bestehende HA-URLs mit days=30 müssen auf days=365 angepasst werden.
- Medikamenten-API und bestehende Daten unverändert.

## 0.0.3 – Präparatekatalog für Katzen und Hunde

- 343 Katzen- und 468 Hundeeinträge aus den bereitgestellten A–Z-Listen übernommen (540 unterschiedliche Namen, davon 458 neu).
- Insgesamt 607 unterschiedliche Grundkatalog-Bezeichnungen inklusive früherer detaillierter Präparatevarianten.
- Tierart-bezogene Priorisierung und Quellenhinweise in Haupt- und Zusatzmedikamenten; Quellmarkierungen bleiben erhalten, ohne sie in gespeicherte Produktnamen zu übernehmen.
- Keine automatische Therapieempfehlung oder Zulassungsprüfung. Freitext und bereits gespeicherte Daten bleiben unverändert.
- Regressionstests für Import, Suchreihenfolge, Markierungen, Varianten und eigene Präparate.

## 0.0.2 – Medikamentengaben

- Veröffentlichungen über dauerhafte Branches stable und develop mit automatisierten GitHub Releases und Docker Hub Tags.

- Bereits verabreichte Medikamente ohne Uhrzeit oder Kurdauer dokumentieren.
- Mehrere Medikamente pro Termin, Untersuchung oder Medikamenteneintrag; jeder zusätzliche Block hat eigene Angaben und optionalen Plan.
- Zeitlose Pläne erzeugen eine Gabe pro Tag ohne feste Uhrzeit; API liefert scheduled_at: null und time: leer.
- Bestehende Pläne und Häkchen bleiben bei technischen Migrationen erhalten. Geänderte oder gelöschte Pläne betreffen nur deren Häkchen.

## 0.0.1 – erste Vorabversion

- Lokale Browser-Ersteinrichtung, Anmeldung, Kontoeinstellungen und API-Token-Verwaltung ohne Pflicht-.env.
- Mehrere Haustiere, Profilbilder, durchsuchbare Tierarten/Rassen/Farben/Kennzeichnungsfelder mit Freitext.
- Chronologische Akten, Kategorien, digitaler privater Impfpass, PDF- und Bildvorschau.
- Lokaler Präparate-Startkatalog mit Varianten und eigenen Einträgen.
- Medikamentenpläne, tägliche Gaben, Wochenkalender, Erledigt-Status.
- Lesende Home-Assistant-API für Fälligkeiten und Medikamentengaben.
- Persistentes SQLite-Volume, Docker Compose, Backup- und Passwort-Recovery-Dokumentation.
- Illustrationen und Projekt-Handbuch.

