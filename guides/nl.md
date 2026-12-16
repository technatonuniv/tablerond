# Handleiding voor Tablerond

## Je eerste discussie

1. Kies **Project toevoegen**. Kies een map waarin Tablerond de discussie kan opslaan. Gebruik voor de eerste keer een lege map.
2. Kies **Nieuwe chat** en stel een vraag. Probeer bijvoorbeeld “Geef twee manieren om mijn notities te ordenen en noem van elke manier één voordeel.”
3. Kies de deelnemers. **Vraag iedereen** werkt met één model. Kies voor een discussie minstens twee plaatsen.
4. Controleer de ontvangers en klik op **Starten**. Je kunt altijd pauzeren, informatie toevoegen of stoppen.

Start met `python run.py --demo --open` om gesimuleerde antwoorden uit te proberen zonder modeltegoed te gebruiken. Ook in de demo worden bestandsbewerkingen echt uitgevoerd en bijgevoegde webpagina’s echt opgehaald.

## Een model verbinden

Een CLI is een programma op je computer. Met een API kan Tablerond rechtstreeks contact maken met een model. Je kunt beide in dezelfde chat gebruiken.

- Open voor Claude Code of Codex CLI de instellingen van de deelnemer en meld je zo nodig aan.
- Kies voor een API **API toevoegen**. Selecteer de dienst en regio waar je de sleutel hebt gekregen. Voer de exacte model-ID in en controleer de bestemming. Plak de sleutel alleen in het sleutelveld.
- Start voor Ollama of LM Studio een vertrouwde lokale server en voer de lokale model-ID in. Controleer of de server geen gegevens doorstuurt naar de cloud.

**Sleutel op deze computer onthouden** gebruikt de beveiliging van je besturingssysteem. Gebruik dit alleen met een vertrouwd gebruikersaccount. Anders blijft de sleutel beschikbaar totdat de server stopt. **Sleutel wissen** verwijdert ook de opgeslagen sleutel. Als je alleen de browser sluit, blijft de server draaien.

Bij het opslaan van een profiel wordt geen verzoek verzonden. **Testen** kan geld kosten. Een abonnement op een chatapp geeft niet altijd toegang tot de API.

Tablerond zoekt automatisch naar geïnstalleerde CLI’s. Ontbreekt er een? Klik op de map naast de deelnemer en kies het programma of plak het volledige pad. Kies **Automatisch zoeken** om de instelling te herstellen.

## Kiezen wat je deelt

Kies **Projecttoegang** voor een API-deelnemer. Controleer de map en het model. Je keuzes gelden voor dit profiel in dit project.

- **Bij elk verzoek** kun je vóór verzending de exacte tekst lezen. Als je weigert, wordt er niets verzonden.
- **Eenmaal per chat** is de standaardinstelling. Bevestig opnieuw na stoppen, afsplitsen of opnieuw opstarten.
- Met **Vrije discussie** mag het gekozen profiel zonder verdere bevestiging antwoorden. De bestedingslimieten blijven gelden.

Standaard deel je alleen chattekst. Geef apart toestemming voor bestanden en webpagina’s of voor Git-wijzigingen. Antwoorden en citaten kunnen informatie uit een uitgesloten bestand bevatten. Door de toegang te wijzigen kun je verzonden gegevens niet terughalen.

## Het gesprek sturen

Bij **Discussie** reageren deelnemers op elkaar. In een **Blinde ronde** geeft eerst iedereen een eigen mening en begint daarna de discussie. Bij **Vraag iedereen** blijven de antwoorden onafhankelijk.

Gebruik **Rollen en plaatsen** om een rol toe te wijzen of een tweede plaats toe te voegen. Typ `@Codex` om één deelnemer aan te spreken. Met **Pauzeren** laat je lopende antwoorden afmaken. **Stoppen** onderbreekt de discussie en bewaart de geschiedenis.

Vraag een **Samenvatting** voor een overzicht van besluiten en vervolgstappen. Een **Scheidsrechter** kan een meningsverschil beoordelen. Controleer wie het gesprek ontvangt.

## Materiaal delen

Voeg een tekstbestand bij, kies een projectbestand, voeg een webpagina toe of selecteer Git-wijzigingen. Controleer je keuze vóór verzending. Houd wachtwoorden en privésleutels buiten berichten en bijlagen.

Deelnemers die rechtstreeks via een API werken, hebben geen toegang tot de projectmap of afbeeldingen. Ze ontvangen de toegestane tekst, met maximaal de laatste 60.000 tekens van de discussie en het materiaal. Een CLI kan projectbestanden lezen. Gebruik alleen vertrouwde opdrachten.

## Kosten beperken

Begin met een lage daglimiet voor aanroepen. Alle plaatsen en chats van een profiel delen hetzelfde tegoed. Tests, samenvattingen en uitspraken tellen ook mee.

Stel onder **Naam, limieten en prijzen** de lengte van het antwoord en beide prijzen per miljoen tokens in. Een token is een klein stukje tekst. Onder **Meer opties** kun je een limiet voor de hele chat instellen.

Bedragen in dollars zijn schattingen. Vóór verzending reserveert Tablerond het bedrag voor een antwoord van de maximale lengte. Als het verbruik onbekend is, blijft de schatting staan. Ook een gestopt verzoek kan kosten opleveren. Stel ook bij de aanbieder een limiet in.

## Voorgestelde wijzigingen controleren

De werkmodus staat standaard uit. Claude Code en Codex CLI kunnen rechtstreeks in een aparte Git-branch werken. Geschikte API-profielen kunnen Tablerond-hulpmiddelen aanvragen in een afzonderlijke kopie met of zonder Git.

Open **Working copies** in de chat of op de kaart van een teamlid. Geef relatieve paden op voor bestaande en nieuwe UTF-8-bestanden. Kies schrijfrechten en hulpmiddelen afzonderlijk. Git gebruikt de laatste commit zonder lokale wijzigingen. Controleer de ontvanger, de aanvraag en de voorgestelde bewerking. Controles gebruiken regels voor tekst of JSON. De build maakt een ZIP van de bronbestanden. Bekijk alle pagina’s van de vergelijking voordat je wijzigingen toepast of exporteert.

- **Branch bewaren** legt een commit vast op de aparte branch.
- **Toepassen op werkmap** neemt de wijzigingen zonder commit over in je werkmap.
- **Weggooien** verwijdert de wijzigingen uit de aparte kopie.

Meldt Git een probleem? Controleer de werkkopie voordat je het opnieuw probeert.

## Teams, beoordeling en back-ups

Open **Teams → New team**. Kies een architect, beschrijf het doel en vul één acceptatiecriterium per regel in. Voeg beoordelaars toe en stel een gezamenlijke limiet voor aanroepen in. Bekijk één aanvraag of keur een beperkte reeks goed. Herhaalde bewerkingen vereisen aparte toestemming. **Forecast and usage** toont het verbruik. De prognose verandert de limiet niet.

Bepaal wie leden mag toevoegen en werk mag delegeren. Geef in de geavanceerde instellingen de toegestane paden en de plaatsen met schrijfrechten op, bijvoorbeeld S1. Stel wijzigingen, tests en het maken van ZIP-bestanden apart in. Gebruik afzonderlijke kopieën voor parallelle taken. Controleer de ontvanger vóór de protocoltest. Elke stap kan één API-aanroep kosten.

Vragen en suggesties laten ingeleverd werk intact. Een opdracht heropent de betrokken taken. U kunt een lid of een hele groep stilzetten. Vergelijk de voorstellen, licht wijzigingen in tests toe en controleer de gekozen versie. Bij acceptatie ontstaat een lokaal herstelpunt, soms in meerdere delen. Registreer bevestigde fouten voor latere vergelijkingen.

Dien de momentopname ter beoordeling in. Het accepteren van het rapport laat het project ongemoeid. Bevestig de overdracht apart. Controleer na het opnieuw starten de onderbroken pogingen. Kies bij **Checkpoints and backups** wat je wilt bewaren. Lokale controlepunten zijn onversleuteld. Bewaar het wachtwoord van de versleutelde back-up apart. Geïmporteerde gegevens blijven in een inactief archief.

Controleer in het deelnemerspaneel handmatig op CLI-updates of schakel de dagelijkse controle in. Tablerond leest openbare versiegegevens. Je bepaalt zelf wat je installeert.

## Chats vinden en bewaren

Kies een project in de zijbalk of zoek op een woordgroep. Kies bij een bericht **Vanaf hier afsplitsen** om een andere richting te proberen. Exporteer een gesprek via het deelnemerspaneel. Controleer de geëxporteerde tekst voordat je deze deelt.

Chats staan in `.tablerond/` in het project. Sluit deze map uit van Git. Als je een chat verwijdert, verhuist de bijbehorende map naar `.trash`. Concepten staan in de gegevensmap van de toepassing.

Als je een project uit de lijst verwijdert, stoppen de chats en blijven de bestanden bewaard. Kan Tablerond de opgeslagen chat op dit apparaat niet verifiëren, dan kun je de geschiedenis nog steeds lezen. CLI-deelnemers starten nieuwe sessies en zoeken op internet staat uit.

Open **Bibliotheek** in de zijbalk om chats uit Tablerond, Codex, Claude Code, Gemini en Antigravity op één plek te verzamelen. Een bron koppelen en het voorbeeld veranderen niets; u kiest zelf wat wordt toegevoegd. Daar kunt u zoeken, exporteren, een archief herstellen en een chat hier of in een andere client voortzetten. Er wordt niets verzonden zonder uw toestemming.

## Problemen oplossen

- **Geen antwoord** – Kijk of er een verzoek op je wacht, de chat is gepauzeerd, je moet inloggen of een limiet is bereikt.
- **Sleutel niet beschikbaar** – Ontgrendel de sleutelopslag van je systeem en kies **Opnieuw zoeken**. Voer zo nodig de sleutel opnieuw in.
- **HTTP 401 of 403** – Controleer de aanbieder, regio en toegangsgegevens.
- **HTTP 429** – Controleer de limieten voor verzoeken per tijdseenheid en uitgaven bij je aanbieder voordat je het opnieuw probeert.
- **Pagina vergrendeld** – Open Tablerond opnieuw via het startprogramma. Houd de persoonlijke startlink voor jezelf.
