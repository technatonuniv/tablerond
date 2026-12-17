# Guide d’utilisation de Tablerond

## Votre première discussion

1. Choisissez **Ajouter un projet** et sélectionnez un dossier que les participants ont le droit de lire. Pour un premier essai, prenez un dossier vide.
2. Choisissez **Nouvelle conversation** (Ctrl+N) et posez une question. Essayez « Propose deux façons d’organiser mes notes. Donne un avantage pour chacune. »
3. Sélectionnez les participants. **Interroger tout le monde** convient pour un seul modèle. Pour une vraie discussion, choisissez au moins deux places.
4. Vérifiez les destinataires, puis appuyez sur **Démarrer**. À tout moment, vous pouvez mettre en pause, ajouter du contexte ou arrêter.

Lancez `python run.py --demo --open` pour essayer des réponses simulées, sans consommer de quota. Les opérations sur les fichiers et l’ouverture des pages Web jointes restent réelles, même dans la démo.

Tablerond garde chaque conversation dans `.tablerond/`, à l’intérieur du projet. Ajoutez ce dossier à votre `.gitignore`.

## La fenêtre

Le panneau de gauche comporte trois onglets : **Discussions**, **Bibliothèque** et **Équipes**. **Paramètres** se trouve en dessous et en haut à droite. Quand le panneau est étroit, les onglets n’affichent que des icônes ; survolez-en une pour voir son nom. Au centre, les documents ouverts apparaissent dans des onglets : discussions, conversations de la bibliothèque, équipes et ce guide. Le panneau **Détails**, à droite, a deux onglets pour la discussion ouverte : **Participants**, et **Conversation** avec son mode, son budget et ses outils. Faites glisser les bordures entre les panneaux pour les redimensionner, ou masquez et affichez un panneau depuis **Affichage**.

- Le champ de recherche en haut (Ctrl+K) cherche dans les discussions de vos projets, ou dans toutes les sources connectées quand l’onglet **Bibliothèque** est ouvert.
- **Affichage → Vue partagée** (Ctrl+\\) montre deux documents côte à côte. Faites un clic droit sur un onglet pour choisir **Déplacer de l’autre côté**, **Ouvrir dans une nouvelle fenêtre** ou **Fermer les autres onglets**. Ctrl+W ferme l’onglet courant.
- Le menu **Affichage** propose aussi **Agrandir**, **Réduire** et **Taille réelle** (Ctrl+0), **Thème** et **Réinitialiser la disposition**.
- Le menu **Aide** ouvre ce **Guide** (F1) et **À propos de Tablerond**, qui indique le dossier des données.

Les **Paramètres** (l’engrenage en haut à droite) placent d’abord les réglages les plus utilisés et enregistrent chaque changement tout de suite. Dans **Général**, vous réglez la **Langue** (elle change après un redémarrage), le **Thème** et les **Notifications**. Les notifications sont désactivées par défaut. **Sans le texte des messages** indique seulement qu’une discussion s’est arrêtée ou a besoin de vous ; **Avec le texte des messages** affiche aussi la réponse.

Si un travail est encore en cours quand vous fermez la fenêtre, Tablerond vous demande de choisir entre **Continuer en arrière-plan** dans la zone de notification et **Arrêter et quitter**. Rouvrez-le ensuite avec l’icône de cette zone.

La même application fonctionne aussi comme une page dans votre navigateur. Choisissez **Fichier → Ouvrir la version navigateur**, ou lancez Tablerond avec `--browser`. Sur la page, le panneau de gauche devient une barre latérale et le panneau **Détails** s’ouvre avec le bouton de panneau. Une version téléchargée ouvre la page toute seule quand la fenêtre ne peut pas démarrer.

## Connecter un modèle

Une CLI est un programme installé sur votre ordinateur. Une API permet à Tablerond de joindre un modèle directement. Les deux peuvent participer à la même discussion.

- Tablerond cherche Claude Code, Codex CLI et d’autres CLI connues. Ouvrez **Paramètres → Participants** pour les voir. Appuyez sur **Se connecter** si une CLI le demande ; le code affiché sur la page se saisit dans le champ que Tablerond montre. **Tester** vérifie que la CLI répond.
- Si une CLI est introuvable, appuyez sur **Relancer la recherche**, ou utilisez **Parcourir…** à côté de **Chemin de la CLI** pour choisir le programme. **Recherche automatique** annule ce choix. Le chemin s’applique à chaque place, modèle et discussion qui utilise cette CLI.
- Sous **Modèle**, choisissez un modèle ou saisissez son identifiant. Certaines CLI proposent aussi **Effort**. Les places supplémentaires peuvent utiliser d’autres modèles.
- **Ajouter une CLI** connecte un autre programme en ligne de commande qui lit la demande sur l’entrée standard. **Préréglage Gemini** remplit les réglages de la CLI Gemini.
- Pour une API, choisissez **Ajouter une API**. Sélectionnez le service et la région qui ont émis votre clé. Saisissez l’identifiant exact du modèle et vérifiez la destination. Collez la clé uniquement dans le champ **Clé API**. **Paramètres → Fournisseurs d’API** liste vos profils.
- Pour Ollama ou LM Studio, démarrez un serveur local de confiance et choisissez-le sous **Ajouter une API**. Vérifiez que ce serveur ne transmet pas de données vers le cloud.

**Mémoriser la clé sur cet ordinateur** utilise la protection de votre système d’exploitation. N’utilisez cette option qu’avec un compte utilisateur de confiance. Sinon, la clé reste en mémoire jusqu’à l’arrêt de Tablerond. **Effacer la clé** supprime aussi la clé enregistrée.

L’enregistrement d’un profil n’envoie aucune requête. **Tester** peut coûter de l’argent. Un abonnement à une application de discussion n’inclut pas forcément l’accès à l’API.

**Paramètres → Mises à jour des CLI** compare les CLI installées à leurs versions publiques. **Tout vérifier** lit seulement des informations de version publiques. Vous pouvez activer une vérification **Au démarrage et toutes les 24 heures**. Tablerond n’installe jamais de mises à jour : cela reste à vous de le faire.

## Choisir ce que vous partagez

Sélectionnez **Accès au projet** pour un participant API. Vérifiez le dossier et le modèle. Vos choix s’appliquent à ce profil dans ce projet.

- **À chaque requête** vous laisse lire le texte exact avant chaque envoi. Si vous refusez, rien n’est envoyé.
- **Une fois par conversation** est le réglage par défaut. Confirmez de nouveau après un arrêt, une branche ou un redémarrage.
- **Discussion libre** permet au profil choisi de répondre sans vous demander à chaque fois. Les limites de dépenses restent respectées.

Par défaut, seul le texte de la discussion est partagé. Activez séparément les fichiers et pages Web, ou les modifications Git, sous **Partager aussi**. Les réponses et les citations peuvent contenir des informations d’un fichier, même si ce fichier est exclu. Modifier l’accès ne rappelle pas les données déjà envoyées.

Quand une requête attend votre décision, la discussion affiche **En attente de vérification**. Ouvrez **Examiner la requête** pour lire le texte, puis choisissez **Envoyer une fois** ou **Refuser**.

## Mener une discussion

**Nouvelle conversation** demande le **Projet**, le **Sujet** et les participants. Un **Modèle de sujet** remplit une tâche courante, comme une revue de code. **Rôles et places** donne un rôle à un participant, ajoute une seconde place du même modèle ou en retire une. **Plus d’options · langue, rythme et budget** contient :

- **Mode** : **Discussion** laisse les participants se répondre ; **Tour à l’aveugle** recueille d’abord des avis séparés, puis lance le débat ; **Interroger tout le monde** garde les réponses indépendantes.
- **Langue de discussion**, qui peut différer de la langue de l’interface.
- **Recherche sur le Web** pour les CLI qui la proposent, et **Réponses courtes** de 150 mots au plus.
- **Pause automatique après** un certain nombre de réponses d’affilée, et un **Budget** pour toute la discussion.

Pendant que la discussion tourne, écrivez dans la zone du bas et appuyez sur Ctrl+Enter pour envoyer. Écrivez `@Codex` (ou un autre nom) pour interroger un seul participant. **Pause** laisse les réponses en cours se terminer, **Continuer** reprend et **Arrêter** interrompt la discussion en gardant son historique. **Répondre maintenant**, sur la carte d’un participant, lui demande de répondre en premier.

Chaque message a ses propres actions : **Citer**, **Épingler**, **Répondre à nouveau**, **Créer une branche à partir d’ici** et **Copier**. **Messages épinglés** et **Décisions**, en haut, rassemblent l’essentiel. **Synthèse** demande à un participant de rassembler les décisions et les prochaines étapes. **Verdict** demande à un **Arbitre** de trancher chaque point contesté. Vérifiez qui recevra la conversation.

Les changements de participants dans le panneau **Détails** s’appliquent dès la réponse suivante. L’onglet **Conversation** de ce panneau modifie aussi le mode et le rythme d’une discussion en cours, montre le **Dossier des documents**, et propose **Renommer** et **Supprimer la conversation**. Une conversation supprimée est déplacée dans `.trash` du projet, d’où vous pouvez la restaurer.

## Partager des documents

Utilisez le trombone à côté de la zone de saisie pour **Joindre des fichiers**, **Joindre un fichier du projet** ou **Joindre une page Web**. Quand vous créez une discussion, **Discuter des modifications Git…** ajoute les modifications non validées, ou la différence entre un commit ou une branche et une autre branche. Relisez votre sélection avant d’envoyer. N’écrivez ni mots de passe ni clés privées dans les messages et les pièces jointes.

Les participants API directs n’ont accès ni au dossier du projet ni aux images. Ils reçoivent le texte autorisé, y compris jusqu’à 60 000 derniers caractères de discussion et de documents. Une CLI peut lire les fichiers du projet. N’utilisez que des commandes de confiance.

Le texte que vous n’avez pas envoyé est gardé comme brouillon pour chaque discussion.

## Maîtriser les coûts

Commencez avec une limite quotidienne d’appels basse. Un profil partage son quota entre ses places et ses discussions. Les appels de test, les synthèses et les verdicts comptent aussi.

Ouvrez **Nom, limites et tarifs** pour régler **Appels par jour**, **Maximum de jetons en sortie** et les deux prix par million de jetons. Un jeton est un petit morceau de texte. Une **Limite quotidienne en USD** a besoin de ces prix. Sous **Plus d’options · langue, rythme et budget**, le **Budget** limite toute la discussion. Le panneau **Détails** montre les appels du jour, l’estimation du jour et la taille de la dernière requête, ainsi que, pour certaines CLI, les limites restantes de l’abonnement.

Les montants en dollars sont des estimations. Avant l’envoi, Tablerond réserve la place pour la réponse complète. Si la consommation est inconnue, l’estimation reste en place. Arrêter une requête n’évite pas toujours d’être facturé. Fixez aussi une limite chez le fournisseur.

## Plans, tâches et export

Après une **Synthèse**, **Tâches** dans l’onglet **Conversation** liste les étapes convenues. **Enregistrer PLAN.md** les écrit dans le projet ; Tablerond demande avant d’écraser un fichier existant. **Créer des tickets GitHub** utilise la CLI GitHub (`gh`) et demande avant de créer quoi que ce soit.

**Exporter**, dans l’onglet **Conversation**, enregistre la discussion en **Transcription (.md)**, **Page (.html)** ou **Données (.json)**, et enregistre à part la dernière synthèse ou le dernier verdict. Relisez le texte exporté avant de le partager.

## Examiner les modifications proposées

Le mode travail est désactivé par défaut. Activez-le dans **Paramètres → Mode travail**. Claude Code et Codex CLI peuvent alors modifier directement une branche Git séparée : choisissez **Mettre en œuvre**, sélectionnez le **Responsable** et ajoutez des **Consignes (facultatif)**. Les profils API éligibles peuvent demander les outils de Tablerond dans une copie séparée, avec ou sans Git.

Pendant que le responsable travaille, puis ensuite, **Modifications** dans l’onglet **Conversation** montre la branche. **Examiner les modifications** affiche la comparaison complète. **Télécharger le comparatif complet** l’enregistre.

- **Conserver la branche** enregistre un commit sur la branche séparée.
- **Appliquer au dossier de travail** apporte les modifications dans votre dossier de travail, sans les valider.
- **Abandonner** supprime les modifications séparées.

Ouvrez **Copies de travail** dans une discussion ou sur la carte d’un membre d’équipe. Listez les chemins relatifs des fichiers UTF-8 existants et nouveaux. Choisissez séparément les chemins modifiables et les outils. Git part du dernier commit et ignore les modifications locales. Vérifiez le destinataire, la demande et l’opération proposée. Les contrôles suivent des règles fixes en texte ou en JSON. La construction crée un ZIP des sources. Relisez chaque page de la comparaison avant d’appliquer ou d’exporter.

Si Git signale un problème, examinez la copie de travail avant de réessayer.

## Équipes

Ouvrez **Équipes → Nouvelle équipe**. Choisissez un **Architecte**, décrivez l’**Objectif** et listez les **Critères d’acceptation · un par ligne**. Ajoutez des contributeurs avec leurs missions, ou des auditeurs pour une **Revue indépendante**. Une équipe peut démarrer **Issu d’une discussion** : sélectionnez des fichiers UTF-8, des décisions et des pièces jointes texte d’une discussion enregistrée, puis relisez le contenu copié.

Dans **Politique d’affectation**, choisissez **Le propriétaire approuve les affectations** ou **L’architecte peut recruter**. Commencez par une exécution supervisée. Sous **Autorisations avancées, limites et revue**, listez les chemins autorisés et les rédacteurs, par exemple S1. Réglez séparément les autorisations de modification, de test et de création de ZIP. Donnez aux tâches parallèles des copies séparées. Fixez une limite d’appels commune.

**Vérifier la disponibilité** ne fait aucun appel à un modèle. **Aperçu de la requête** montre le texte exact et le destinataire. **Envoyer cette requête une fois** autorise un seul appel. **Lancer un lot** autorise plusieurs requêtes avec des limites de durée, de parallélisme et d’appels. Les profils API locaux et cloud partagent leurs limites quotidiennes avec les discussions. Les connexions CLI ne peuvent pas travailler dans une équipe tant que leurs actions intégrées ne peuvent pas être isolées. Avant un test de protocole, vérifiez le destinataire. **Vérifier le protocole d’outils** utilise des données jetables et peut coûter trois appels.

En tant que propriétaire, vous pouvez utiliser **Pause**, **Geler** un membre ou une branche, **Convoquer une réunion**, **Renvoyer pour révision** ou **Accepter le rapport**. Une question ou une suggestion laisse le travail soumis en place. Une orientation rouvre les tâches concernées. **Modifier le mandat** change la politique d’une équipe en cours. Comparez les candidats, expliquez toute modification des tests et vérifiez la version retenue. Enregistrez les défauts confirmés pour améliorer les comparaisons futures.

**Observateur** montre les missions et l’historique des décisions. **Prévisions et consommation** distingue les estimations de la consommation enregistrée ; une prévision n’augmente jamais la limite. **Boîte de réception** rassemble ce qui demande votre attention. Accepter le rapport laisse votre projet inchangé. Confirmez séparément tout transfert de fichiers.

## Historique et simulation d’équipe

L’acceptation crée un point de contrôle local. Les gros points de contrôle peuvent comporter plusieurs parties. Après un redémarrage, examinez les tentatives interrompues et utilisez **Prendre le contrôle** avant de reprendre. **Nouvelle exécution** repart de zéro après une acceptation ou un arrêt ; **Copier l’effectif** démarre une équipe séparée avec les mêmes membres.

**Mémoire de l’équipe** garde les décisions et les compétences pour les exécutions suivantes. Dans **Points de contrôle et sauvegardes**, choisissez ce que vous conservez. Les points de contrôle locaux ne sont pas chiffrés. **Télécharger la sauvegarde chiffrée** demande un mot de passe d’au moins 12 caractères ; conservez-le à part. Les sauvegardes faites dans la fenêtre et sur la page sont interchangeables. **Importer dans une archive séparée** ouvre une sauvegarde sans modifier l’équipe active.

Dans la démo, **Simulation d’équipe**, dans l’onglet **Équipes**, déroule une exécution complète avec des participants factices et sans aucun appel à un modèle.

## Bibliothèque des discussions

L’onglet **Bibliothèque** rassemble les discussions de Tablerond, Codex, Claude Code, Gemini CLI, Gemini Apps (un export Takeout) et Antigravity. Tablerond ne fait que lire ces sources.

**Connecter une source** montre d’abord un aperçu. Rien n’est ajouté tant que vous n’avez pas sélectionné des projets et confirmé. Pour chaque source, choisissez comment elle est conservée : **Index seul (lecture de la source à la demande)**, **Copie (instantané figé)** ou **Miroir (actualisé, avec versions)**. **Déconnecter** demande d’abord confirmation ; **Se reconnecter** rétablit le lien.

Parcourez **Par projet** ou **Par source**. Créez un **Nouveau dossier…**, utilisez **Déplacer vers…**, **Épingler**, **Archiver** ou **Mettre à la corbeille**. La corbeille propose **Restaurer**, **Tout restaurer** et **Vider la corbeille…**. **Détails** montre le projet, la source, les dates, les **Versions** et les **Conversations liées**. Les **Suggestions de projets** et les **Liens suggérés à vérifier** attendent votre décision.

**Rechercher dans la bibliothèque** trouve des mots avec la recherche **Exacte**. **Sémantique** trouve des conversations proches même si les mots diffèrent ; elle nécessite le modèle local (voir Composants facultatifs). **Les deux** combine les deux. **Mettre à jour l’index de recherche** le reconstruit.

**Exporter…** enregistre une discussion, un dossier, un projet, une source, des résultats de recherche ou toute la bibliothèque en **Page Web (HTML)**, **Markdown**, **JSON** ou **Archive portable**. **Pour** choisit la quantité incluse : **Moi-même (tout)**, **Partage (texte visible uniquement)** ou **Transmission (texte, décisions, prochaine étape)**. Une archive portable peut avoir un mot de passe. **Restaurer une archive…** vérifie d’abord l’archive, puis restaure dans des projets nouveaux ou existants. Pour les copies modifiées, choisissez **Garder la mienne**, **Garder les deux** ou **Ajouter comme nouvelle version**. **Annuler cette restauration** la défait.

**Continuer dans Tablerond…** transforme les discussions choisies en une nouvelle discussion en pause, avec votre prochaine question. Les anciens messages sont marqués comme historique et rien n’est envoyé tant que vous n’écrivez pas. **Ouvrir dans…** propose l’original, une branche ou une nouvelle conversation avec contexte dans Codex, Claude Code, Antigravity, Gemini CLI ou Gemini Apps, selon ce que le client permet. Par défaut, il ouvre un brouillon non envoyé avec le contexte prêt à coller ; **Envoyer comme première demande…** demande votre accord.

## Composants facultatifs

Certaines fonctions ont besoin de logiciels supplémentaires. Tablerond les télécharge lui-même quand vous choisissez **Installer** dans **Paramètres → Composants facultatifs**, ou là où une fonction le propose :

- Archives protégées par mot de passe (environ 4 Mo) ;
- Recherche par le sens, uniquement sur votre ordinateur (environ 500 Mo) ;
- La fenêtre de bureau (Qt) quand vous lancez depuis les sources (environ 80 Mo) ; les versions téléchargées l’incluent déjà.

Les fichiers viennent uniquement de sources fixées à l’avance et sont vérifiés avant usage. Un téléchargement interrompu reprend là où il s’était arrêté, et vous pouvez l’arrêter. **Installer depuis un dossier…** fonctionne sans Internet : lancez `python run.py --components` pour voir les fichiers à copier. **Version précédente** revient à la version antérieure et **Supprimer** retire le composant.

## Où se trouvent vos données

Les discussions se trouvent dans `.tablerond/`, à l’intérieur du projet. Excluez ce dossier de Git. Supprimer une discussion déplace son dossier dans `.trash`, au même endroit. Les brouillons, les clés, les paramètres et les équipes sont stockés dans le dossier de données de l’application ; **À propos de Tablerond** indique où il se trouve. Gardez ce dossier privé.

Retirer un projet de la liste arrête ses discussions et garde leurs fichiers. Si Tablerond ne peut pas vérifier localement la discussion enregistrée, vous pouvez quand même relire l’historique. Les participants CLI démarrent de nouvelles sessions et la recherche sur le Web est désactivée.

Avant de déplacer une copie portable vers un autre ordinateur, quittez Tablerond. Il faudra peut-être ressaisir les clés enregistrées. Les dossiers de projet et les modèles voyagent séparément.

## En cas de problème

- **Pas de réponse** — cherchez une requête en attente, une pause, une connexion à refaire ou une limite atteinte.
- **CLI introuvable** — appuyez sur **Relancer la recherche** ou choisissez le programme avec **Parcourir…**.
- **Clé indisponible** — déverrouillez le trousseau du système et relancez la recherche. Si besoin, saisissez de nouveau la clé.
- **HTTP 401 ou 403** — vérifiez le fournisseur, la région et l’identifiant.
- **HTTP 429** — vérifiez les limites de débit et de dépenses de votre fournisseur avant de réessayer.
- **La fenêtre ne démarre pas** — la version téléchargée ouvre la version navigateur à la place. Depuis les sources, installez la fenêtre de bureau sous **Composants facultatifs** ou utilisez `--browser`.
- **Page verrouillée** — rouvrez Tablerond depuis son lanceur. Gardez pour vous le lien de lancement privé.
