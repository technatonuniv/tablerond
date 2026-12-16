# Guide d’utilisation de Tablerond

## Votre première discussion

1. Choisissez **Ajouter un projet**. Sélectionnez un dossier où Tablerond pourra enregistrer la discussion. Pour un premier essai, utilisez un dossier vide.
2. Sélectionnez **Nouvelle conversation** et posez une question. Essayez « Proposez deux façons d’organiser mes notes. Donnez un avantage pour chacune. »
3. Choisissez les participants. **Interroger tout le monde** fonctionne avec un seul modèle. Pour un débat, choisissez au moins deux places.
4. Vérifiez les destinataires et cliquez sur **Démarrer**. Vous pouvez faire une pause, ajouter du contexte ou arrêter la discussion à tout moment.

Lancez `python run.py --demo --open` pour essayer des réponses simulées sans consommer le quota des modèles. Même en démo, les opérations sur les fichiers et l’ouverture des pages Web jointes sont réelles.

## Connecter un modèle

Une CLI est un programme installé sur votre ordinateur. Une API permet à Tablerond de contacter directement un modèle. Les deux peuvent participer à la même conversation.

- Pour Claude Code ou Codex CLI, ouvrez les paramètres du participant et connectez-vous si nécessaire.
- Pour une API, choisissez **Ajouter une API**. Sélectionnez le service et la région qui ont délivré votre clé. Saisissez l’ID exact du modèle et vérifiez la destination. Collez la clé uniquement dans le champ prévu à cet effet.
- Pour Ollama ou LM Studio, démarrez un serveur local de confiance et saisissez l’ID du modèle local. Vérifiez que le serveur ne transfère aucune donnée vers le cloud.

**Mémoriser la clé sur cet ordinateur** utilise la protection du système d’exploitation. Réservez cette option à un compte utilisateur de confiance. Sinon, la clé reste disponible jusqu’à l’arrêt du serveur. **Effacer la clé** supprime aussi la clé enregistrée. Fermer le navigateur laisse le serveur en marche.

Enregistrer un profil n’envoie aucune requête. **Tester** peut entraîner des frais. L’abonnement à une application de discussion n’inclut pas forcément l’accès à l’API.

Tablerond détecte automatiquement les CLI installées. Si une CLI manque, cliquez sur le dossier à côté du participant et choisissez le programme ou collez son chemin complet. Pour rétablir la détection, choisissez **Recherche automatique**.

## Choisir les données à partager

Sélectionnez **Accès au projet** pour un participant qui utilise une API. Vérifiez le dossier et le modèle. Vos choix s’appliquent à ce profil dans ce projet.

- **À chaque requête** permet de lire les consignes exactes avant chaque envoi. Si vous refusez, rien n’est envoyé.
- **Une fois par conversation** est le réglage par défaut. Confirmez à nouveau après un arrêt, la création d’une branche ou un redémarrage du serveur.
- **Discussion libre** permet au profil choisi de répondre sans demander votre autorisation à chaque fois. Les plafonds de dépenses restent en vigueur.

Par défaut, seul le texte de la conversation est partagé. Autorisez séparément les fichiers et pages Web ou les modifications Git. Les réponses et les citations peuvent contenir des informations tirées d’un fichier, même si vous excluez ce fichier. Modifier les autorisations ne permet pas de retirer les données déjà envoyées.

## Orienter la conversation

En mode **Discussion**, les participants se répondent. Le **Tour à l’aveugle** recueille des avis indépendants avant de lancer le débat. Avec **Interroger tout le monde**, les réponses restent indépendantes.

Utilisez **Rôles et places** pour attribuer un rôle ou ajouter une deuxième place. Écrivez `@Codex` pour vous adresser à un seul participant. **Pause** laisse les réponses en cours se terminer. **Arrêter** interrompt la discussion et conserve son historique.

Demandez une **Synthèse** pour réunir les décisions et les prochaines étapes. Un **Arbitre** peut examiner un désaccord. Vérifiez qui recevra la conversation.

## Partager des documents

Joignez un fichier texte, choisissez un fichier du projet, ajoutez une page Web ou sélectionnez des modifications Git. Vérifiez votre sélection avant l’envoi. Évitez les mots de passe et les clés privées dans les messages et pièces jointes.

Les participants connectés directement par API n’ont accès ni au dossier du projet ni aux images. Ils reçoivent le texte autorisé, qui peut inclure jusqu’aux 60 000 derniers caractères de la discussion et des documents. Une CLI peut lire les fichiers du projet. Utilisez uniquement des commandes de confiance.

## Maîtriser les coûts

Commencez par une limite quotidienne d’appels peu élevée. Toutes les places et conversations d’un profil se partagent son quota. Les tests, les synthèses et les verdicts comptent aussi.

Ouvrez **Nom, limites et tarifs** pour définir la longueur des réponses et les deux tarifs par million de jetons. Un jeton est un petit fragment de texte. Sous **Plus d’options**, vous pouvez fixer une limite pour toute la conversation.

Les montants en dollars sont des estimations. Avant l’envoi, Tablerond réserve le montant d’une réponse complète. Si la consommation est inconnue, l’estimation est conservée. Arrêter une requête n’empêche pas forcément sa facturation. Fixez aussi une limite chez le fournisseur.

## Examiner les modifications proposées

Le mode travail est désactivé par défaut. Claude Code et Codex CLI peuvent modifier directement une branche Git distincte. Les profils API compatibles peuvent demander les outils de Tablerond dans une copie séparée, avec ou sans Git.

Ouvrez **Working copies** dans une discussion ou sur la fiche d’un membre. Indiquez les chemins relatifs des fichiers UTF-8 existants ou à créer. Choisissez séparément les droits d’écriture et les outils. Git part du dernier commit sans les modifications locales. Vérifiez le destinataire, la requête et l’opération proposée. Les contrôles portent sur le texte ou le JSON. La compilation produit une archive ZIP des sources. Parcourez toute la comparaison avant le transfert ou l’export.

- **Conserver la branche** enregistre un commit sur la branche séparée.
- **Appliquer au dossier de travail** y intègre les modifications sans créer de commit.
- **Abandonner** supprime les modifications de la copie séparée.

Si Git signale un problème, examinez la copie de travail avant de réessayer.

## Équipes, vérification et sauvegardes

Ouvrez **Teams → New team**. Désignez un architecte, décrivez l’objectif et saisissez un critère d’acceptation par ligne. Ajoutez des réviseurs et fixez une limite d’appels commune. Examinez une requête ou autorisez une série limitée. Les modifications répétées demandent une autorisation distincte. **Forecast and usage** affiche la consommation. La prévision ne modifie pas la limite.

Choisissez qui peut ajouter des membres et déléguer des tâches. Dans les réglages avancés, indiquez les chemins autorisés et les postes habilités à écrire, par exemple S1. Réglez séparément les modifications, les tests et la création de ZIP. Utilisez des copies distinctes pour les tâches parallèles. Vérifiez le destinataire avant de tester le protocole. Chaque étape peut consommer un appel à l’API.

Les questions et suggestions préservent le travail remis. Une directive rouvre les tâches concernées. Vous pouvez suspendre un membre ou son groupe. Comparez les propositions, justifiez les modifications des tests et vérifiez la version choisie. L’acceptation crée un point de contrôle local, parfois en plusieurs parties. Consignez les défauts confirmés pour les comparaisons futures.

Soumettez l’instantané à la révision. Accepter le rapport laisse le projet intact. Confirmez le transfert séparément. Après un redémarrage, vérifiez les tentatives interrompues. Dans **Checkpoints and backups**, choisissez les données à conserver. Les points de contrôle locaux sont en clair. Conservez le mot de passe de la sauvegarde chiffrée à part. Les données importées restent dans une archive inactive.

Dans le panneau des participants, recherchez les mises à jour des CLI à la demande ou chaque jour. Tablerond consulte les versions publiques. Vous décidez de l’installation.

## Retrouver et enregistrer des conversations

Choisissez un projet dans la barre latérale ou recherchez une expression. Créez une branche à partir d’un message pour explorer une autre piste. Utilisez le panneau des participants pour exporter une conversation. Vérifiez le texte exporté avant de le partager.

Les conversations sont enregistrées dans `.tablerond/` au sein du projet. Excluez ce dossier de Git. Supprimer une conversation déplace son dossier dans `.trash`. Les brouillons sont conservés dans le dossier de données de l’application.

Retirer un projet de la liste arrête ses discussions et conserve leurs fichiers. Si Tablerond ne peut pas vérifier la discussion sur cet appareil, l’historique reste consultable. Les participants CLI ouvrent de nouvelles sessions et la recherche web est désactivée.

Ouvrez **Bibliothèque** dans la barre latérale pour réunir les chats de Tablerond, Codex, Claude Code, Gemini et Antigravity. Connecter une source et la prévisualiser ne change rien ; vous choisissez ce qui est ajouté. Vous pouvez y chercher, exporter, restaurer une archive et poursuivre un chat ici ou dans un autre client. Rien n’est envoyé sans votre accord.

## Résoudre un problème

- **Aucune réponse** — vérifiez si une requête est en attente, si la conversation est en pause, si une connexion est nécessaire ou si une limite est atteinte.
- **Clé indisponible** — déverrouillez le trousseau du système et cliquez sur **Relancer la recherche**. Au besoin, saisissez à nouveau la clé.
- **HTTP 401 ou 403** — vérifiez le fournisseur, la région et les identifiants.
- **HTTP 429** — vérifiez les limites de fréquence et de dépenses du fournisseur avant de réessayer.
- **Page verrouillée** — rouvrez Tablerond depuis son lanceur. Gardez le lien privé de lancement pour vous.
