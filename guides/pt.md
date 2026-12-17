# Guia do utilizador do Tablerond

## O seu primeiro debate

1. Escolha **Adicionar projeto** e selecione uma pasta que os participantes possam ler. Para um primeiro teste, use uma pasta vazia.
2. Escolha **Nova conversa** (Ctrl+N) e escreva uma pergunta. Experimente «Sugira duas formas de organizar as minhas notas. Indique uma vantagem de cada uma».
3. Selecione os participantes. **Perguntar a todos** funciona com um único modelo. Para um debate, escolha pelo menos dois lugares.
4. Confira os destinatários e prima **Iniciar**. A qualquer momento pode fazer uma pausa, acrescentar contexto ou parar.

Execute `python run.py --demo --open` para experimentar respostas simuladas sem gastar a quota de nenhum modelo. As operações com ficheiros e a abertura de páginas Web anexadas são reais, mesmo na demonstração.

O Tablerond guarda cada conversa em `.tablerond/`, dentro do projeto. Adicione essa pasta ao seu `.gitignore`.

## A janela

O painel da esquerda tem três separadores: **Chats**, **Biblioteca** e **Equipas**. **Definições** fica por baixo deles e no canto superior direito. Quando o painel é estreito, os separadores mostram só ícones; passe o cursor sobre um para ver o nome. Ao centro, os documentos abertos aparecem em separadores: chats, conversas da biblioteca, equipas e este guia. O painel **Detalhes**, à direita, tem dois separadores para a conversa aberta: **Participantes** e **Conversa**, com o seu modo, orçamento e ferramentas. Arraste as margens entre painéis para os redimensionar, ou oculte e mostre um painel em **Exibir**.

- O campo de pesquisa no topo (Ctrl+K) pesquisa nos chats dos seus projetos ou, se o separador **Biblioteca** estiver aberto, em todas as fontes ligadas.
- **Exibir → Dividir a vista** (Ctrl+\\) mostra dois documentos lado a lado. Clique com o botão direito num separador para escolher **Mover para o outro lado**, **Abrir em uma nova janela** ou **Fechar as outras abas**. Ctrl+W fecha o separador atual.
- O menu **Exibir** inclui ainda **Ampliar**, **Reduzir** e **Tamanho real** (Ctrl+0), **Tema** e **Redefinir layout**.
- O menu **Ajuda** abre este **Guia** (F1) e **Sobre o Tablerond**, que indica a pasta de dados.

As **Definições** (a roda dentada no canto superior direito) mostram primeiro as opções mais usadas e guardam cada alteração de imediato. Em **Geral** define o **Idioma** (muda após reiniciar), o **Tema** e as **Notificações**. As notificações estão desativadas por predefinição. **Sem o texto das mensagens** só avisa que uma conversa parou ou precisa de si; **Com o texto das mensagens** mostra também a resposta.

Se ainda houver trabalho em curso quando fechar a janela, o Tablerond pergunta se quer **Continuar em segundo plano** na área de notificação ou **Parar e sair**. Volte a abri-lo a partir do ícone dessa área.

A mesma aplicação funciona também como página no seu navegador. Escolha **Arquivo → Abrir a versão para navegador** ou inicie o Tablerond com `--browser`. Na página, o painel da esquerda é uma barra lateral e o painel **Detalhes** abre com o botão de painéis. Uma versão transferida abre a página sozinha quando a janela não consegue arrancar.

## Ligar um modelo

Uma CLI é um programa instalado no seu computador. Uma API permite ao Tablerond contactar diretamente um modelo. Ambas podem participar na mesma conversa.

- O Tablerond procura o Claude Code, o Codex CLI e outras CLI conhecidas. Abra **Definições → Participantes** para as ver. Prima **Iniciar sessão** se uma CLI o pedir; o código da página escreve-se no campo que o Tablerond mostra. **Testar** verifica se a CLI responde.
- Se uma CLI não foi encontrada, prima **Procurar novamente** ou use **Procurar…** junto a **Caminho da CLI** para escolher o programa. **Procurar automaticamente** anula essa escolha. O caminho aplica-se a todos os lugares, modelos de tema e conversas que usam a CLI.
- Em **Modelo**, escolha um modelo ou escreva o seu identificador. Algumas CLI oferecem também **Esforço**. Os lugares adicionais podem usar modelos diferentes.
- **Adicionar CLI** liga outro programa de linha de comandos que leia o pedido da entrada padrão. **Predefinição do Gemini** preenche os dados da CLI do Gemini.
- Para uma API, escolha **Adicionar API**. Selecione o serviço e a região que emitiram a sua chave. Escreva o identificador exato do modelo e confira o destino. Cole a chave apenas no campo **Chave da API**. **Definições → Provedores de API** lista os seus perfis.
- Para o Ollama ou o LM Studio, inicie um servidor local de confiança e escolha-o em **Adicionar API**. Confirme que o servidor não reencaminha dados para a nuvem.

**Memorizar a chave neste computador** usa a proteção do seu sistema operativo. Use-a apenas com uma conta de utilizador de confiança. Caso contrário, a chave dura até o Tablerond parar. **Apagar chave** remove também a chave guardada.

Guardar um perfil não envia nenhum pedido. **Testar** pode custar dinheiro. A subscrição de uma aplicação de conversa pode não incluir acesso à API.

**Definições → Atualizações de CLI** compara as CLI instaladas com as suas versões públicas. **Verificar tudo** lê apenas informações públicas de versões. Pode ativar uma verificação **No arranque e a cada 24 horas**. O Tablerond nunca instala atualizações: isso fica por sua conta.

## Escolher o que partilhar

Selecione **Acesso ao projeto** para um participante de API. Confira a pasta e o modelo. As suas escolhas aplicam-se a este perfil neste projeto.

- **A cada pedido** deixa-o ler o texto exato antes de cada envio. Se recusar, nada é enviado.
- **Uma vez por conversa** é a opção predefinida. Confirme de novo depois de parar, ramificar ou reiniciar.
- **Debate livre** permite que o perfil selecionado responda sem lhe perguntar de cada vez. Os limites de gastos continuam a valer.

Por predefinição, só se partilha o texto da conversa. Ative em separado os ficheiros e páginas Web, ou as alterações do Git, em **Partilhar também**. As respostas e as citações podem conter informação de um ficheiro, mesmo que o ficheiro esteja excluído. Mudar o acesso não recupera os dados já enviados.

Quando um pedido aguarda a sua decisão, a conversa mostra **A aguardar revisão**. Abra **Rever pedido** para ler o texto e escolha **Enviar uma vez** ou **Recusar**.

## Conduzir um debate

**Nova conversa** pede o **Projeto**, o **Tema** e os participantes. Um **Modelo de tema** preenche uma tarefa comum, como uma revisão de código. **Papéis e lugares** atribui um papel a um participante, acrescenta um segundo lugar do mesmo modelo ou remove um. **Mais opções · idioma, ritmo e orçamento** contém:

- **Modo**: **Debate** deixa os participantes responderem uns aos outros; **Ronda às cegas** recolhe primeiro opiniões separadas e só depois inicia o debate; **Perguntar a todos** mantém as respostas independentes.
- **Idioma do debate**, que pode ser diferente do idioma da interface.
- **Pesquisa na Web** para as CLI que a suportam, e **Respostas breves** de, no máximo, 150 palavras.
- **Pausa automática após** um número de respostas seguidas, e um **Orçamento** para toda a conversa.

Enquanto a conversa decorre, escreva na caixa de baixo e prima Ctrl+Enter para enviar. Escreva `@Codex` (ou outro nome) para perguntar a um só participante. **Pausa** deixa terminar as respostas em curso, **Continuar** retoma e **Parar** interrompe o debate e mantém o histórico. **Responder agora**, no cartão de um participante, pede-lhe que responda a seguir.

Cada mensagem tem as suas ações: **Citar**, **Fixar**, **Responder novamente**, **Criar ramificação a partir daqui** e **Copiar**. **Mensagens fixadas** e **Decisões**, no topo, reúnem o que é importante. **Resumo** pede a um participante que reúna as decisões e os próximos passos. **Veredito** pede a um **Árbitro** que decida cada ponto em disputa. Confira quem vai receber a conversa.

As alterações aos participantes no painel **Detalhes** aplicam-se a partir da resposta seguinte. O separador **Conversa** desse painel também muda o modo e o ritmo de uma conversa em curso, mostra a **Pasta de materiais** e tem **Mudar o nome** e **Eliminar conversa**. Uma conversa eliminada vai para `.trash` no projeto e pode ser restaurada daí.

## Partilhar materiais

Use o clipe junto à caixa de mensagem para **Anexar ficheiros**, **Anexar um ficheiro do projeto** ou **Anexar página Web**. Ao criar uma conversa, **Debater alterações do Git…** acrescenta as alterações por confirmar ou a diferença entre uma confirmação ou ramo e outro ramo. Reveja a sua seleção antes de enviar. Não escreva palavras-passe nem chaves privadas nas mensagens e nos anexos.

Os participantes de API direta não têm acesso à pasta do projeto nem às imagens. Recebem o texto permitido, incluindo até aos últimos 60 000 carateres de debate e materiais. Uma CLI pode ler os ficheiros do projeto. Use apenas comandos de confiança.

O texto que ainda não enviou fica guardado como rascunho em cada conversa.

## Controlar os custos

Comece com um limite diário de chamadas baixo. Um perfil reparte a sua quota entre lugares e conversas. As chamadas de teste, os resumos e os vereditos também contam.

Abra **Nome, limites e preços** para definir **Chamadas por dia**, **Máximo de tokens de saída** e os dois preços por milhão de tokens. Um token é um pequeno pedaço de texto. Um **Limite diário em USD** precisa destes preços. Em **Mais opções · idioma, ritmo e orçamento**, o **Orçamento** limita toda a conversa. O painel **Detalhes** mostra as chamadas de hoje, a estimativa de hoje e o tamanho do último pedido e, em algumas CLI, os limites restantes do plano.

Os valores em dólares são estimativas. Antes de enviar, o Tablerond reserva espaço para a resposta completa. Se a utilização for desconhecida, a estimativa mantém-se. Parar um pedido pode não evitar uma cobrança. Defina também um limite junto do fornecedor.

## Planos, tarefas e exportação

Depois de um **Resumo**, **Tarefas** no separador **Conversa** lista os passos acordados. **Guardar PLAN.md** escreve-os no projeto; o Tablerond pergunta antes de substituir um ficheiro existente. **Criar issues no GitHub** usa a CLI do GitHub (`gh`) e pergunta antes de criar o que quer que seja.

**Exportar**, no separador **Conversa**, guarda a conversa como **Transcrição (.md)**, **Página (.html)** ou **Dados (.json)**, e guarda à parte o último resumo ou veredito. Confira o texto exportado antes de o partilhar.

## Rever as alterações propostas

O modo de trabalho está desativado por predefinição. Ative-o em **Definições → Modo de trabalho**. O Claude Code e o Codex CLI podem então editar diretamente um ramo Git separado: escolha **Implementar**, selecione o **Responsável** e acrescente **Instruções (opcional)**. Os perfis de API elegíveis podem pedir as ferramentas do Tablerond numa cópia separada, com ou sem Git.

Enquanto o responsável trabalha e depois, **Alterações** no separador **Conversa** mostra o ramo. **Rever alterações** mostra a comparação completa. **Descarregar todas as diferenças** guarda-a.

- **Manter ramo** guarda uma confirmação no ramo separado.
- **Aplicar à pasta de trabalho** traz as alterações para a sua pasta de trabalho, sem as confirmar.
- **Descartar** elimina as alterações separadas.

Abra **Cópias de trabalho** numa conversa ou no cartão de um membro da equipa. Liste os caminhos relativos dos ficheiros UTF-8 existentes e novos. Selecione em separado os caminhos graváveis e as ferramentas. O Git parte da última confirmação e exclui as edições locais. Confira o destinatário, o pedido e a operação proposta. As verificações seguem regras fixas de texto ou JSON. A compilação cria um ZIP do código-fonte. Reveja todas as páginas da comparação antes de aplicar ou exportar.

Se o Git indicar um problema, inspecione a cópia de trabalho antes de tentar de novo.

## Equipas

Abra **Equipas → Nova equipa**. Escolha um **Arquiteto**, descreva o **Objetivo** e liste os **Critérios de aceitação · um por linha**. Adicione colaboradores com as suas tarefas, ou auditores para uma **Revisão independente**. Uma equipa pode começar **De um debate**: selecione ficheiros UTF-8, decisões e anexos de texto de uma conversa guardada e reveja o material copiado.

Em **Política de equipa**, escolha **O proprietário aprova a equipa** ou **O arquiteto pode contratar**. Comece com uma execução supervisionada. Em **Permissões avançadas, limites e revisão**, liste os caminhos permitidos e quem pode escrever, por exemplo S1. Defina permissões separadas para edições, testes e compilações de ZIP. Dê cópias separadas às tarefas em paralelo. Defina um limite de chamadas comum.

**Verificar preparação** não faz chamadas a modelos. **Pré-visualizar pedido** mostra o texto exato e o destinatário. **Enviar este pedido uma vez** autoriza uma única chamada. **Executar um lote** autoriza vários pedidos com limites de tempo, de paralelismo e de chamadas. Os perfis de API locais e na nuvem partilham os limites diários com as conversas. As ligações CLI não podem trabalhar numa equipa enquanto as suas ações incorporadas não puderem ser isoladas. Antes de um teste de protocolo, confira o destinatário. **Verificar protocolo de ferramentas** usa dados descartáveis e pode custar três chamadas.

Como proprietário, pode usar **Pausa**, **Congelar** um membro ou um ramo, **Convocar uma reunião**, **Devolver para revisão** ou **Aceitar relatório**. Uma pergunta ou sugestão deixa o trabalho entregue como está. Uma orientação reabre as tarefas afetadas. **Alterar mandato** edita a política de uma equipa em curso. Compare os candidatos, explique qualquer alteração aos testes e verifique a versão escolhida. Registe os defeitos confirmados para melhorar as comparações futuras.

**Observador** mostra as tarefas e o histórico de decisões. **Previsão e utilização** separa as estimativas da utilização registada; uma previsão nunca aumenta o limite. **Caixa de entrada** reúne o que precisa da sua atenção. Aceitar o relatório deixa o seu projeto inalterado. Confirme em separado qualquer transferência de ficheiros.

## Registos da equipa e simulação

A aceitação cria um ponto de controlo local. Os pontos de controlo grandes podem ter várias partes. Após um reinício, reveja as tentativas interrompidas e use **Assumir o controlo** antes de retomar. **Nova execução** recomeça após uma aceitação ou uma paragem; **Copiar equipa** inicia uma equipa separada com os mesmos membros.

**Memória da equipa** guarda decisões e competências para execuções posteriores. Em **Pontos de controlo e cópias de segurança**, selecione o que manter. Os pontos de controlo locais não são encriptados. **Descarregar cópia de segurança encriptada** pede uma palavra-passe com pelo menos 12 carateres; guarde-a à parte. As cópias feitas na janela e na página são intercambiáveis. **Importar para um arquivo separado** abre uma cópia sem alterar a equipa ativa.

Na demonstração, **Simulação de equipa**, no separador **Equipas**, percorre uma execução completa com participantes fictícios e sem chamadas a modelos.

## Biblioteca de conversas

O separador **Biblioteca** reúne conversas do Tablerond, do Codex, do Claude Code, do Gemini CLI, do Gemini Apps (uma exportação do Takeout) e do Antigravity. O Tablerond apenas lê as fontes.

**Ligar uma fonte** mostra primeiro uma pré-visualização. Nada é adicionado até selecionar projetos e confirmar. Para cada fonte, escolha como é mantida: **Só índice (ler a fonte quando necessário)**, **Cópia (instantâneo fixo)** ou **Espelho (atualizado, com versões)**. **Desligar** pergunta primeiro; **Ligar novamente** repõe a ligação.

Navegue **Por projeto** ou **Por fonte**. Crie uma **Nova pasta…** e use **Mover para…**, **Fixar**, **Arquivar** ou **Mover para a Reciclagem**. A Reciclagem tem **Restaurar**, **Restaurar tudo** e **Esvaziar a Reciclagem…**. **Detalhes** mostra o projeto, a fonte, as datas, as **Versões** e as **Conversas relacionadas**. As **Sugestões de projetos** e as **Ligações sugeridas para rever** aguardam a sua decisão.

**Pesquisar na biblioteca** encontra palavras com a pesquisa **Exata**. **Por significado** encontra conversas relacionadas mesmo que as palavras sejam diferentes; precisa do modelo local (veja Componentes opcionais). **Ambas** combina as duas. **Atualizar o índice de pesquisa** reconstrói-o.

**Exportar…** guarda uma conversa, pasta, projeto, fonte, resultados de pesquisa ou toda a biblioteca como **Página Web (HTML)**, **Markdown**, **JSON** ou **Arquivo portátil**. **Para** escolhe quanto é incluído: **Eu próprio (tudo)**, **Partilha (só texto visível)** ou **Passagem (texto, decisões, próximo passo)**. Um arquivo portátil pode ter palavra-passe. **Restaurar um arquivo…** verifica primeiro o arquivo e depois restaura em projetos novos ou existentes. Para cópias alteradas, escolha **Manter as minhas**, **Manter ambas** ou **Adicionar como nova versão**. **Anular esta restauração** desfaz-a.

**Continuar no Tablerond…** transforma as conversas selecionadas numa nova conversa em pausa, com a sua próxima pergunta. As mensagens antigas ficam marcadas como histórico e nada é enviado até escrever. **Abrir em…** oferece o original, um ramo ou uma nova conversa com contexto no Codex, no Claude Code, no Antigravity, no Gemini CLI ou no Gemini Apps, conforme o que o cliente suportar. Por predefinição, abre um rascunho por enviar com o contexto pronto a colar; **Enviar como primeiro pedido…** precisa da sua aprovação.

## Componentes opcionais

Algumas funções precisam de software adicional. O Tablerond transfere-o sozinho quando escolhe **Instalar** em **Definições → Componentes opcionais** ou onde uma função o pedir:

- Arquivos protegidos por palavra-passe (cerca de 4 MB);
- Pesquisa por significado, apenas no seu computador (cerca de 500 MB);
- A janela de ambiente de trabalho (Qt) quando executa a partir do código-fonte (cerca de 80 MB); as versões transferidas já a incluem.

Os ficheiros vêm apenas de origens fixadas de antemão e são verificados antes de serem usados. Uma transferência interrompida continua de onde parou, e pode pará-la. **Instalar a partir de uma pasta…** funciona sem internet: execute `python run.py --components` para ver os ficheiros a copiar. **Versão anterior** volta à versão de antes e **Remover** elimina o componente.

## Onde ficam os seus dados

As conversas ficam em `.tablerond/`, dentro do projeto. Exclua essa pasta do Git. Eliminar uma conversa move a sua pasta para `.trash`, no mesmo local. Os rascunhos, as chaves, as definições e as equipas ficam na pasta de dados da aplicação; **Sobre o Tablerond** indica onde está. Mantenha essa pasta privada.

Remover um projeto da lista pára as suas conversas e mantém os ficheiros. Se o Tablerond não conseguir verificar localmente a conversa guardada, ainda pode ler o histórico. Os participantes CLI iniciam novas sessões e a pesquisa na Web fica desativada.

Antes de mover uma cópia portátil para outro computador, feche o Tablerond. Pode ser preciso voltar a introduzir as chaves guardadas. As pastas dos projetos e os modelos viajam em separado.

## Quando algo corre mal

- **Sem resposta** — verifique se há um pedido pendente, uma pausa, um início de sessão por refazer ou um limite atingido.
- **CLI não encontrada** — prima **Procurar novamente** ou escolha o programa com **Procurar…**.
- **Chave indisponível** — desbloqueie o cofre de chaves do sistema e procure novamente. Se necessário, volte a escrever a chave.
- **HTTP 401 ou 403** — verifique o fornecedor, a região e a credencial.
- **HTTP 429** — verifique os limites de frequência e de gastos do seu fornecedor antes de tentar de novo.
- **A janela não arranca** — a versão transferida abre a versão para navegador. A partir do código-fonte, instale a janela de ambiente de trabalho em **Componentes opcionais** ou use `--browser`.
- **Página bloqueada** — volte a abrir o Tablerond a partir do seu iniciador. Mantenha privada a ligação de arranque.
