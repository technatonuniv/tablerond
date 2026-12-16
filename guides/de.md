# Tablerond – Benutzerhandbuch

## Deine erste Diskussion

1. Wähle **Projekt hinzufügen** und einen Ordner, in dem Tablerond die Diskussion speichern kann. Nimm für den ersten Versuch einen leeren Ordner.
2. Wähle **Neuer Chat** und stelle eine Frage. Zum Beispiel „Wie kann ich meine Notizen ordnen? Schlage zwei Methoden vor und nenne jeweils einen Vorteil.“
3. Wähle die Teilnehmer aus. Für **Alle fragen** reicht ein Modell. Für eine Diskussion brauchst du mindestens zwei Plätze.
4. Prüfe die Empfänger und klicke auf **Starten**. Du kannst jederzeit pausieren, Informationen ergänzen oder die Diskussion stoppen.

Mit `python run.py --demo --open` probierst du simulierte Antworten aus, ohne Modellkontingent zu verbrauchen. Dateiaktionen und das Abrufen angehängter Webseiten finden auch in der Demo tatsächlich statt.

## Ein Modell verbinden

Eine CLI ist ein Programm auf deinem Computer. Über eine API kann Tablerond ein Modell direkt ansprechen. Beide Varianten lassen sich in einem Chat kombinieren.

- Für Claude Code oder Codex CLI öffnest du die Einstellungen des Teilnehmers und meldest dich bei Bedarf an.
- Wähle für eine API **API hinzufügen**. Gib den Dienst und die Region an, aus denen dein Schlüssel stammt. Trage die genaue Modell-ID ein und prüfe das Ziel. Füge den Schlüssel nur ins Schlüsselfeld ein.
- Starte für Ollama oder LM Studio einen vertrauenswürdigen lokalen Server und gib die lokale Modell-ID ein. Prüfe, dass der Server keine Daten in die Cloud weiterleitet.

**Schlüssel auf diesem Computer speichern** nutzt die Schutzfunktionen deines Betriebssystems. Verwende diese Option nur mit einem vertrauenswürdigen Benutzerkonto. Sonst bleibt der Schlüssel bis zum Serverstopp im Speicher. **Schlüssel löschen** entfernt auch den gespeicherten Schlüssel. Beim Schließen des Browsers läuft der Server weiter.

Das Speichern eines Profils sendet keine Anfrage. **Testen** kann Geld kosten. Ein Chat-Abo umfasst nicht unbedingt den API-Zugriff.

Tablerond sucht automatisch nach installierten CLIs. Fehlt eine, klicke beim Teilnehmer auf das Ordnersymbol und wähle die Programmdatei oder füge den vollständigen Pfad ein. Mit **Automatisch suchen** setzt du die Auswahl zurück.

## Daten freigeben

Öffne **Projektzugriff** für einen API-Teilnehmer. Prüfe Ordner und Modell. Deine Auswahl gilt für dieses Profil in diesem Projekt.

- **Bei jeder Anfrage** kannst du vor dem Senden den genauen Text lesen. Lehnst du ab, wird nichts gesendet.
- **Einmal pro Chat** ist die Voreinstellung. Nach einem Stopp, einer Abzweigung oder einem Neustart musst du erneut bestätigen.
- **Freie Diskussion** erlaubt dem gewählten Profil, ohne weitere Rückfragen zu antworten. Kostenlimits gelten weiterhin.

Standardmäßig wird nur der Chattext geteilt. Dateien und Webseiten sowie Git-Änderungen gibst du separat frei. Antworten und Zitate können Angaben aus ausgeschlossenen Dateien enthalten. Bereits gesendete Daten lassen sich durch geänderte Berechtigungen nicht zurückholen.

## Das Gespräch steuern

Bei **Diskussion** gehen die Teilnehmer aufeinander ein. Die **Blindrunde** sammelt zuerst unabhängige Meinungen und eröffnet dann die Diskussion. Bei **Alle fragen** bleiben die Antworten unabhängig.

Unter **Rollen und Plätze** kannst du eine Rolle vergeben oder einen zweiten Platz hinzufügen. Mit `@Codex` sprichst du einen Teilnehmer direkt an. Bei **Pause** werden laufende Antworten noch abgeschlossen. **Stoppen** unterbricht die Diskussion und erhält den Verlauf.

Fordere eine **Zusammenfassung** der Entscheidungen und nächsten Schritte an. Ein **Schlichter** kann Streitpunkte prüfen. Sieh nach, wer das Gespräch erhält.

## Materialien teilen

Hänge eine Textdatei an, wähle eine Projektdatei, füge eine Webseite hinzu oder wähle Git-Änderungen aus. Prüfe die Auswahl vor dem Senden. Passwörter und private Schlüssel gehören weder in Nachrichten noch in Anhänge.

Direkt per API verbundene Teilnehmer haben keinen Zugriff auf den Projektordner oder Bilder. Sie erhalten den freigegebenen Text mit bis zu den letzten 60.000 Zeichen aus Diskussion und Materialien. Eine CLI kann Projektdateien lesen. Verwende nur vertrauenswürdige Befehle.

## Kosten begrenzen

Beginne mit einem niedrigen Tageslimit für Aufrufe. Alle Plätze und Chats eines Profils teilen sich das Kontingent. Tests, Zusammenfassungen und Schiedssprüche zählen mit.

Lege unter **Name, Limits und Preise** die Antwortlänge und beide Preise pro Million Token fest. Ein Token ist ein kleines Textstück. Unter **Weitere Optionen** kannst du den gesamten Chat begrenzen.

Dollarbeträge sind Schätzungen. Vor dem Senden reserviert Tablerond den Betrag für die maximal mögliche Antwort. Bei unbekanntem Verbrauch bleibt die Schätzung bestehen. Auch abgebrochene Anfragen können Kosten verursachen. Lege zusätzlich beim Anbieter ein Limit fest.

## Vorgeschlagene Änderungen prüfen

Der Arbeitsmodus ist standardmäßig aus. Claude Code und Codex CLI können direkt in einem separaten Git-Branch arbeiten. Geeignete API-Profile können Tablerond-Werkzeuge in einer separaten Kopie mit oder ohne Git anfordern.

Öffne **Working copies** im Chat oder auf der Karte eines Teammitglieds. Gib relative Pfade für vorhandene und neue UTF-8-Dateien an. Wähle Schreibrechte und Werkzeuge getrennt aus. Git verwendet den letzten Commit ohne lokale Änderungen. Prüfe Empfänger, Anfrage und vorgeschlagene Aktion. Prüfungen nutzen Text- oder JSON-Regeln. Der Build erstellt eine ZIP-Datei mit den Quellen. Lies vor Übernahme oder Export alle Seiten des Vergleichs.

- **Branch behalten** speichert einen Commit auf dem separaten Branch.
- **Auf Arbeitsordner anwenden** übernimmt die Änderungen ohne Commit in deinen Arbeitsordner.
- **Verwerfen** löscht die separat vorgenommenen Änderungen.

Meldet Git ein Problem, prüfe vor dem nächsten Versuch die Arbeitskopie.

## Teams, Prüfung und Sicherung

Wähle **Teams → New team**. Bestimme den Architekten, beschreibe das Ziel und trage pro Zeile ein Abnahmekriterium ein. Füge Prüfer hinzu und lege ein gemeinsames Aufruflimit fest. Prüfe eine Anfrage oder genehmige eine begrenzte Serie. Wiederholte Änderungen erfordern eine eigene Freigabe. **Forecast and usage** zeigt den Verbrauch. Die Prognose verändert das Limit nicht.

Legen Sie fest, wer Mitglieder hinzufügen und Aufgaben delegieren darf. Geben Sie in den erweiterten Einstellungen zulässige Pfade und schreibberechtigte Plätze wie S1 an. Regeln Sie Änderungen, Tests und ZIP-Erstellung getrennt. Nutzen Sie für parallele Aufgaben eigene Kopien. Prüfen Sie vor dem Protokolltest den Empfänger. Jeder Schritt kann einen API-Aufruf kosten.

Fragen und Vorschläge lassen eingereichte Arbeit unverändert. Eine Anweisung öffnet betroffene Aufgaben erneut. Bei Bedarf können Sie ein Mitglied oder eine ganze Gruppe anhalten. Vergleichen Sie die Varianten, begründen Sie geänderte Tests und prüfen Sie die gewählte Version. Bei der Abnahme entsteht ein lokaler Sicherungspunkt, bei Bedarf in mehreren Teilen. Erfassen Sie bestätigte Fehler für spätere Vergleiche.

Gib den Stand zur Prüfung frei. Die Abnahme des Berichts lässt das Projekt unverändert. Bestätige die Übernahme separat. Prüfe nach einem Neustart abgebrochene Versuche. Wähle unter **Checkpoints and backups** die zu sichernden Daten aus. Lokale Prüfpunkte sind unverschlüsselt. Bewahre das Passwort der verschlüsselten Sicherung getrennt auf. Importe bleiben in einem inaktiven Archiv.

Prüfe im Teilnehmerbereich manuell auf CLI-Updates oder aktiviere die tägliche Prüfung. Tablerond ruft öffentliche Versionsangaben ab. Du entscheidest über die Installation.

## Chats finden und speichern

Wähle ein Projekt in der Seitenleiste oder suche nach einem Ausdruck. Mit **Ab hier verzweigen** kannst du ab einer Nachricht eine neue Richtung ausprobieren. Exportiere Gespräche im Bereich „Teilnehmer“. Prüfe den exportierten Text vor der Weitergabe.

Chats liegen im Projekt unter `.tablerond/`. Schließe diesen Ordner von Git aus. Beim Löschen eines Chats wandert sein Ordner nach `.trash`. Entwürfe liegen im Datenordner der Anwendung.

Wenn du ein Projekt aus der Liste entfernst, werden seine Chats gestoppt. Die Dateien bleiben erhalten. Kann Tablerond den gespeicherten Verlauf lokal nicht bestätigen, bleibt er lesbar. Die CLI-Teilnehmer starten neue Sitzungen und die Websuche ist ausgeschaltet.

Öffnen Sie **Bibliothek** in der Seitenleiste, um Chats aus Tablerond, Codex, Claude Code, Gemini und Antigravity an einem Ort zu sammeln. Das Verbinden einer Quelle und ihre Vorschau ändern nichts; Sie wählen selbst, was hinzukommt. Dort können Sie suchen, exportieren, ein Archiv wiederherstellen und einen Chat hier oder in einem anderen Client fortsetzen. Nichts wird ohne Ihre Zustimmung gesendet.

## Probleme beheben

- **Keine Antwort** – Prüfe, ob eine Anfrage auf Freigabe wartet, der Chat pausiert, eine Anmeldung fehlt oder ein Limit erreicht ist.
- **Schlüssel nicht verfügbar** – Entsperre den Schlüsselspeicher des Systems und klicke auf **Erneut suchen**. Gib bei Bedarf den Schlüssel erneut ein.
- **HTTP 401 oder 403** – Prüfe Anbieter, Region und Zugangsdaten.
- **HTTP 429** – Prüfe vor dem nächsten Versuch die Aufruf- und Kostenlimits des Anbieters.
- **Seite gesperrt** – Öffne Tablerond erneut über das Startprogramm. Gib den privaten Startlink nicht weiter.
