# Guia de utilização do Tablerond

## O seu primeiro debate

1. Escolha **Adicionar projeto**. Selecione uma pasta onde o Tablerond possa guardar o debate. Para a primeira experiência, use uma pasta vazia.
2. Selecione **Nova conversa** e escreva uma pergunta. Experimente «Sugira duas formas de organizar as minhas notas e indique uma vantagem de cada uma.»
3. Selecione os participantes. **Perguntar a todos** funciona com um só modelo. Para um debate, escolha pelo menos dois lugares.
4. Verifique os destinatários e selecione **Iniciar**. Pode fazer uma pausa, acrescentar contexto ou parar a qualquer momento.

Execute `python run.py --demo --open` para experimentar respostas simuladas sem gastar a quota dos modelos. Mesmo na demonstração, as operações com ficheiros e a abertura de páginas Web anexadas são reais.

## Ligar um modelo

Uma CLI é um programa instalado no seu computador. Uma API permite ao Tablerond contactar um modelo diretamente. Pode usar ambas na mesma conversa.

- Para o Claude Code ou o Codex CLI, abra as definições do participante e inicie sessão se necessário.
- Para usar uma API, escolha **Adicionar API**. Selecione o serviço e a região que emitiram a chave. Introduza o ID exato do modelo e confirme o destino. Cole a chave apenas no campo próprio.
- Para o Ollama ou o LM Studio, inicie um servidor local de confiança e introduza o ID do modelo local. Confirme que o servidor não reencaminha dados para a nuvem.

**Memorizar a chave neste computador** usa a proteção do sistema operativo. Use esta opção apenas com uma conta de utilizador de confiança. Caso contrário, a chave dura até o servidor parar. **Apagar chave** também elimina a chave guardada. Fechar apenas o navegador deixa o servidor a funcionar.

Guardar um perfil não envia pedidos. **Testar** pode ter custos. A subscrição de uma aplicação de conversa pode não incluir o acesso à API.

O Tablerond procura automaticamente as CLI instaladas. Se faltar alguma, clique no ícone de pasta junto ao participante e selecione o programa ou cole o caminho completo. Para voltar à deteção automática, escolha **Procurar automaticamente**.

## Escolher o que partilhar

Selecione **Acesso ao projeto** para um participante que use uma API. Verifique a pasta e o modelo. As opções aplicam-se a este perfil neste projeto.

- **A cada pedido** permite ler as instruções exatas antes de cada envio. Se recusar, nada é enviado.
- **Uma vez por conversa** é a opção predefinida. Volte a confirmar se parar a conversa, criar uma ramificação ou reiniciar o servidor.
- **Debate livre** permite que o perfil selecionado responda sem pedir autorização a cada vez. Os limites de gastos mantêm-se.

Por predefinição, só é partilhado o texto da conversa. Ative em separado a partilha de ficheiros e páginas Web ou de alterações do Git. As respostas e citações podem conter informações de um ficheiro mesmo que o exclua. Alterar as permissões não permite retirar dados já enviados.

## Orientar a conversa

Em **Debate**, os participantes respondem uns aos outros. Na **Ronda às cegas**, dão primeiro opiniões independentes e só depois debatem. Com **Perguntar a todos**, as respostas são independentes.

Use **Papéis e lugares** para atribuir um papel ou adicionar um segundo lugar. Escreva `@Codex` para se dirigir a um só participante. **Pausa** deixa terminar as respostas em curso. **Parar** interrompe o debate e mantém o histórico.

Peça um **Resumo** para reunir as decisões e os próximos passos. Um **Árbitro** pode analisar uma divergência. Verifique quem vai receber a conversa.

## Partilhar materiais

Anexe um ficheiro de texto, escolha um ficheiro do projeto, adicione uma página Web ou selecione alterações do Git. Reveja a seleção antes do envio. Evite incluir palavras-passe e chaves privadas em mensagens e anexos.

Os participantes ligados diretamente por API não têm acesso à pasta do projeto nem a imagens. Recebem o texto autorizado, incluindo até aos últimos 60 000 carateres do debate e dos materiais. Uma CLI pode ler ficheiros do projeto. Use apenas comandos de confiança.

## Controlar os custos

Comece com um limite diário baixo de chamadas. Todos os lugares e conversas de um perfil partilham a mesma quota. Os testes, os resumos e os vereditos também contam.

Abra **Nome, limites e preços** para definir o tamanho das respostas e os dois preços por milhão de tokens. Um token é um pequeno fragmento de texto. Em **Mais opções**, pode definir um limite para toda a conversa.

Os valores em dólares são estimativas. Antes do envio, o Tablerond reserva o montante necessário para a resposta completa. Se o consumo for desconhecido, a estimativa mantém-se. Parar um pedido pode não evitar a cobrança. Defina também um limite junto do fornecedor.

## Rever as alterações propostas

O modo de trabalho está desativado por predefinição. O Claude Code e o Codex CLI podem editar diretamente num ramo Git separado. Os perfis de API compatíveis podem pedir ferramentas do Tablerond numa cópia separada, com ou sem Git.

Abra **Working copies** na conversa ou na ficha de um membro da equipa. Indique os caminhos relativos dos ficheiros UTF-8 existentes e novos. Selecione em separado as permissões de escrita e as ferramentas. O Git usa o último commit e exclui as alterações locais. Confira o destinatário, o pedido e a operação proposta. As verificações usam regras de texto ou JSON. A compilação cria um ZIP dos ficheiros de origem. Consulte todas as páginas da comparação antes de aplicar ou exportar.

- **Manter ramo** guarda um commit no ramo separado.
- **Aplicar à pasta de trabalho** incorpora as alterações sem fazer commit.
- **Descartar** elimina as alterações da cópia separada.

Se o Git indicar um problema, verifique a cópia de trabalho antes de tentar novamente.

## Equipas, revisão e cópias de segurança

Abra **Teams → New team**. Escolha um arquiteto, descreva o objetivo e introduza um critério de aceitação por linha. Adicione revisores e defina um limite de chamadas partilhado. Reveja um pedido ou autorize uma série limitada. As edições repetidas exigem autorização própria. Consulte o consumo em **Forecast and usage**. A previsão não altera o limite.

Escolha quem pode adicionar membros e delegar tarefas. Nas definições avançadas, indique os caminhos permitidos e os postos com autorização de escrita, por exemplo S1. Configure separadamente as alterações, os testes e a criação de ZIP. Use cópias distintas para tarefas em paralelo. Confirme o destinatário antes de testar o protocolo. Cada passo pode consumir uma chamada à API.

As perguntas e sugestões preservam o trabalho entregue. Uma instrução reabre as tarefas afetadas. Pode suspender um membro ou o respetivo grupo. Compare as propostas, justifique as alterações aos testes e verifique a versão escolhida. A aceitação cria um ponto de controlo local, por vezes em várias partes. Registe os defeitos confirmados para comparações futuras.

Envie a versão para revisão. A aceitação do relatório deixa o projeto intacto. Confirme a transferência em separado. Após reiniciar, verifique as tentativas interrompidas. Em **Checkpoints and backups**, escolha o que pretende guardar. Os pontos de controlo locais ficam sem encriptação. Guarde em separado a palavra-passe da cópia encriptada. Os dados importados ficam num arquivo inativo.

No painel de participantes, procure atualizações da CLI manualmente ou ative a verificação diária. O programa consulta informações públicas sobre as versões. A instalação fica ao seu critério.

## Encontrar e guardar conversas

Selecione um projeto na barra lateral ou pesquise uma frase. Crie uma ramificação a partir de uma mensagem para explorar outra ideia. Use o painel de participantes para exportar uma conversa. Verifique o texto exportado antes de o partilhar.

As conversas ficam em `.tablerond/` dentro do projeto. Exclua esta pasta do Git. Ao eliminar uma conversa, a respetiva pasta é movida para `.trash`. Os rascunhos ficam na pasta de dados da aplicação.

Ao remover um projeto da lista, as conversas param e os ficheiros permanecem no disco. Se o Tablerond não conseguir verificar a conversa guardada neste dispositivo, pode continuar a ler o histórico. Os participantes CLI iniciam novas sessões e a pesquisa na Web fica desativada.

Abra **Biblioteca** na barra lateral para reunir conversas do Tablerond, Codex, Claude Code, Gemini e Antigravity num só lugar. Ligar uma fonte e a pré-visualização não alteram nada; você escolhe o que adicionar. Ali pode pesquisar, exportar, restaurar um arquivo e continuar uma conversa aqui ou noutro cliente. Nada é enviado sem a sua aprovação.

## Resolver problemas

- **Sem resposta** — verifique se há um pedido pendente, uma pausa, uma sessão por iniciar ou um limite atingido.
- **Chave indisponível** — desbloqueie o gestor de chaves do sistema e selecione **Procurar novamente**. Se necessário, volte a introduzir a chave.
- **HTTP 401 ou 403** — verifique o fornecedor, a região e a credencial.
- **HTTP 429** — verifique os limites de frequência e de gastos do fornecedor antes de tentar novamente.
- **Página bloqueada** — volte a abrir o Tablerond pelo iniciador. Não partilhe o link privado de arranque.
