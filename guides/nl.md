# Tablerond-handleiding

## Je eerste discussie

1. Kies **Project toevoegen** en selecteer een map die de deelnemers mogen lezen. Voor een eerste poging is een lege map prima.
2. Kies **Nieuwe chat** (Ctrl+N) en stel een vraag. Probeer bijvoorbeeld: “Stel twee manieren voor om mijn notities te ordenen. Noem van elk één voordeel.”
3. Selecteer de deelnemers. **Vraag iedereen** werkt ook met één model. Kies voor een discussie minstens twee plaatsen.
4. Controleer de ontvangers en druk op **Starten**. Je kunt op elk moment pauzeren, context toevoegen of stoppen.

Begin met `python run.py --demo --open` om gesimuleerde antwoorden te proberen zonder je tegoed te gebruiken. Bestandsbewerkingen en het openen van bijgevoegde webpagina’s zijn ook in de demo echt.

Tablerond bewaart elke chat in `.tablerond/` binnen het project. Zet die map in je `.gitignore`.

## Het venster

Het linkerpaneel heeft drie tabbladen: **Chats**, **Bibliotheek** en **Teams**. **Instellingen** vind je eronder en rechtsboven. Is het paneel smal, dan tonen de tabbladen alleen pictogrammen; houd de aanwijzer erboven om de naam te zien. In het midden staan de geopende documenten op tabbladen: chats, bibliotheekgesprekken, teams en deze handleiding. Het paneel **Details** rechts heeft voor de geopende chat twee tabbladen: **Deelnemers** en **Chat** met modus, budget en hulpmiddelen. Sleep de randen tussen de panelen om ze groter of kleiner te maken, of verberg en toon een paneel via **Beeld**.

- Het zoekveld bovenaan (Ctrl+K) doorzoekt de chats van je projecten, of alle gekoppelde bronnen als het tabblad **Bibliotheek** open is.
- **Beeld → Gesplitste weergave** (Ctrl+\\) toont twee documenten naast elkaar. Klik met de rechtermuisknop op een tabblad om het **Naar de andere kant verplaatsen**, **In een nieuw venster openen** of **Andere tabbladen sluiten** te kiezen. Ctrl+W sluit het huidige tabblad.
- Onder **Beeld** staan ook **Inzoomen**, **Uitzoomen** en **Ware grootte** (Ctrl+0), **Thema** en **Indeling herstellen**.
- Het menu **Hulp** opent deze **Handleiding** (F1) en **Over Tablerond**, waar je de gegevensmap ziet.

**Instellingen** (het tandwiel rechtsboven) toont de meestgebruikte instellingen eerst en bewaart elke wijziging meteen. Onder **Algemeen** stel je de **Taal** (die verandert na een herstart), het **Thema** en **Meldingen** in. Meldingen staan standaard uit. **Zonder berichttekst** meldt alleen dat een chat is gestopt of op je wacht; **Met berichttekst** toont ook het antwoord.

Is er bij het sluiten van het venster nog werk bezig, dan vraagt Tablerond of het **Op de achtergrond doorgaan** moet (in het systeemvak) of **Stoppen en afsluiten**. Open het weer via het pictogram in het systeemvak.

Dezelfde app draait ook als pagina in je browser. Kies **Bestand → De browserversie openen** of start Tablerond met `--browser`. Op de pagina is het linkerpaneel een zijbalk en opent het paneel **Details** met de knop daarvoor. Een gedownloade versie opent de pagina zelf als het venster niet kan starten.

## Een model koppelen

Een CLI is een programma dat op je computer is geïnstalleerd. Met een API kan Tablerond rechtstreeks contact maken met een model. Je kunt beide in één chat combineren.

- Tablerond zoekt naar Claude Code, Codex CLI en andere bekende CLI’s. Open **Instellingen → Deelnemers** om ze te zien. Druk op **Aanmelden** als een CLI dat vraagt; de code van de aanmeldpagina voer je in het veld in dat Tablerond toont. **Testen** controleert of de CLI antwoordt.
- Is een CLI niet gevonden, druk dan op **Opnieuw zoeken**, of kies het programma met **Bladeren…** naast **CLI-pad**. **Automatisch zoeken** maakt die keuze ongedaan. Het pad geldt voor elke plaats, elk sjabloon en elke chat die deze CLI gebruikt.
- Kies bij **Model** een model of voer de ID in. Sommige CLI’s bieden ook **Denkinspanning**. Extra plaatsen kunnen andere modellen gebruiken.
- **CLI toevoegen** koppelt een ander opdrachtregelprogramma dat de prompt van de standaardinvoer leest. **Gemini-voorinstelling** vult de Gemini CLI in.
- Kies voor een API **API toevoegen**. Selecteer de dienst en regio waar je sleutel is uitgegeven. Voer de exacte model-ID in en controleer de bestemming. Plak de sleutel alleen in het veld **API-sleutel**. **Instellingen → API-aanbieders** toont je profielen.
- Start voor Ollama of LM Studio een vertrouwde lokale server en kies die bij **API toevoegen**. Controleer dat de server geen gegevens doorstuurt naar de cloud.

**Sleutel op deze computer onthouden** gebruikt de beveiliging van je besturingssysteem. Gebruik dit alleen met een vertrouwd gebruikersaccount. Anders blijft de sleutel alleen bewaard tot Tablerond stopt. **Sleutel wissen** verwijdert ook de opgeslagen sleutel.

Het opslaan van een profiel verstuurt geen verzoek. **Testen** kan geld kosten. Een abonnement op een chat-app bevat mogelijk geen API-toegang.

**Instellingen → CLI-updates** vergelijkt geïnstalleerde CLI’s met hun openbare releases. **Alles controleren** leest alleen openbare versie-informatie. Je kunt een controle **Bij het opstarten en elke 24 uur** inschakelen. Tablerond installeert nooit updates; dat blijft aan jou.

## Kiezen wat je deelt

Kies **Projecttoegang** voor een API-deelnemer. Controleer de map en het model. Je keuzes gelden voor dit profiel in dit project.

- **Bij elk verzoek** laat je de exacte prompt lezen vóór elke verzending. Weigeren verstuurt niets.
- **Eenmaal per chat** is de standaard. Bevestig opnieuw na stoppen, afsplitsen of herstarten.
- **Vrije discussie** laat het gekozen profiel antwoorden zonder elke keer te vragen. De uitgavenlimieten blijven gelden.

Standaard wordt alleen de chattekst gedeeld. Schakel bestanden en webpagina’s of Git-wijzigingen apart in onder **Ook delen**. Antwoorden en geciteerde tekst kunnen informatie uit een bestand bevatten, ook als het bestand zelf is uitgesloten. Een wijziging van de toegang haalt reeds verzonden gegevens niet terug.

Wacht een verzoek op jou, dan toont de chat **Wacht op controle**. Open **Verzoek controleren** om de tekst te lezen en kies dan **Eenmalig verzenden** of **Weigeren**.

## Een discussie voeren

**Nieuwe chat** vraagt om het **Project**, het **Onderwerp** en de deelnemers. Een **Sjabloon** vult een veelvoorkomende taak in, zoals een codereview. Met **Rollen en plaatsen** geef je een deelnemer een rol, voeg je een tweede plaats van hetzelfde model toe of verwijder je er een. **Meer opties · taal, tempo en budget** bevat:

- **Modus**: **Discussie** laat deelnemers op elkaar antwoorden; **Blinde ronde** verzamelt eerst losse meningen en start dan het debat; **Vraag iedereen** houdt de antwoorden onafhankelijk.
- **Taal van de discussie**, die kan afwijken van de taal van de interface.
- **Zoeken op internet** voor CLI’s die dat ondersteunen, en **Korte antwoorden** van hooguit 150 woorden.
- **Automatisch pauzeren na** een aantal antwoorden achter elkaar, en een **Budget** voor de hele chat.

Terwijl de chat loopt, schrijf je in het vak eronder en verstuur je met Ctrl+Enter. Schrijf `@Codex` (of een andere naam) om één deelnemer te vragen. **Pauzeren** laat lopende antwoorden afmaken, **Doorgaan** hervat en **Stoppen** onderbreekt de discussie en bewaart de geschiedenis. **Nu antwoorden** op de kaart van een deelnemer vraagt die deelnemer als volgende te antwoorden.

Elk bericht heeft eigen acties: **Citeren**, **Vastzetten**, **Opnieuw antwoorden**, **Vanaf hier afsplitsen** en **Kopiëren**. **Vastgezet** en **Besluiten** bovenaan verzamelen het belangrijkste. **Samenvatting** vraagt een deelnemer besluiten en vervolgstappen te verzamelen. **Uitspraak** vraagt een **Scheidsrechter** elk betwist punt te beslissen. Controleer wie het gesprek ontvangt.

Wijzigingen aan de deelnemers in het paneel **Details** gelden vanaf het volgende antwoord. Het tabblad **Chat** daar wijzigt ook de modus en het tempo van een lopende chat, toont de **Map met materiaal** en heeft **Naam wijzigen** en **Chat verwijderen**. Een verwijderde chat gaat naar `.trash` in het project en kan daar worden hersteld.

## Materiaal delen

Met de paperclip naast het berichtvak kun je **Bestanden bijvoegen**, **Projectbestand bijvoegen** of **Webpagina bijvoegen**. Bij het maken van een chat voegt **Git-wijzigingen bespreken…** de niet-vastgelegde wijzigingen toe, of het verschil tussen een commit of branch en een andere branch. Controleer je selectie vóór het verzenden. Zet geen wachtwoorden en privésleutels in berichten en bijlagen.

Directe API-deelnemers hebben geen toegang tot de projectmap of afbeeldingen. Zij krijgen de toegestane tekst, inclusief maximaal de laatste 60.000 tekens van de discussie en het materiaal. Een CLI mag projectbestanden lezen. Gebruik alleen vertrouwde opdrachten.

Je niet-verzonden tekst blijft per chat bewaard als concept.

## Kosten beheersen

Begin met een lage daglimiet voor aanroepen. Een profiel deelt zijn tegoed over plaatsen en chats. Testaanroepen, samenvattingen en uitspraken tellen ook mee.

Open **Naam, limieten en prijzen** om **Aanroepen per dag**, **Max. uitvoertokens** en beide prijzen per miljoen tokens in te stellen. Een token is een klein stukje tekst. Een **Daglimiet in USD** vereist deze prijzen. Onder **Meer opties · taal, tempo en budget** begrenst het **Budget** de hele chat. Het paneel **Details** toont de aanroepen van vandaag, de schatting van vandaag en de grootte van het laatste verzoek, en voor sommige CLI’s de resterende abonnementslimieten.

Bedragen in dollars zijn schattingen. Voor het verzenden reserveert Tablerond ruimte voor het volledige antwoord. Is het verbruik onbekend, dan blijft de schatting staan. Een verzoek stoppen voorkomt niet altijd kosten. Stel ook bij de aanbieder een limiet in.

## Plannen, taken en export

Na een **Samenvatting** toont **Taken** op het tabblad **Chat** de afgesproken stappen. **PLAN.md opslaan** schrijft ze in het project; Tablerond vraagt het eerst voordat het een bestaand bestand overschrijft. **GitHub-issues aanmaken** gebruikt de GitHub CLI (`gh`) en vraagt eerst voordat er iets wordt aangemaakt.

**Exporteren** op het tabblad **Chat** slaat de chat op als **Gespreksverslag (.md)**, **Pagina (.html)** of **Gegevens (.json)**, en de laatste samenvatting of uitspraak apart. Controleer de geëxporteerde tekst voordat je die deelt.

## Voorgestelde wijzigingen controleren

De werkmodus staat standaard uit. Zet hem aan onder **Instellingen → Werkmodus**. Claude Code en Codex CLI kunnen dan rechtstreeks een aparte Git-branch bewerken: kies **Uitvoeren**, selecteer de **Uitvoerder** en voeg **Instructies (optioneel)** toe. Geschikte API-profielen kunnen Tablerond-hulpmiddelen aanvragen in een aparte kopie met of zonder Git.

Terwijl de uitvoerder werkt en daarna toont **Wijzigingen** op het tabblad **Chat** de branch. **Wijzigingen controleren** toont de volledige vergelijking. **Volledige vergelijking downloaden** slaat die op.

- **Branch bewaren** slaat een commit op in de aparte branch.
- **Toepassen op werkmap** brengt de wijzigingen zonder commit naar je werkmap.
- **Weggooien** gooit de aparte wijzigingen weg.

Open **Werkkopieën** in een chat of op de kaart van een teamlid. Geef relatieve paden van bestaande en nieuwe UTF-8-bestanden op. Kies beschrijfbare paden en hulpmiddelen apart. Git gebruikt de laatste commit en laat lokale bewerkingen weg. Controleer de ontvanger, het verzoek en de voorgestelde bewerking. Controles gebruiken vaste tekst of JSON-regels. Een build maakt een ZIP van de bronnen. Bekijk elke pagina van de vergelijking voordat je toepast of exporteert.

Meldt Git een probleem, bekijk dan de werkkopie voordat je het opnieuw probeert.

## Teams

Open **Teams → Nieuw team**. Kies een **Architect**, beschrijf het **Doel** en som de **Acceptatiecriteria · één per regel** op. Voeg medewerkers met opdrachten toe, of controleurs voor een **Onafhankelijke controle**. Een team kan starten **Uit een discussie**: selecteer UTF-8-bestanden, besluiten en tekstbijlagen uit één opgeslagen chat en controleer het gekopieerde materiaal.

Kies bij **Bezettingsbeleid** tussen **Eigenaar keurt bezetting goed** en **Architect mag aanwerven**. Begin met een begeleide run. Som onder **Geavanceerde rechten, limieten en controle** de toegestane paden en schrijvers op, bijvoorbeeld S1. Stel rechten voor bewerkingen, tests en ZIP-builds apart in. Geef parallelle taken aparte kopieën. Stel een gedeelde aanroeplimiet in.

**Gereedheid controleren** doet geen modelaanroepen. **Voorbeeld van verzoek** toont de exacte prompt en de ontvanger. **Dit verzoek eenmaal verzenden** staat één aanroep toe. **Een batch uitvoeren** staat meerdere verzoeken toe met grenzen voor tijd, parallelle uitvoering en aanroepen. Lokale en cloud-API-profielen delen de daglimieten met chats. CLI-koppelingen kunnen niet in een team werken zolang hun ingebouwde acties niet kunnen worden geïsoleerd. Controleer vóór een protocoltest de ontvanger. **Hulpmiddelenprotocol controleren** gebruikt wegwerpinvoer en kan drie aanroepen kosten.

Als eigenaar kun je **Pauzeren**, een lid of een branch **Bevriezen**, **Een vergadering beleggen**, **Terug voor herziening** sturen of **Verslag accepteren**. Een vraag of suggestie laat ingeleverd werk staan. Een richtlijn heropent de betrokken taken. **Mandaat wijzigen** past het beleid van een lopend team aan. Vergelijk kandidaten, leg wijzigingen in tests uit en controleer de gekozen versie. Leg bevestigde fouten vast om toekomstige vergelijkingen te verbeteren.

**Waarnemer** toont de opdrachten en de besluitgeschiedenis. **Prognose en gebruik** scheidt schattingen van vastgelegd gebruik; een prognose verhoogt nooit de limiet. **Postvak** verzamelt wat je aandacht nodig heeft. Als je het verslag accepteert, blijft je project ongewijzigd. Bevestig een overdracht van bestanden apart.

## Teamgegevens en simulatie

Acceptatie maakt een lokaal checkpoint. Grote checkpoints kunnen uit meerdere delen bestaan. Bekijk na een herstart onderbroken pogingen en kies **Beheer overnemen** voordat je hervat. **Nieuwe run** begint opnieuw na acceptatie of stoppen; **Bezetting kopiëren** start een apart team met dezelfde leden.

**Teamgeheugen** bewaart besluiten en vaardigheden voor latere runs. Kies bij **Checkpoints en back-ups** wat je bewaart. Lokale checkpoints zijn niet versleuteld. **Versleutelde back-up downloaden** vraagt om een wachtwoord van minstens 12 tekens; bewaar het apart. Back-ups uit het venster en van de pagina zijn uitwisselbaar. **Importeren in een apart archief** opent een back-up zonder het actieve team te wijzigen.

In de demo loopt de **Teamsimulatie** op het tabblad **Teams** met stand-in-deelnemers en zonder modelaanroepen door een hele run.

## Chatbibliotheek

Het tabblad **Bibliotheek** verzamelt chats uit Tablerond, Codex, Claude Code, Gemini CLI, Gemini Apps (een Takeout-export) en Antigravity. Tablerond leest de bronnen alleen.

**Bron koppelen** toont eerst een voorbeeld. Er wordt niets toegevoegd totdat je projecten selecteert en bevestigt. Kies per bron hoe die wordt bewaard: **Alleen index (bron op aanvraag lezen)**, **Kopie (vaste momentopname)** of **Spiegel (ververst, met versies)**. **Ontkoppelen** vraagt eerst om bevestiging; **Opnieuw koppelen** herstelt de koppeling.

Blader **Per project** of **Per bron**. Maak met **Nieuwe map…** een map en gebruik **Verplaatsen naar…**, **Vastzetten**, **Archiveren** of **Naar prullenbak verplaatsen**. De prullenbak heeft **Herstellen**, **Alles herstellen** en **Prullenbak legen…**. **Details** toont het project, de bron, de data, **Versies** en **Gerelateerde chats**. **Projectsuggesties** en **Voorgestelde koppelingen om te controleren** wachten op jouw beslissing.

**De bibliotheek doorzoeken** vindt met **Exact** woorden. **Betekenis** vindt verwante gesprekken, ook als de woorden verschillen; daarvoor is het lokale model nodig (zie Optionele onderdelen). **Beide** combineert ze. **Zoekindex bijwerken** bouwt de index opnieuw op.

**Exporteren…** slaat een chat, map, project, bron, zoekresultaten of de hele bibliotheek op als **Webpagina (HTML)**, **Markdown**, **JSON** of **Draagbaar archief**. Met **Voor** kies je hoeveel er wordt opgenomen: **Mezelf (alles)**, **Delen (alleen zichtbare tekst)** of **Overdracht (tekst, besluiten, volgende stap)**. Een draagbaar archief kan een wachtwoord hebben. **Een archief herstellen…** controleert eerst het archief en herstelt het dan in nieuwe of bestaande projecten. Kies voor gewijzigde kopieën **Mijn versie houden**, **Beide houden** of **Als nieuwe versie toevoegen**. **Dit herstel ongedaan maken** draait het terug.

**Voortzetten in Tablerond…** maakt van geselecteerde chats een nieuwe, gepauzeerde chat met je volgende vraag. De oude berichten zijn gemarkeerd als geschiedenis en er wordt niets verzonden tot je schrijft. **Openen in…** biedt het origineel, een branch of een nieuw gesprek met context in Codex, Claude Code, Antigravity, Gemini CLI of Gemini Apps, afhankelijk van wat de client ondersteunt. Standaard opent een niet-verzonden concept met de context klaar om te plakken; **Verzenden als eerste verzoek…** vereist je goedkeuring.

## Optionele onderdelen

Sommige functies hebben extra software nodig. Tablerond downloadt die zelf wanneer je **Installeren** kiest in **Instellingen → Optionele onderdelen** of waar een functie erom vraagt:

- met wachtwoord beveiligde archieven (ongeveer 4 MB);
- zoeken op betekenis, alleen op je computer (ongeveer 500 MB);
- het bureaubladvenster (Qt) als je vanuit de broncode draait (ongeveer 80 MB); de gedownloade versies bevatten het al.

Bestanden komen alleen uit vastgelegde bronnen en worden gecontroleerd vóór gebruik. Een onderbroken download gaat verder waar hij stopte, en je kunt hem stoppen. **Installeren vanuit een map…** werkt zonder internet: `python run.py --components` toont welke bestanden je moet kopiëren. **Vorige versie** keert terug naar de eerdere versie en **Verwijderen** verwijdert het onderdeel.

## Waar je gegevens staan

Chats staan in `.tablerond/` binnen het project. Sluit die map uit van Git. Een chat verwijderen verplaatst zijn map daar naar `.trash`. Concepten, sleutels, instellingen en teams staan in de gegevensmap van de toepassing; **Over Tablerond** toont waar die is. Houd die map privé.

Een project uit de lijst verwijderen stopt zijn chats en laat de bestanden staan. Kan Tablerond de opgeslagen chat lokaal niet verifiëren, dan kun je de geschiedenis nog steeds lezen. CLI-deelnemers starten nieuwe sessies en zoeken op internet staat uit.

Sluit Tablerond af voordat je een draagbare kopie naar een andere computer verplaatst. Opgeslagen sleutels moet je mogelijk opnieuw invoeren. Projectmappen en modellen verhuizen apart.

## Als er iets misgaat

- **Geen antwoord** — controleer of er een verzoek wacht, of er is gepauzeerd, of aanmelden nodig is of een limiet is bereikt.
- **CLI niet gevonden** — druk op **Opnieuw zoeken** of kies het programma met **Bladeren…**.
- **Sleutel niet beschikbaar** — ontgrendel de sleutelopslag van het systeem en zoek opnieuw. Voer de sleutel zo nodig opnieuw in.
- **HTTP 401 of 403** — controleer de aanbieder, de regio en de inloggegevens.
- **HTTP 429** — controleer de snelheids- en uitgavenlimieten van je aanbieder voordat je het opnieuw probeert.
- **Het venster start niet** — de gedownloade versie opent in plaats daarvan de browserversie. Installeer vanuit de broncode het bureaubladvenster onder **Optionele onderdelen** of gebruik `--browser`.
- **Pagina vergrendeld** — open Tablerond opnieuw via zijn starter. Houd de privé-startlink voor jezelf.
