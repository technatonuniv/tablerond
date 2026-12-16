# Guida all’uso di Tablerond

## La tua prima discussione

1. Scegli **Aggiungi progetto**. Seleziona una cartella in cui Tablerond possa salvare la discussione. Per la prima prova usa una cartella vuota.
2. Seleziona **Nuova chat** e scrivi una domanda. Prova con «Suggerisci due modi per organizzare i miei appunti. Indica un vantaggio per ciascuno».
3. Seleziona i partecipanti. **Chiedi a tutti** funziona anche con un solo modello. Per una discussione scegli almeno due posti.
4. Controlla i destinatari e premi **Avvia**. Puoi fare una pausa, aggiungere contesto o interrompere la discussione in qualsiasi momento.

Esegui `python run.py --demo --open` per provare le risposte simulate senza consumare la quota dei modelli. Anche nella demo le operazioni sui file e l’apertura delle pagine web allegate sono reali.

## Collegare un modello

Una CLI è un programma installato sul computer. Un’API permette a Tablerond di contattare direttamente un modello. Puoi usare entrambe nella stessa chat.

- Per Claude Code o Codex CLI, apri le impostazioni del partecipante e accedi se necessario.
- Per usare un’API, scegli **Aggiungi API**. Seleziona il servizio e la regione che hanno emesso la chiave. Inserisci l’ID esatto del modello e verifica la destinazione. Incolla la chiave solo nel campo dedicato.
- Per Ollama o LM Studio, avvia un server locale affidabile e inserisci l’ID del modello locale. Verifica che il server non inoltri dati al cloud.

**Ricorda la chiave su questo computer** usa la protezione del sistema operativo. Attiva questa opzione solo con un account utente affidabile. Altrimenti la chiave resta disponibile fino all’arresto del server. **Cancella chiave** elimina anche la chiave salvata. Chiudere solo il browser lascia il server in esecuzione.

Salvare un profilo non invia richieste. **Prova** può comportare costi. L’abbonamento a un’app di chat potrebbe non includere l’accesso all’API.

Tablerond cerca automaticamente le CLI installate. Se ne manca una, seleziona la cartella accanto al partecipante e scegli il programma o incolla il percorso completo. Per ripristinare la ricerca scegli **Cerca automaticamente**.

## Scegliere cosa condividere

Seleziona **Accesso al progetto** per un partecipante che usa un’API. Controlla la cartella e il modello. Le tue scelte valgono per questo profilo in questo progetto.

- **A ogni richiesta** permette di leggere le istruzioni esatte prima di ogni invio. Se rifiuti, non viene inviato nulla.
- **Una volta per chat** è l’opzione predefinita. Conferma di nuovo se interrompi la chat, crei una diramazione o riavvii il server.
- **Discussione libera** consente al profilo scelto di rispondere senza chiedere conferma ogni volta. I limiti di spesa restano validi.

Per impostazione predefinita viene condiviso solo il testo della chat. Puoi autorizzare separatamente i file e le pagine web o le modifiche Git. Le risposte e le citazioni possono contenere informazioni tratte da un file anche se lo escludi. Cambiare i permessi non permette di ritirare i dati già inviati.

## Guidare la conversazione

In modalità **Discussione** i partecipanti si rispondono a vicenda. Il **Giro alla cieca** raccoglie prima pareri indipendenti e poi avvia il dibattito. Con **Chiedi a tutti** le risposte restano indipendenti.

Usa **Ruoli e posti** per assegnare un ruolo o aggiungere un secondo posto. Scrivi `@Codex` per rivolgerti a un solo partecipante. **Pausa** lascia terminare le risposte in corso. **Interrompi** ferma la discussione e ne conserva la cronologia.

Chiedi un **Riepilogo** per raccogliere le decisioni e i prossimi passi. Un **Arbitro** può esaminare un disaccordo. Controlla chi riceverà la conversazione.

## Condividere materiali

Allega un file di testo, scegli un file del progetto, aggiungi una pagina web o seleziona le modifiche Git. Controlla la selezione prima dell’invio. Evita di inserire password e chiavi private nei messaggi e negli allegati.

I partecipanti collegati direttamente tramite API non hanno accesso alla cartella del progetto o alle immagini. Ricevono il testo autorizzato, che può includere fino agli ultimi 60 000 caratteri della discussione e dei materiali. Una CLI può leggere i file del progetto. Usa solo comandi affidabili.

## Controllare i costi

Inizia con un limite giornaliero basso di chiamate. Tutti i posti e le chat di un profilo condividono la stessa quota. Contano anche le prove, i riepiloghi e i verdetti.

Apri **Nome, limiti e prezzi** per impostare la lunghezza delle risposte ed entrambi i prezzi per milione di token. Un token è un piccolo frammento di testo. In **Altre opzioni** puoi impostare un limite per l’intera chat.

Gli importi in dollari sono stime. Prima dell’invio Tablerond riserva l’importo necessario per la risposta completa. Se il consumo è sconosciuto, la stima rimane valida. Interrompere una richiesta potrebbe non evitare l’addebito. Imposta un limite anche presso il fornitore.

## Esaminare le modifiche proposte

La modalità di lavoro è disattivata per impostazione predefinita. Claude Code e Codex CLI possono modificare direttamente un ramo Git separato. I profili API compatibili possono richiedere gli strumenti di Tablerond in una copia separata, con o senza Git.

Apri **Working copies** nella chat o nella scheda di un membro del gruppo. Indica i percorsi relativi dei file UTF-8 esistenti e nuovi. Scegli separatamente i permessi di scrittura e gli strumenti. Git parte dall’ultimo commit ed esclude le modifiche locali. Verifica il destinatario, la richiesta e l’operazione proposta. I controlli usano regole per testo o JSON. La compilazione crea uno ZIP dei sorgenti. Leggi tutte le pagine del confronto prima di applicare o esportare.

- **Conserva ramo** salva un commit sul ramo separato.
- **Applica alla cartella di lavoro** incorpora le modifiche senza creare un commit.
- **Scarta** elimina le modifiche della copia separata.

Se Git segnala un problema, controlla la copia di lavoro prima di riprovare.

## Gruppi, revisione e backup

Apri **Teams → New team**. Scegli un architetto, descrivi l’obiettivo e inserisci un criterio di accettazione per riga. Aggiungi i revisori e imposta un limite di chiamate condiviso. Esamina una richiesta o autorizza una serie limitata. Le modifiche ripetute richiedono un’autorizzazione separata. Controlla i consumi in **Forecast and usage**. La previsione non modifica il limite.

Scegli chi può aggiungere membri e delegare il lavoro. Nelle impostazioni avanzate indica i percorsi consentiti e le postazioni con diritto di scrittura, per esempio S1. Configura separatamente modifiche, test e creazione di ZIP. Usa copie diverse per le attività parallele. Verifica il destinatario prima di provare il protocollo. Ogni passaggio può consumare una chiamata API.

Domande e suggerimenti lasciano invariato il lavoro consegnato. Una direttiva riapre le attività interessate. Puoi sospendere un membro o il suo gruppo. Confronta le proposte, motiva le modifiche ai test e verifica la versione scelta. L’accettazione crea un punto di controllo locale, anche in più parti. Registra i difetti confermati per i confronti futuri.

Invia l’istantanea per la revisione. Accettare il rapporto lascia il progetto invariato. Conferma il trasferimento separatamente. Dopo il riavvio controlla i tentativi interrotti. In **Checkpoints and backups** scegli cosa conservare. I punti di controllo locali restano in chiaro. Conserva a parte la password del backup cifrato. I dati importati restano in un archivio inattivo.

Nel pannello dei partecipanti puoi cercare aggiornamenti della CLI a mano o ogni giorno. Tablerond legge le informazioni pubbliche sulle versioni. Decidi tu cosa installare.

## Trovare e salvare le chat

Seleziona un progetto nella barra laterale o cerca una frase. Crea una diramazione da un messaggio per esplorare un’altra direzione. Usa il pannello dei partecipanti per esportare una conversazione. Controlla il testo esportato prima di condividerlo.

Le chat vengono salvate in `.tablerond/` all’interno del progetto. Escludi questa cartella da Git. Quando elimini una chat, la sua cartella viene spostata in `.trash`. Le bozze vengono salvate nella cartella dei dati dell’applicazione.

Se rimuovi un progetto dall’elenco, le chat si fermano e i file restano sul disco. Se Tablerond non riesce a verificare la chat salvata su questo dispositivo, puoi comunque leggerne la cronologia. I partecipanti CLI avviano nuove sessioni e la ricerca sul web viene disattivata.

Apri **Libreria** nella barra laterale per raccogliere in un unico posto le chat di Tablerond, Codex, Claude Code, Gemini e Antigravity. Collegare una fonte e la sua anteprima non cambiano nulla; scegli tu cosa aggiungere. Lì puoi cercare, esportare, ripristinare un archivio e continuare una chat qui o in un altro client. Nulla viene inviato senza la tua approvazione.

## Risolvere i problemi

- **Nessuna risposta** — verifica se ci sono richieste in sospeso, pause, accessi da effettuare o limiti raggiunti.
- **Chiave non disponibile** — sblocca il portachiavi di sistema e premi **Cerca di nuovo**. Se necessario, inserisci di nuovo la chiave.
- **HTTP 401 o 403** — controlla il fornitore, la regione e le credenziali.
- **HTTP 429** — controlla i limiti di frequenza e di spesa del fornitore prima di riprovare.
- **Pagina bloccata** — riapri Tablerond dal programma di avvio. Non condividere il link privato di avvio.
