Quero que você construa um programa completo chamado Vagalume. Antes de escrever código, me apresente a arquitetura proposta e as escolhas de stack, e só depois implemente. Trabalhe de forma incremental e testável.
Objetivo: um buscador de vagas de tecnologia com interface web, que roda buscas com base em parâmetros e filtros do usuário, salva histórico, deduplica resultados e notifica via Telegram e Discord. Deve funcionar em dois modos: sob demanda (manual) e agendado (recorrente).
Sobre a interface e a arquitetura — importante:

Este é o começo de um produto que vai ganhar novas features com o tempo. Projete pensando em evolução: separe backend e frontend com uma API bem definida (REST ou GraphQL — sugira e justifique). O frontend consome essa API.
A lógica de negócio (busca, deduplicação, notificação, agendamento) deve ficar em uma camada de serviço independente da interface, para que amanhã eu possa ter web, CLI, ou o próprio bot chamando a mesma lógica sem reescrever nada.
Sugira a stack de frontend (recomendo algo moderno e sustentável, ex.: React) e justifique. A interface deve ser limpa e responsiva, mas o foco inicial é funcionalidade sólida, não polimento visual excessivo.
Deixe a estrutura de rotas/telas extensível para adicionar features futuras sem retrabalho.
|
Telas mínimas da interface (v1):

Criar/editar uma busca (parâmetros + filtros + configuração de agendamento).
Listar buscas salvas, com ações: rodar agora, pausar/ativar agendamento, editar, remover.
Histórico de vagas encontradas, com filtro e busca.
Configurações do usuário (tokens de Telegram e webhook do Discord).

Modos de execução (requisito central):

Manual: o usuário dispara uma busca pela interface e vê os resultados.
Agendado: o usuário configura buscas recorrentes com intervalo definido por ele (aceite intervalos simples e expressões cron). Cada busca salva pode ter seu próprio agendamento; o usuário pode ativar/pausar/remover.
Os dois modos compartilham a mesma lógica de busca, deduplicação e notificação — não duplique código. O agendador apenas invoca o mesmo fluxo da execução manual.
O agendamento deve sobreviver a reinícios (persistido no banco, recarregado no startup). Use um agendador robusto (ex.: APScheduler) com persistência de jobs.

Parâmetros de busca:

Cargo/stack livre em texto (ex.: "Engenheiro de Dados", "Desenvolvedor Backend Node.js").
Palavras-chave adicionais e palavras a excluir.

Filtros:

Modelo de trabalho: presencial, híbrido, home office (multi-seleção).
Localização: Brasil, global, ou ambos.
Senioridade: júnior, pleno, sênior, staff/principal (multi-seleção).
Estrutura de filtros extensível (faixa salarial, idioma etc. no futuro).

Fontes de busca — ler com atenção:

Priorize fontes com acesso programático e estável: SerpAPI (para varrer o Google), Adzuna, Jooble, feeds RSS de job boards e APIs quando existirem.
LinkedIn: implemente como "melhor esforço" via SerpAPI/busca no Google (site:linkedin.com/jobs), deixando claro no código que scraping direto é instável, mas tente buscar soluções boas em relação ao linkedin, pois será o principal site de buscas de empregos.
Fontes plugáveis (interface comum), para ativar/desativar e adicionar novas. Chaves de API sempre por variáveis de ambiente.

Deduplicação (crítico):

Toda vaga já enviada deve ser persistida. NUNCA salvar ou notificar a mesma vaga duas vezes — especialmente no modo agendado, onde a busca roda repetidamente e só deve notificar o que for novo desde a última execução.
ID estável por vaga (hash de empresa + título + URL normalizada), checado no banco antes de salvar/enviar.

Histórico e notificações — cada item deve conter:

Link, nome da empresa, título da vaga e descrição resumida (2–3 frases; resuma se a fonte trouxer texto longo).

Notificações:

Telegram (Bot API) e Discord (webhook), configuráveis pelo usuário.
Mensagens formatadas com link clicável; agrupe/pagine se houver muitas vagas novas.
Retry e log em falhas de envio, sem travar o fluxo.
No modo agendado, não notifique quando não houver nada novo (ou permita um resumo silencioso configurável).

Persistência (recomendo PostgreSQL, dado que vai evoluir; justifique se preferir outra):

Tabelas para: buscas salvas (parâmetros, filtros, agendamento), vagas já vistas/enviadas, configuração do usuário.
Considere já modelar pensando em múltiplos usuários no futuro, mesmo que a v1 seja single-user.

Requisitos técnicos:

Sugira linguagem do backend (recomendo Python) e justifique.
Código modular: camada de API, camada de serviço/domínio, camada de dados, integrações (fontes e notificações) bem separadas.
Tratamento de erros, logging, rate limiting e respeito a robots.txt onde aplicável.
README com instalação, variáveis de ambiente, como configurar os bots e como rodar backend + frontend.
Testes para deduplicação, filtros e criação/carregamento de agendamentos.

Comece me mostrando a arquitetura e a estrutura de pastas (backend e frontend). Depois implemente por partes, explicando cada decisão.