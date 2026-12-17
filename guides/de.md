# Tablerond-Benutzerhandbuch

## Ihre erste Diskussion

1. Wählen Sie **Projekt hinzufügen** und suchen Sie einen Ordner aus, den die Teilnehmer lesen dürfen. Für den ersten Versuch eignet sich ein leerer Ordner.
2. Wählen Sie **Neuer Chat** (Ctrl+N) und stellen Sie eine Frage. Probieren Sie zum Beispiel: „Schlage zwei Wege vor, meine Notizen zu ordnen. Nenne zu jedem einen Vorteil.“
3. Wählen Sie die Teilnehmer aus. **Alle fragen** funktioniert auch mit nur einem Modell. Für eine Diskussion wählen Sie mindestens zwei Plätze.
4. Prüfen Sie die Empfänger und klicken Sie auf **Starten**. Sie können jederzeit pausieren, Kontext ergänzen oder anhalten.

Starten Sie mit `python run.py --demo --open`, um simulierte Antworten ohne Verbrauch Ihres Kontingents auszuprobieren. Dateioperationen und das Öffnen angehängter Webseiten sind auch in der Demo echt.

Tablerond speichert jeden Chat in `.tablerond/` innerhalb des Projekts. Tragen Sie diesen Ordner in Ihre `.gitignore` ein.

## Das Fenster

Das linke Feld hat drei Tabs: **Chats**, **Bibliothek** und **Teams**. **Einstellungen** finden Sie darunter und oben rechts. Ist das Feld schmal, zeigen die Tabs nur Symbole; fahren Sie mit der Maus darüber, um den Namen zu sehen. In der Mitte stehen die geöffneten Dokumente als Tabs: Chats, Bibliotheksgespräche, Teams und diese Anleitung. Das Feld **Details** rechts hat für den geöffneten Chat zwei Tabs: **Teilnehmer** und **Chat** mit Modus, Budget und Werkzeugen. Ziehen Sie an den Rändern zwischen den Feldern, um die Größe zu ändern, oder blenden Sie ein Feld über **Ansicht** aus und wieder ein.

- Das Suchfeld oben (Ctrl+K) durchsucht die Chats Ihrer Projekte, bei geöffnetem Tab **Bibliothek** dagegen alle verbundenen Quellen.
- **Ansicht → Geteilte Ansicht** (Ctrl+\\) zeigt zwei Dokumente nebeneinander. Klicken Sie mit der rechten Maustaste auf einen Tab, um ihn **Auf die andere Seite verschieben**, **In neuem Fenster öffnen** oder **Andere Tabs schließen** zu lassen. Ctrl+W schließt den aktuellen Tab.
- Unter **Ansicht** finden Sie außerdem **Vergrößern**, **Verkleinern** und **Originalgröße** (Ctrl+0), **Design** und **Layout zurücksetzen**.
- Das Menü **Hilfe** öffnet diese **Anleitung** (F1) und **Über Tablerond**; dort sehen Sie den Datenordner.

**Einstellungen** (das Zahnrad oben rechts) zeigen die am häufigsten genutzten Einstellungen zuerst und speichern jede Änderung sofort. Unter **Allgemein** legen Sie **Sprache** (gilt nach einem Neustart), **Design** und **Benachrichtigungen** fest. Benachrichtigungen sind standardmäßig aus. **Ohne Nachrichtentext** meldet nur, dass ein Chat angehalten hat oder Sie braucht; **Mit Nachrichtentext** zeigt auch die Antwort.

Läuft beim Schließen des Fensters noch Arbeit, fragt Tablerond, ob es **Im Hintergrund weiterlaufen** soll (im Infobereich) oder **Stoppen und beenden**. Über das Symbol im Infobereich öffnen Sie es wieder.

Dieselbe App läuft auch als Seite im Browser. Wählen Sie **Datei → Browserversion öffnen** oder starten Sie Tablerond mit `--browser`. Auf der Seite ist das linke Feld eine Seitenleiste, und das Feld **Details** öffnen Sie mit der Schaltfläche dafür. Eine heruntergeladene Version öffnet die Seite von selbst, wenn das Fenster nicht starten kann.

## Ein Modell verbinden

Ein CLI ist ein Programm, das auf Ihrem Computer installiert ist. Über eine API kann Tablerond ein Modell direkt ansprechen. Beides können Sie in einem Chat kombinieren.

- Tablerond sucht nach Claude Code, Codex CLI und anderen bekannten CLIs. Sie sehen sie unter **Einstellungen → Teilnehmer**. Verlangt ein CLI eine Anmeldung, klicken Sie auf **Anmelden**; den Code von der Anmeldeseite tragen Sie in das Feld ein, das Tablerond zeigt. **Testen** prüft, ob das CLI antwortet.
- Wurde ein CLI nicht gefunden, klicken Sie auf **Erneut suchen** oder wählen Sie mit **Durchsuchen…** neben **CLI-Pfad** das Programm aus. **Automatisch suchen** macht diese Auswahl rückgängig. Der Pfad gilt für alle Plätze, Vorlagen und Chats, die dieses CLI nutzen.
- Wählen Sie unter **Modell** ein Modell aus oder geben Sie seine ID ein. Manche CLIs bieten auch **Denkaufwand**. Zusätzliche Plätze können andere Modelle verwenden.
- **CLI hinzufügen** verbindet ein weiteres Kommandozeilenprogramm, das die Eingabe von der Standardeingabe liest. **Gemini-Voreinstellung** füllt die Angaben für das Gemini CLI aus.
- Für eine API wählen Sie **API hinzufügen**. Wählen Sie den Dienst und die Region, bei denen Ihr Schlüssel ausgestellt wurde. Geben Sie die genaue Modell-ID ein und prüfen Sie das Ziel. Fügen Sie den Schlüssel nur im Feld **API-Schlüssel** ein. Ihre Profile listet **Einstellungen → API-Anbieter** auf.
- Für Ollama oder LM Studio starten Sie einen vertrauenswürdigen lokalen Server und wählen ihn unter **API hinzufügen**. Prüfen Sie, dass der Server keine Daten in die Cloud weiterleitet.

**Schlüssel auf diesem Computer speichern** nutzt den Schutz Ihres Betriebssystems. Verwenden Sie das nur mit einem vertrauenswürdigen Benutzerkonto. Sonst gilt der Schlüssel nur, bis Tablerond beendet wird. **Schlüssel löschen** entfernt auch den gespeicherten Schlüssel.

Das Speichern eines Profils sendet keine Anfrage. **Testen** kann Geld kosten. Das Abonnement einer Chat-App enthält womöglich keinen API-Zugang.

**Einstellungen → CLI-Updates** vergleicht die installierten CLIs mit ihren öffentlichen Versionen. **Alle prüfen** liest nur öffentliche Versionsangaben. Sie können die Prüfung **Beim Start und alle 24 Stunden** einschalten. Tablerond installiert nie selbst Updates; das bleibt Ihnen überlassen.

## Festlegen, was geteilt wird

Wählen Sie für einen API-Teilnehmer **Projektzugriff**. Prüfen Sie Ordner und Modell. Ihre Auswahl gilt für dieses Profil in diesem Projekt.

- **Bei jeder Anfrage** zeigt Ihnen vor jedem Senden den genauen Text. Lehnen Sie ab, wird nichts gesendet.
- **Einmal pro Chat** ist die Voreinstellung. Nach einem Stopp, einer Verzweigung oder einem Neustart bestätigen Sie erneut.
- **Freie Diskussion** lässt das gewählte Profil antworten, ohne jedes Mal zu fragen. Ausgabelimits gelten weiterhin.

Standardmäßig wird nur der Chattext geteilt. Dateien und Webseiten oder Git-Änderungen schalten Sie unter **Zusätzlich teilen** getrennt ein. Antworten und Zitate können Informationen aus einer Datei enthalten, auch wenn die Datei selbst ausgeschlossen ist. Eine Änderung des Zugriffs holt bereits gesendete Daten nicht zurück.

Wartet eine Anfrage auf Sie, zeigt der Chat **Prüfung ausstehend**. Öffnen Sie **Anfrage prüfen**, lesen Sie den Text und wählen Sie **Einmal senden** oder **Ablehnen**.

## Eine Diskussion führen

**Neuer Chat** fragt nach **Projekt**, **Thema** und den Teilnehmern. Eine **Vorlage** füllt eine häufige Aufgabe aus, etwa ein Code-Review. Mit **Rollen und Plätze** geben Sie einem Teilnehmer eine Rolle, fügen einen zweiten Platz desselben Modells hinzu oder entfernen einen. **Weitere Optionen · Sprache, Tempo und Budget** enthält:

- **Modus**: **Diskussion** lässt die Teilnehmer aufeinander antworten; **Blindrunde** sammelt zuerst getrennte Meinungen und beginnt dann die Debatte; **Alle fragen** hält die Antworten unabhängig.
- **Diskussionssprache**, die sich von der Sprache der Oberfläche unterscheiden darf.
- **Websuche** für CLIs, die sie unterstützen, und **Kurze Antworten** mit höchstens 150 Wörtern.
- **Automatische Pause nach** einer Anzahl von Antworten in Folge und ein **Budget** für den ganzen Chat.

Während der Chat läuft, schreiben Sie in das Feld darunter und senden mit Ctrl+Enter. Schreiben Sie `@Codex` (oder einen anderen Namen), um nur einen Teilnehmer zu fragen. **Pause** lässt laufende Antworten zu Ende gehen, **Fortsetzen** setzt fort, und **Stoppen** unterbricht die Diskussion und behält den Verlauf. **Jetzt antworten** auf der Karte eines Teilnehmers bittet ihn, als Nächster zu antworten.

Jede Nachricht hat eigene Aktionen: **Zitieren**, **Anheften**, **Erneut antworten**, **Ab hier verzweigen** und **Kopieren**. **Angeheftet** und **Entscheidungen** oben sammeln das Wichtige. **Zusammenfassung** bittet einen Teilnehmer, Entscheidungen und nächste Schritte zusammenzutragen. **Schiedsspruch** bittet einen **Schlichter**, jeden strittigen Punkt zu entscheiden. Prüfen Sie, wer die Unterhaltung erhält.

Änderungen an den Teilnehmern im Feld **Details** gelten ab der nächsten Antwort. Der Tab **Chat** dort ändert außerdem Modus und Tempo eines laufenden Chats, zeigt den **Materialordner** und bietet **Umbenennen** und **Chat löschen**. Ein gelöschter Chat wird in `.trash` im Projekt verschoben und kann von dort wiederhergestellt werden.

## Material teilen

Mit der Büroklammer neben dem Nachrichtenfeld können Sie **Dateien anhängen**, **Projektdatei anhängen** oder **Webseite anhängen**. Beim Anlegen eines Chats fügt **Git-Änderungen besprechen…** die nicht committeten Änderungen oder den Unterschied zwischen einem Commit oder Branch und einem anderen Branch hinzu. Prüfen Sie Ihre Auswahl vor dem Senden. Geben Sie keine Passwörter und privaten Schlüssel in Nachrichten und Anhänge.

Direkte API-Teilnehmer haben keinen Zugriff auf den Projektordner oder auf Bilder. Sie erhalten den erlaubten Text, darunter bis zu die letzten 60.000 Zeichen von Diskussion und Material. Ein CLI darf Projektdateien lesen. Verwenden Sie nur vertrauenswürdige Befehle.

Ihr ungesendeter Text bleibt für jeden Chat als Entwurf erhalten.

## Kosten steuern

Beginnen Sie mit einem niedrigen Tageslimit für Aufrufe. Ein Profil teilt sein Kontingent auf alle Plätze und Chats auf. Testaufrufe, Zusammenfassungen und Schiedssprüche zählen ebenfalls.

Öffnen Sie **Name, Limits und Preise**, um **Aufrufe pro Tag**, **Max. Ausgabetoken** und beide Preise pro Million Token festzulegen. Ein Token ist ein kleines Textstück. Ein **Tageslimit in USD** setzt diese Preise voraus. Unter **Weitere Optionen · Sprache, Tempo und Budget** begrenzt das **Budget** den ganzen Chat. Das Feld **Details** zeigt die heutigen Aufrufe, die heutige Schätzung und die Größe der letzten Anfrage, bei manchen CLIs auch die verbleibenden Limits des Tarifs.

Dollarbeträge sind Schätzungen. Vor dem Senden reserviert Tablerond Platz für die volle Antwort. Ist der Verbrauch unbekannt, bleibt die Schätzung bestehen. Das Stoppen einer Anfrage verhindert nicht unbedingt Kosten. Legen Sie auch beim Anbieter ein Limit fest.

## Pläne, Aufgaben und Export

Nach einer **Zusammenfassung** listet **Aufgaben** im Tab **Chat** die vereinbarten Schritte auf. **PLAN.md speichern** schreibt sie ins Projekt; Tablerond fragt nach, bevor es eine vorhandene Datei überschreibt. **GitHub-Issues erstellen** nutzt die GitHub CLI (`gh`) und fragt nach, bevor etwas angelegt wird.

**Exportieren** im Tab **Chat** speichert den Chat als **Chatverlauf (.md)**, **Seite (.html)** oder **Daten (.json)** und die letzte Zusammenfassung oder den letzten Schiedsspruch getrennt. Prüfen Sie den exportierten Text, bevor Sie ihn weitergeben.

## Vorgeschlagene Änderungen prüfen

Der Arbeitsmodus ist standardmäßig aus. Schalten Sie ihn unter **Einstellungen → Arbeitsmodus** ein. Dann können Claude Code und Codex CLI einen getrennten Git-Branch direkt bearbeiten: Wählen Sie **Umsetzen**, bestimmen Sie den **Ausführender Teilnehmer** und ergänzen Sie **Anweisungen (optional)**. Geeignete API-Profile können Tablerond-Werkzeuge in einer getrennten Kopie mit oder ohne Git anfordern.

Während der Ausführende arbeitet und danach zeigt **Änderungen** im Tab **Chat** den Branch. **Änderungen prüfen** zeigt den vollständigen Vergleich. **Vollständigen Vergleich herunterladen** speichert ihn.

- **Branch behalten** speichert einen Commit im getrennten Branch.
- **Auf Arbeitsordner anwenden** übernimmt die Änderungen ohne Commit in Ihren Arbeitsordner.
- **Verwerfen** wirft die getrennten Änderungen weg.

Öffnen Sie **Arbeitskopien** in einem Chat oder auf der Karte eines Teammitglieds. Listen Sie relative Pfade vorhandener und neuer UTF-8-Dateien auf. Beschreibbare Pfade und Werkzeuge wählen Sie getrennt aus. Git nutzt den letzten Commit und lässt lokale Änderungen aus. Prüfen Sie Empfänger, Anfrage und vorgeschlagene Operation. Prüfungen verwenden festen Text oder JSON-Regeln. Ein Build erzeugt ein ZIP der Quellen. Sehen Sie jede Seite des Vergleichs durch, bevor Sie anwenden oder exportieren.

Meldet Git ein Problem, prüfen Sie die Arbeitskopie, bevor Sie es erneut versuchen.

## Teams

Öffnen Sie **Teams → Neues Team**. Wählen Sie einen **Architekt**, beschreiben Sie das **Ziel** und listen Sie **Abnahmekriterien · eines pro Zeile** auf. Fügen Sie Mitwirkende mit Aufgaben hinzu oder Prüfer für eine **Unabhängige Prüfung**. Ein Team kann **Aus einer Diskussion** starten: Wählen Sie UTF-8-Dateien, Entscheidungen und Textanhänge aus einem gespeicherten Chat und prüfen Sie das kopierte Material.

Wählen Sie unter **Besetzungsregel** zwischen **Eigentümer genehmigt Besetzung** und **Architekt darf einstellen**. Beginnen Sie mit einem beaufsichtigten Lauf. Unter **Erweiterte Berechtigungen, Limits und Prüfung** listen Sie erlaubte Pfade und Schreibende auf, zum Beispiel S1. Legen Sie Berechtigungen für Änderungen, Tests und ZIP-Builds getrennt fest. Geben Sie parallelen Aufgaben getrennte Kopien. Setzen Sie ein gemeinsames Aufruflimit.

**Bereitschaft prüfen** ruft keine Modelle auf. **Anfrage ansehen** zeigt den genauen Text und den Empfänger. **Diese Anfrage einmal senden** erlaubt einen Aufruf. **Stapel ausführen** erlaubt mehrere Anfragen mit Grenzen für Zeit, Parallelität und Aufrufe. Lokale und Cloud-API-Profile teilen sich die Tageslimits mit den Chats. CLI-Verbindungen können in einem Team nicht arbeiten, solange sich ihre eingebetteten Aktionen nicht isolieren lassen. Prüfen Sie vor einem Protokolltest den Empfänger. **Werkzeugprotokoll prüfen** verwendet Wegwerf-Eingaben und kann drei Aufrufe kosten.

Als Eigentümer können Sie **Pause** wählen, ein Mitglied oder einen Branch per **Einfrieren** anhalten, eine **Besprechung einberufen**, **Zur Überarbeitung zurückgeben** oder **Bericht annehmen**. Eine Frage oder ein Vorschlag lässt eingereichte Arbeit unberührt. Eine Vorgabe öffnet betroffene Aufgaben erneut. **Mandat ändern** bearbeitet die Regeln eines laufenden Teams. Vergleichen Sie Kandidaten, erklären Sie Änderungen an Tests und prüfen Sie die gewählte Version. Halten Sie bestätigte Fehler fest, damit künftige Vergleiche besser werden.

**Beobachter** zeigt Zuweisungen und den Entscheidungsverlauf. **Prognose und Nutzung** trennt Schätzungen von erfasster Nutzung; eine Prognose erhöht nie das Limit. **Eingang** sammelt, was Ihre Aufmerksamkeit braucht. Wenn Sie den Bericht annehmen, bleibt Ihr Projekt unverändert. Jede Übertragung von Dateien bestätigen Sie getrennt.

## Teamaufzeichnungen und Simulation

Mit der Abnahme entsteht ein lokaler Checkpoint. Große Checkpoints können aus mehreren Teilen bestehen. Prüfen Sie nach einem Neustart unterbrochene Versuche und wählen Sie **Steuerung übernehmen**, bevor Sie fortfahren. **Neuer Lauf** startet nach Abnahme oder Stopp von vorn; **Teamliste kopieren** startet ein separates Team mit denselben Mitgliedern.

**Teamgedächtnis** bewahrt Entscheidungen und Fähigkeiten für spätere Läufe auf. Wählen Sie unter **Checkpoints und Sicherungen**, was behalten wird. Lokale Checkpoints sind unverschlüsselt. **Verschlüsselte Sicherung herunterladen** verlangt ein Passwort mit mindestens 12 Zeichen; bewahren Sie es getrennt auf. Sicherungen aus dem Fenster und von der Seite sind austauschbar. **In ein separates Archiv importieren** öffnet eine Sicherung, ohne das aktive Team zu ändern.

In der Demo führt die **Team-Simulation** im Tab **Teams** mit Platzhalter-Teilnehmern und ohne Modellaufrufe durch einen ganzen Lauf.

## Chatbibliothek

Der Tab **Bibliothek** sammelt Chats aus Tablerond, Codex, Claude Code, Gemini CLI, Gemini Apps (ein Takeout-Export) und Antigravity. Tablerond liest die Quellen nur.

**Quelle verbinden** zeigt zuerst eine Vorschau. Nichts wird hinzugefügt, bis Sie Projekte auswählen und bestätigen. Wählen Sie für jede Quelle, wie sie aufbewahrt wird: **Nur Index (Quelle bei Bedarf lesen)**, **Kopie (fester Stand)** oder **Spiegel (aktualisiert, mit Versionen)**. **Trennen** fragt zuerst nach; **Erneut verbinden** stellt die Verbindung wieder her.

Stöbern Sie **Nach Projekt** oder **Nach Quelle**. Legen Sie mit **Neuer Ordner…** Ordner an und nutzen Sie **Verschieben nach…**, **Anheften**, **Archivieren** oder **In den Papierkorb**. Der Papierkorb bietet **Wiederherstellen**, **Alle wiederherstellen** und **Papierkorb leeren…**. **Details** zeigt Projekt, Quelle, Daten, **Versionen** und **Verwandte Chats**. **Projektvorschläge** und **Vorgeschlagene Links zur Prüfung** warten auf Ihre Entscheidung.

**Bibliothek durchsuchen** findet mit **Exakt** Wörter. **Bedeutung** findet verwandte Gespräche auch dann, wenn die Wörter abweichen; dafür ist das lokale Modell nötig (siehe Optionale Komponenten). **Beides** kombiniert beides. **Suchindex aktualisieren** baut den Index neu auf.

**Exportieren…** speichert einen Chat, Ordner, ein Projekt, eine Quelle, Suchergebnisse oder die ganze Bibliothek als **Webseite (HTML)**, **Markdown**, **JSON** oder **Portables Archiv**. Mit **Für** bestimmen Sie den Umfang: **Mich selbst (alles)**, **Weitergabe (nur sichtbarer Text)** oder **Übergabe (Text, Entscheidungen, nächster Schritt)**. Ein portables Archiv kann ein Passwort haben. **Archiv wiederherstellen…** prüft das Archiv zuerst und stellt es dann in neuen oder vorhandenen Projekten wieder her. Bei geänderten Kopien wählen Sie **Meine behalten**, **Beide behalten** oder **Als neue Version hinzufügen**. **Diese Wiederherstellung rückgängig machen** nimmt sie zurück.

**In Tablerond fortsetzen…** macht aus ausgewählten Chats einen neuen, pausierten Chat mit Ihrer nächsten Frage. Die alten Nachrichten sind als Verlauf gekennzeichnet, und nichts wird gesendet, bis Sie schreiben. **Öffnen in…** bietet das Original, einen Zweig oder ein neues Gespräch mit Kontext in Codex, Claude Code, Antigravity, Gemini CLI oder Gemini Apps an, je nachdem, was der Client unterstützt. Standardmäßig öffnet sich ein ungesendeter Entwurf mit dem Kontext zum Einfügen; **Als erste Anfrage senden…** braucht Ihre Zustimmung.

## Optionale Komponenten

Manche Funktionen brauchen zusätzliche Software. Tablerond lädt sie selbst herunter, wenn Sie in **Einstellungen → Optionale Komponenten** auf **Installieren** klicken oder dort, wo eine Funktion sie anbietet:

- passwortgeschützte Archive (etwa 4 MB);
- Suche nach Bedeutung, nur auf Ihrem Computer (etwa 500 MB);
- das Desktop-Fenster (Qt), wenn Sie aus dem Quellcode starten (etwa 80 MB); die heruntergeladenen Versionen enthalten es bereits.

Die Dateien kommen nur aus festgelegten Quellen und werden vor der Nutzung geprüft. Ein abgebrochener Download wird dort fortgesetzt, wo er stehen blieb, und Sie können ihn stoppen. **Aus einem Ordner installieren…** funktioniert ohne Internet: `python run.py --components` zeigt, welche Dateien zu kopieren sind. **Vorherige Version** kehrt zur früheren Version zurück, **Entfernen** löscht die Komponente.

## Wo Ihre Daten liegen

Chats liegen in `.tablerond/` im Projekt. Schließen Sie diesen Ordner von Git aus. Das Löschen eines Chats verschiebt seinen Ordner dort nach `.trash`. Entwürfe, Schlüssel, Einstellungen und Teams liegen im Datenordner der Anwendung; **Über Tablerond** zeigt, wo er ist. Halten Sie diesen Ordner privat.

Wenn Sie ein Projekt aus der Liste entfernen, werden seine Chats angehalten, die Dateien bleiben erhalten. Kann Tablerond den gespeicherten Chat lokal nicht verifizieren, können Sie den Verlauf trotzdem lesen. CLI-Teilnehmer starten neue Sitzungen, und die Websuche ist aus.

Beenden Sie Tablerond, bevor Sie eine portable Kopie auf einen anderen Computer bringen. Gespeicherte Schlüssel müssen Sie eventuell neu eingeben. Projektordner und Modelle werden getrennt übertragen.

## Wenn etwas schiefgeht

- **Keine Antwort** — prüfen Sie, ob eine Anfrage wartet, ob pausiert wurde, ob eine Anmeldung fehlt oder ein Limit erreicht ist.
- **CLI nicht gefunden** — klicken Sie auf **Erneut suchen** oder wählen Sie das Programm mit **Durchsuchen…** aus.
- **Schlüssel nicht verfügbar** — entsperren Sie den Schlüsselspeicher des Systems und suchen Sie erneut. Geben Sie den Schlüssel bei Bedarf noch einmal ein.
- **HTTP 401 oder 403** — prüfen Sie Anbieter, Region und Zugangsdaten.
- **HTTP 429** — prüfen Sie die Raten- und Ausgabelimits Ihres Anbieters, bevor Sie es erneut versuchen.
- **Das Fenster startet nicht** — die heruntergeladene Version öffnet stattdessen die Browserversion. Installieren Sie beim Start aus dem Quellcode das Desktop-Fenster unter **Optionale Komponenten** oder nutzen Sie `--browser`.
- **Seite gesperrt** — öffnen Sie Tablerond erneut über sein Startprogramm. Geben Sie den privaten Startlink nicht weiter.
