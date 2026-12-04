# Authentik (OIDC) und Sitzungen – Develop

PetDiary bleibt eine Einzel-Admin-Installation. OIDC ist optional. Jedes Mitglied der
explizit erlaubten Gruppe erhält Zugriff auf dieselben Tierdaten und dieselben
Anwendungsrechte wie der lokale Administrator. Es werden keine separaten Konten
oder Datenbestände erzeugt. Benutze daher eine dedizierte Admin-Gruppe, keine
allgemeine Benutzergruppe. Lokale Ersteinrichtung und Passwort-Anmeldung bleiben
erhalten. Passwortwechsel, API-Token-Verwaltung und Backup/Restore benötigen
weiterhin das aktuelle **lokale** Admin-Passwort, auch nach einem OIDC-Login.

In Develop findest du unter **Einstellungen → SSO / authentik** die tatsächlich geladenen Werte, den Konfigurationsstatus und die Session-Timeouts. Über **?** öffnest du die integrierte Schritt-für-Schritt-Hilfe. Secrets werden nicht angezeigt; die Einrichtung erfolgt weiterhin im Docker-Stack.

## Authentik vorbereiten

1. Gruppe `petdiary-admins` erstellen; ausschließlich gewünschte Admins hinzufügen.
2. Anwendung PetDiary Develop mit Slug `petdiary-develop` und OAuth2/OpenID-Provider
   erstellen. Client-Typ Confidential, Authorization Code, PKCE S256.
3. Signaturschlüssel wählen; Issuer-Modus pro Provider (nicht global).
4. Exakte Strict Redirect URI: `https://<develop-host>/auth/oidc/callback`.
   Keine Wildcards. PetDiary muss über HTTPS erreichbar sein.
5. Scope Mappings `openid` und `profile` aktivieren. Der signierte ID-Token muss
   `groups` als Liste der Gruppennamen enthalten (Standard-Profil-Mapping).
   Dazu unter Advanced protocol settings die Option Include claims in ID token aktivieren.
6. Die Anwendung an `petdiary-admins` binden. Keine zusätzlichen Freigaben.
   Client-ID und Client-Secret in Dockhand als Umgebungsvariablen setzen.

## Develop konfigurieren (Beispiel)

Vor dem Update die Develop-Datenbank sichern; das bestehende Develop-Volume
beibehalten. Stable nicht ändern. Nach erfolgreichem GHCR-Workflow das neue Image
ziehen und den Develop-Stack aktualisieren. Ergänze im bestehenden Service:

```yaml
environment:
  COOKIE_SECURE: "1"
  PETDIARY_OIDC_ISSUER: "https://authentik.example.org/application/o/petdiary-develop/"
  PETDIARY_OIDC_CLIENT_ID: "petdiary-develop"
  PETDIARY_OIDC_CLIENT_SECRET: "${PETDIARY_OIDC_CLIENT_SECRET}"
  PETDIARY_OIDC_REDIRECT_URI: "https://petdiary-develop.example.org/auth/oidc/callback"
  PETDIARY_OIDC_GROUP: "petdiary-admins"
  PETDIARY_SESSION_IDLE_MINUTES: "30"
  PETDIARY_SESSION_MAX_MINUTES: "480"
```

Issuer exakt aus dem Discovery-Dokument übernehmen (inkl. abschließendem Slash,
falls vorhanden); HTTPS-Host und Client-ID anpassen. Secret in den Stack-Variablen
hinterlegen, nicht committen. Der Container muss authentik per DNS und vertrauenswürdigem
HTTPS erreichen können. Keine TLS-Prüfung abschalten. Mit Secure-Cookie ist auch
der lokale Login über HTTPS zu verwenden. Reverse Proxy auf Develop-Port 8081
weiterleiten; keine Host-Header-basierte Redirect-URI.

Sind die OIDC-Einstellungen leer oder unvollständig, wird der OIDC-Login nicht
angeboten. Bei einem Ausfall des IdP bleibt das lokale Formular nutzbar.
Zum Deaktivieren die OIDC-Variablen entfernen und Container neu starten.

## Automatische Abmeldung

Beide Anmeldearten: standardmäßig 30 Minuten ohne Aktivität, spätestens nach
480 Minuten (8 Stunden). Werte in Minuten, Idle 1–1440, Max 1–10080. Serverseitige
Prüfung bei jedem geschützten Request, Browser-Weiterleitung zur Loginseite bei
Ablauf. Echte Browser-Interaktionen können die Inaktivitätsfrist erneuern,
Statusabfragen und Home-Assistant-API nicht. Alte Sitzungen ohne Zeitstempel
werden bei der ersten Anfrage nach dem Upgrade ungültig. Offene ungespeicherte
Formulare können bei Ablauf verloren gehen. Die Abmeldung betrifft nur PetDiary;
eine zentrale authentik-SSO-Sitzung kann bestehen bleiben. Gruppen werden beim
OIDC-Login geprüft, nicht kontinuierlich. Geänderte Gruppenmitgliedschaft greift
spätestens bei der nächsten Anmeldung bzw. nach maximaler Sitzungsdauer.

## Testplan

- Lokal anmelden, abmelden und erneut anmelden; OIDC aus/unvollständig und
  authentik nicht erreichbar: lokalen Login über HTTPS prüfen.
- Erlaubtes authentik-Konto anmelden; nicht berechtigtes Konto ablehnen lassen.
- Callback ohne gültigen Login-Start darf keine Sitzung eröffnen.
- Lokal und OIDC nach Inaktivität abmelden (zum Testen Idle auf 1 Minute setzen),
  mit Interaktion eingeloggt bleiben; maximale Sitzungsdauer beachten.
- Lokale Passwortbestätigung, CSRF-Schutz und Home-Assistant-Bearer-API prüfen.
- Danach die gewünschten Timeout-Werte zurücksetzen.
