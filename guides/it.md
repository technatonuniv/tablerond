# Guida utente di Tablerond

## La tua prima discussione

1. Scegli **Aggiungi progetto** e seleziona una cartella che i partecipanti possono leggere. Per una prima prova, usa una cartella vuota.
2. Scegli **Nuova chat** (Ctrl+N) e scrivi una domanda. Prova con «Suggerisci due modi per organizzare i miei appunti. Indica un vantaggio per ciascuno».
3. Seleziona i partecipanti. **Chiedi a tutti** funziona anche con un solo modello. Per una discussione, scegli almeno due posti.
4. Controlla i destinatari e premi **Avvia**. In qualsiasi momento puoi mettere in pausa, aggiungere contesto o interrompere.

Avvia `python run.py --demo --open` per provare risposte simulate senza consumare la quota dei modelli. Le operazioni sui file e l’apertura delle pagine web allegate sono reali anche nella demo.

Tablerond conserva ogni chat in `.tablerond/`, dentro il progetto. Aggiungi quella cartella al tuo `.gitignore`.

## La finestra

Il pannello a sinistra ha tre schede: **Chat**, **Libreria** e **Team**. **Impostazioni** si trova sotto di esse e in alto a destra. Quando il pannello è stretto, le schede mostrano solo le icone; passa il cursore su una per vederne il nome. Al centro i documenti aperti compaiono in schede: chat, conversazioni della libreria, team e questa guida. Il pannello **Dettagli** a destra ha due schede per la chat aperta: **Partecipanti** e **Chat**, con modalità, budget e strumenti. Trascina i bordi tra i pannelli per ridimensionarli, oppure nascondi e mostra un pannello da **Visualizza**.

- Il campo di ricerca in alto (Ctrl+K) cerca nelle chat dei tuoi progetti oppure, se è aperta la scheda **Libreria**, in tutte le fonti collegate.
- **Visualizza → Vista divisa** (Ctrl+\\) mostra due documenti affiancati. Fai clic con il tasto destro su una scheda per scegliere **Sposta sull’altro lato**, **Apri in una nuova finestra** o **Chiudi le altre schede**. Ctrl+W chiude la scheda corrente.
- Il menu **Visualizza** contiene anche **Ingrandisci**, **Riduci** e **Dimensione reale** (Ctrl+0), **Tema** e **Ripristina disposizione**.
- Il menu **Aiuto** apre questa **Guida** (F1) e **Informazioni su Tablerond**, che indica la cartella dei dati.

**Impostazioni** (l’ingranaggio in alto a destra) elenca prima quelle più usate e salva ogni modifica subito. In **Generali** scegli la **Lingua** (cambia dopo il riavvio), il **Tema** e le **Notifiche**. Le notifiche sono disattivate in modo predefinito. **Senza testo dei messaggi** segnala solo che una chat si è fermata o ha bisogno di te; **Con testo dei messaggi** mostra anche la risposta.

Se alla chiusura della finestra c’è ancora del lavoro in corso, Tablerond chiede se vuoi **Continua in background** nell’area di notifica oppure **Interrompi ed esci**. Riaprilo dall’icona nell’area di notifica.

La stessa app funziona anche come pagina nel browser. Scegli **File → Apri la versione browser** oppure avvia Tablerond con `--browser`. Nella pagina il pannello a sinistra diventa una barra laterale e il pannello **Dettagli** si apre con il pulsante dei pannelli. Una versione scaricata apre la pagina da sola quando la finestra non riesce ad avviarsi.

## Collegare un modello

Una CLI è un programma installato sul tuo computer. Un’API permette a Tablerond di contattare direttamente un modello. Entrambe possono partecipare alla stessa chat.

- Tablerond cerca Claude Code, Codex CLI e altre CLI note. Apri **Impostazioni → Partecipanti** per vederle. Premi **Accedi** se una CLI lo richiede; il codice mostrato dalla pagina va inserito nel campo che Tablerond mostra. **Prova** verifica che la CLI risponda.
- Se una CLI non è stata trovata, premi **Cerca di nuovo** oppure usa **Sfoglia…** accanto a **Percorso CLI** per scegliere il programma. **Cerca automaticamente** annulla questa scelta. Il percorso vale per ogni posto, schema e chat che usa la CLI.
- Sotto **Modello** scegli un modello o inserisci il suo ID. Alcune CLI offrono anche **Impegno**. I posti aggiuntivi possono usare modelli diversi.
- **Aggiungi CLI** collega un altro programma a riga di comando che legge la richiesta dall’input standard. **Configurazione di Gemini** compila i dati della CLI di Gemini.
- Per un’API scegli **Aggiungi API**. Seleziona il servizio e la regione che hanno emesso la tua chiave. Inserisci l’ID esatto del modello e controlla la destinazione. Incolla la chiave solo nel campo **Chiave API**. **Impostazioni → Provider API** elenca i tuoi profili.
- Per Ollama o LM Studio, avvia un server locale di cui ti fidi e sceglilo in **Aggiungi API**. Verifica che il server non inoltri dati al cloud.

**Ricorda la chiave su questo computer** usa la protezione del tuo sistema operativo. Usala solo con un account utente di cui ti fidi. Altrimenti la chiave dura fino all’arresto di Tablerond. **Cancella chiave** elimina anche la chiave salvata.

Salvare un profilo non invia nessuna richiesta. **Prova** può costare denaro. L’abbonamento a un’app di chat può non includere l’accesso alle API.

**Impostazioni → Aggiornamenti CLI** confronta le CLI installate con le loro versioni pubbliche. **Controlla tutti** legge solo informazioni pubbliche sulle versioni. Puoi attivare un controllo **All’avvio e ogni 24 ore**. Tablerond non installa mai gli aggiornamenti: resta compito tuo.

## Scegliere cosa condividere

Seleziona **Accesso al progetto** per un partecipante API. Controlla la cartella e il modello. Le tue scelte valgono per questo profilo in questo progetto.

- **A ogni richiesta** ti fa leggere il testo esatto prima di ogni invio. Se rifiuti, non viene inviato nulla.
- **Una volta per chat** è l’impostazione predefinita. Conferma di nuovo dopo un’interruzione, una diramazione o un riavvio.
- **Discussione libera** permette al profilo selezionato di rispondere senza chiederti ogni volta. I limiti di spesa restano validi.

In modo predefinito si condivide solo il testo della chat. Attiva separatamente file e pagine web oppure le modifiche Git in **Condividi anche**. Le risposte e le citazioni possono contenere informazioni di un file, anche se il file è escluso. Cambiare l’accesso non richiama i dati già inviati.

Quando una richiesta aspetta la tua decisione, la chat mostra **In attesa di verifica**. Apri **Esamina richiesta** per leggere il testo, poi scegli **Invia una volta** o **Rifiuta**.

## Condurre una discussione

**Nuova chat** chiede il **Progetto**, l’**Argomento** e i partecipanti. Uno **Schema** compila un compito comune, come una revisione del codice. **Ruoli e posti** assegna un ruolo a un partecipante, aggiunge un secondo posto dello stesso modello o ne toglie uno. **Altre opzioni · lingua, ritmo e budget** contiene:

- **Modalità**: **Discussione** lascia che i partecipanti si rispondano a vicenda; **Giro alla cieca** raccoglie prima pareri separati, poi avvia il dibattito; **Chiedi a tutti** mantiene le risposte indipendenti.
- **Lingua della discussione**, che può essere diversa da quella dell’interfaccia.
- **Ricerca sul web** per le CLI che la supportano e **Risposte brevi** di al massimo 150 parole.
- **Pausa automatica dopo** un certo numero di risposte consecutive e un **Budget** per l’intera chat.

Mentre la chat è in corso, scrivi nella casella in basso e premi Ctrl+Enter per inviare. Scrivi `@Codex` (o un altro nome) per interpellare un solo partecipante. **Pausa** lascia concludere le risposte in corso, **Continua** riprende e **Interrompi** ferma la discussione mantenendone la cronologia. **Rispondi ora**, sulla scheda di un partecipante, gli chiede di rispondere per primo.

Ogni messaggio ha le sue azioni: **Cita**, **Fissa**, **Rispondi di nuovo**, **Crea una diramazione da qui** e **Copia**. **Messaggi fissati** e **Decisioni**, in alto, raccolgono le parti importanti. **Riepilogo** chiede a un partecipante di raccogliere decisioni e prossimi passi. **Verdetto** chiede a un **Arbitro** di decidere ogni punto controverso. Controlla chi riceverà la conversazione.

Le modifiche ai partecipanti nel pannello **Dettagli** valgono dalla risposta successiva. La scheda **Chat** del pannello cambia anche la modalità e il ritmo di una chat in corso, mostra la **Cartella dei materiali** e offre **Rinomina** ed **Elimina chat**. Una chat eliminata va in `.trash` nel progetto e da lì si può ripristinare.

## Condividere materiali

Usa la graffetta accanto alla casella del messaggio per **Allega file**, **Allega un file del progetto** o **Allega una pagina web**. Quando crei una chat, **Discuti le modifiche Git…** aggiunge le modifiche non salvate in un commit oppure la differenza tra un commit o un ramo e un altro ramo. Controlla la selezione prima di inviare. Non scrivere password né chiavi private nei messaggi e negli allegati.

I partecipanti API diretti non hanno accesso alla cartella del progetto né alle immagini. Ricevono il testo consentito, fino agli ultimi 60.000 caratteri di discussione e materiali. Una CLI può leggere i file del progetto. Usa solo comandi di cui ti fidi.

Il testo che non hai inviato viene conservato come bozza per ogni chat.

## Tenere sotto controllo i costi

Parti con un limite giornaliero di chiamate basso. Un profilo divide la propria quota tra posti e chat. Contano anche le chiamate di prova, i riepiloghi e i verdetti.

Apri **Nome, limiti e prezzi** per impostare **Chiamate al giorno**, **Numero massimo di token in uscita** e i due prezzi per milione di token. Un token è un piccolo pezzo di testo. Un **Limite giornaliero in USD** richiede questi prezzi. Sotto **Altre opzioni · lingua, ritmo e budget**, il **Budget** limita l’intera chat. Il pannello **Dettagli** mostra le chiamate di oggi, la stima di oggi e la dimensione dell’ultima richiesta e, per alcune CLI, i limiti residui del piano.

Gli importi in dollari sono stime. Prima dell’invio, Tablerond riserva spazio per la risposta completa. Se l’utilizzo non è noto, la stima resta. Interrompere una richiesta potrebbe non evitare un addebito. Imposta un limite anche presso il provider.

## Piani, attività ed esportazione

Dopo un **Riepilogo**, **Attività** nella scheda **Chat** elenca i passi concordati. **Salva PLAN.md** li scrive nel progetto; Tablerond chiede prima di sovrascrivere un file esistente. **Crea segnalazioni su GitHub** usa la CLI di GitHub (`gh`) e chiede prima di creare qualsiasi cosa.

**Esporta**, nella scheda **Chat**, salva la chat come **Trascrizione (.md)**, **Pagina (.html)** o **Dati (.json)**, e salva a parte l’ultimo riepilogo o verdetto. Controlla il testo esportato prima di condividerlo.

## Esaminare le modifiche proposte

La modalità di lavoro è disattivata in modo predefinito. Attivala in **Impostazioni → Modalità di lavoro**. Claude Code e Codex CLI possono allora modificare direttamente un ramo Git separato: scegli **Implementa**, seleziona l’**Incaricato** e aggiungi **Istruzioni (facoltative)**. I profili API idonei possono richiedere gli strumenti di Tablerond in una copia separata, con o senza Git.

Mentre l’incaricato lavora e dopo, **Modifiche** nella scheda **Chat** mostra il ramo. **Esamina modifiche** mostra il confronto completo. **Scarica il confronto completo** lo salva.

- **Conserva ramo** salva un commit sul ramo separato.
- **Applica alla cartella di lavoro** porta le modifiche nella tua cartella di lavoro senza fare commit.
- **Scarta** elimina le modifiche separate.

Apri **Copie di lavoro** in una chat o sulla scheda di un membro del team. Elenca i percorsi relativi dei file UTF-8 esistenti e nuovi. Seleziona separatamente i percorsi scrivibili e gli strumenti. Git parte dall’ultimo commit ed esclude le modifiche locali. Controlla il destinatario, la richiesta e l’operazione proposta. I controlli seguono regole fisse di testo o JSON. La compilazione crea un ZIP dei sorgenti. Esamina ogni pagina del confronto prima di applicare o esportare.

Se Git segnala un problema, ispeziona la copia di lavoro prima di riprovare.

## Team

Apri **Team → Nuovo team**. Scegli un **Architetto**, descrivi l’**Obiettivo** ed elenca i **Criteri di accettazione · uno per riga**. Aggiungi collaboratori con i loro incarichi, oppure revisori per una **Revisione indipendente**. Un team può partire **Da una discussione**: seleziona file UTF-8, decisioni e allegati di testo da una chat salvata e controlla il materiale copiato.

In **Politica dell’organico** scegli **Il proprietario approva l’organico** oppure **L’Architetto può assumere**. Inizia con un’esecuzione supervisionata. In **Permessi avanzati, limiti e revisione** elenca i percorsi consentiti e chi può scrivere, per esempio S1. Imposta permessi separati per modifiche, test e compilazioni ZIP. Dai copie separate alle attività in parallelo. Imposta un limite di chiamate comune.

**Verifica la prontezza** non fa chiamate ai modelli. **Anteprima della richiesta** mostra il testo esatto e il destinatario. **Invia questa richiesta una volta** autorizza una sola chiamata. **Esegui un lotto** autorizza più richieste con limiti di tempo, parallelismo e chiamate. I profili API locali e cloud condividono i limiti giornalieri con le chat. Le connessioni CLI non possono lavorare in un team finché le loro azioni integrate non possono essere isolate. Prima di un test del protocollo, controlla il destinatario. **Verifica il protocollo degli strumenti** usa dati usa e getta e può costare tre chiamate.

Come proprietario puoi usare **Pausa**, **Congela** un membro o un ramo, **Convoca una riunione**, **Restituisci per la revisione** o **Accetta il rapporto**. Una domanda o un suggerimento lascia il lavoro consegnato così com’è. Un’indicazione riapre le attività interessate. **Modifica il mandato** cambia la politica di un team in corso. Confronta i candidati, spiega ogni modifica ai test e verifica la versione scelta. Registra i difetti confermati per migliorare i confronti futuri.

**Osservatore** mostra gli incarichi e la cronologia delle decisioni. **Previsioni e utilizzo** separa le stime dall’utilizzo registrato; una previsione non aumenta mai il limite. **Posta in arrivo** raccoglie ciò che richiede la tua attenzione. Accettare il rapporto lascia il progetto invariato. Conferma separatamente ogni trasferimento di file.

## Registri del team e simulazione

L’accettazione crea un checkpoint locale. I checkpoint grandi possono avere più parti. Dopo un riavvio, esamina i tentativi interrotti e usa **Prendi il controllo** prima di riprendere. **Nuova esecuzione** riparte da capo dopo un’accettazione o un’interruzione; **Copia l’organico** avvia un team separato con gli stessi membri.

**Memoria del team** conserva decisioni e competenze per le esecuzioni successive. In **Checkpoint e backup** seleziona cosa tenere. I checkpoint locali non sono cifrati. **Scarica il backup cifrato** chiede una password di almeno 12 caratteri; conservala a parte. I backup fatti nella finestra e nella pagina sono intercambiabili. **Importa in un archivio separato** apre un backup senza modificare il team attivo.

Nella demo, **Simulazione del team**, nella scheda **Team**, percorre un’intera esecuzione con partecipanti fittizi e senza chiamate ai modelli.

## Libreria delle chat

La scheda **Libreria** raccoglie le chat di Tablerond, Codex, Claude Code, Gemini CLI, Gemini Apps (un’esportazione Takeout) e Antigravity. Tablerond si limita a leggere le fonti.

**Collega una fonte** mostra prima un’anteprima. Non viene aggiunto nulla finché non selezioni i progetti e confermi. Per ogni fonte scegli come viene conservata: **Solo indice (legge la fonte su richiesta)**, **Copia (istantanea fissa)** o **Mirror (aggiornato, con versioni)**. **Scollega** chiede conferma; **Ricollega** ripristina il collegamento.

Sfoglia **Per progetto** o **Per fonte**. Crea una **Nuova cartella…** e usa **Sposta in…**, **Fissa**, **Archivia** o **Sposta nel Cestino**. Il Cestino offre **Ripristina**, **Ripristina tutto** e **Svuota il Cestino…**. **Dettagli** mostra progetto, fonte, date, **Versioni** e **Chat correlate**. I **Suggerimenti di progetto** e i **Collegamenti suggeriti da controllare** aspettano la tua decisione.

**Cerca nella libreria** trova le parole con la ricerca **Esatta**. **Per significato** trova conversazioni affini anche quando le parole differiscono; richiede il modello locale (vedi Componenti opzionali). **Entrambe** le combina. **Aggiorna l’indice di ricerca** lo ricostruisce.

**Esporta…** salva una chat, una cartella, un progetto, una fonte, i risultati di una ricerca o l’intera libreria come **Pagina web (HTML)**, **Markdown**, **JSON** o **Archivio portatile**. **Per** sceglie quanto includere: **Me stesso (tutto)**, **Condivisione (solo testo visibile)** o **Passaggio di consegne (testo, decisioni, prossimo passo)**. Un archivio portatile può avere una password. **Ripristina un archivio…** controlla prima l’archivio, poi ripristina in progetti nuovi o esistenti. Per le copie modificate scegli **Tieni la mia**, **Tieni entrambe** o **Aggiungi come nuova versione**. **Annulla questo ripristino** lo annulla.

**Continua in Tablerond…** trasforma le chat selezionate in una nuova chat in pausa con la tua prossima domanda. I vecchi messaggi sono etichettati come cronologia e non viene inviato nulla finché non scrivi. **Apri in…** offre l’originale, un ramo o una nuova conversazione con contesto in Codex, Claude Code, Antigravity, Gemini CLI o Gemini Apps, a seconda di ciò che il client supporta. In modo predefinito apre una bozza non inviata con il contesto pronto da incollare; **Invia come prima richiesta…** richiede la tua approvazione.

## Componenti opzionali

Alcune funzioni richiedono software aggiuntivo. Tablerond lo scarica da solo quando scegli **Installa** in **Impostazioni → Componenti opzionali** o dove una funzione lo richiede:

- Archivi protetti da password (circa 4 MB);
- Ricerca per significato, solo sul tuo computer (circa 500 MB);
- La finestra desktop (Qt) quando avvii dai sorgenti (circa 80 MB); le versioni scaricate la includono già.

I file arrivano solo da fonti fissate in anticipo e vengono controllati prima dell’uso. Un download interrotto riprende da dove si era fermato e puoi fermarlo. **Installa da una cartella…** funziona senza internet: esegui `python run.py --components` per vedere i file da copiare. **Versione precedente** torna alla versione di prima e **Rimuovi** elimina il componente.

## Dove si trovano i tuoi dati

Le chat si trovano in `.tablerond/`, dentro il progetto. Escludi quella cartella da Git. Eliminare una chat sposta la sua cartella in `.trash` nello stesso posto. Bozze, chiavi, impostazioni e team sono salvati nella cartella dei dati dell’applicazione; **Informazioni su Tablerond** indica dove si trova. Tieni privata quella cartella.

Rimuovere un progetto dall’elenco ferma le sue chat e ne conserva i file. Se Tablerond non riesce a verificare in locale la chat salvata, puoi comunque leggere la cronologia. I partecipanti CLI avviano nuove sessioni e la ricerca sul web è disattivata.

Prima di spostare una copia portatile su un altro computer, chiudi Tablerond. Le chiavi salvate potrebbero dover essere inserite di nuovo. Le cartelle dei progetti e i modelli si spostano separatamente.

## Quando qualcosa non va

- **Nessuna risposta** — controlla se c’è una richiesta in attesa, una pausa, un accesso da rifare o un limite raggiunto.
- **CLI non trovata** — premi **Cerca di nuovo** o scegli il programma con **Sfoglia…**.
- **Chiave non disponibile** — sblocca il portachiavi del sistema e cerca di nuovo. Se serve, inserisci di nuovo la chiave.
- **HTTP 401 o 403** — controlla il provider, la regione e le credenziali.
- **HTTP 429** — controlla i limiti di frequenza e di spesa del tuo provider prima di riprovare.
- **La finestra non si avvia** — la versione scaricata apre invece la versione browser. Dai sorgenti, installa la finestra desktop in **Componenti opzionali** oppure usa `--browser`.
- **Pagina bloccata** — riapri Tablerond dal suo programma di avvio. Tieni per te il link di avvio privato.
