# Handoff — Barros Lab

## Retomar no fixo (28 dez, noite)
1. `cd %USERPROFILE%\Barros-Lab && git pull` antes de começar. Tudo o que está em baixo já está publicado no `main`; não ficou nada a meio.
2. Hoje mudaram: Radar (Diferença na mesma linha), horas da 22bet, posições, Zonas e Tipos de lançamento, Arquétipos e Rotações. Detalhes em "O que mudou".
3. O que ainda falta confirmar está em "Próximo passo".

## Objetivo
Clone pessoal do PropsMadness/TheLAB para **props de jogadores da NBA**, com um modelo próprio de **projeções** que escolhe overs/unders com valor face às casas (FanDuel como referência, 22bet como casa onde se aposta).

- Site: um único `index.html` estático no GitHub Pages — https://barros4820.github.io/Barros-Lab/
- Repositório público: `Barros4820/Barros-Lab`
- Páginas (separadores no topo, cada uma com hash próprio): Jogadores `#jogadores`, Radar `#radar`, On/Off `#onoff`, Rotações `#rotations`, Arquétipos `#archetypes`, **Projeções `#projecoes`**.

### Recolha de dados
| O quê | Onde corre | Quando |
|---|---|---|
| Estatísticas NBA (jogos, minutos, tracking, defesa) → `stats.json`, `league.json`, `rebch.json`… | PC Windows / Mac do utilizador (`scripts/local_run.py`, faz commit e push sozinho) | Mac: launchd `com.barroslab.stats` ao ligar, ao acordar e de hora a hora; manual: `python3 scripts/local_run.py --force` |
| Linhas FanDuel (SharpAPI) → `lines.json`, `history.json`; lesões → `injuries.json`; **registo de picks → `picks.json`** | GitHub Actions `lines.yml` | cerca de 30 em 30 min, **24h** (cron-job.org) |
| Linhas 22bet (OddsPapi) → `books.json` | dentro do `lines.yml` (`fetch_books.py` decide quando gastar um pedido) | 8h (era 6h até 28 dez), 10h, 12h, 17h, 22h30 e alarmes a partir das 12h; máx. 8/dia e 245/mês. A Betano já não é recolhida |

Comandos de recolha forçada:
- Windows: `cd %USERPROFILE%\Barros-Lab && git pull && python scripts\local_run.py --force`
- Mac: `cd ~/Barros-Lab && git pull && python3 scripts/local_run.py --force` (ou `launchctl kickstart -k gui/$(id -u)/com.barroslab.stats`; log em `~/Barros-Lab/local.log`)

### Regras combinadas com o utilizador
- **Não fazer alterações sem discutir primeiro** e dar opinião honesta (salvo pedido direto ou "avança").
- Antes de adicionar melhorias ao modelo: **testar e reportar** se há mudança significativa.
- Nunca pôr chaves/tokens no chat nem em ficheiros do repo (ficam nos GitHub Secrets `SHARPAPI_KEY`, `ODDSPAPI_KEY` e no header do cron-job.org). Não fazer scraping da Betano/Betclic (usar OddsPapi).
- Respostas em português de Portugal.

## Estado atual
- Projeções a funcionar e publicadas, com **registo de picks e Histórico** ativos desde 21 dez (360 picks a 28 dez). Modelo `PJVER = 2026-12-28a`.
- Modelo atual (`pjProj` em `index.html`):
  - minutos: média ponderada (meia-vida 5 jogos) + minutos extra por colega habitual OUT (por par, encolhido k=6; se for da mesma posição, encolhe para o normal dessa situação em vez de zero: `PJSM`, desde 23 dez; jogos com menos de metade dos minutos normais não contam na comparação) − blowout (−1.5%/ponto de spread acima de 7, para ≥24 min); desde 23 dez (`2026-12-23d`) também uma regressão treinada em 2023-24 a 2025-26 (`pjMinAdj`, `PJMC`), que desconta os jogos em que ele jogou mais por faltar alguém que hoje deve jogar;
  - **role** (`pjRole`, `PJRO`, desde 23 dez): o ritmo de pts/ast/reb é ∝ (bola que os colegas costumam usar)^−g; compara cada jogo passado com o cinco esperado hoje. Cada colega conta pela probabilidade de jogar (`pr` em `pjTeam`): limpo 96%, limpo mas falhou os últimos jogos 50–62%, questionable 50%, doubtful 5%. Testado época a época (2023-24 a 2026-27) e contra 13 dias de linhas: erro da projeção 1.158 → 1.141; o acerto das picks ainda não prova nada;
  - **pontaria** (`PJEF`, `PJEN`, `2026-12-23e`): nos pontos, a role aplica-se aos lançamentos (FGA + 0,44 FTA) e a eficiência é puxada para a da liga (200 a 1,164). Melhora nas 4 épocas e um pouco contra as linhas (1.141 → 1.137). **Não mexer mais no modelo até à revisão de janeiro;**
  - **cincos iniciais** (`scripts/fetch_cincos.py` → `data/cincos/AAAA-MM-DD.json`): esperado e confirmado da NBA, a cada recolha do `lines.yml` (o Mac/PC só como reserva). Na página só mostra "banco"/"titular". Em janeiro: medir quanto acerta o esperado e, se for bom, usar o papel nos minutos (sabendo o cinco real, o erro de quem muda de papel desce de 5.5 para 4.6; `teste-selo/titular.py`);
  - **role nos triplos** (`PJRO.tpm`, `2026-12-25a`): aplicada aos tentados (expoente 0.75, h 0.2, igual nas 4 épocas). Os tentados melhoram em todas as épocas; contra 14 dias de linhas fica neutro. Exceção combinada ao "não mexer até janeiro", que se mantém para o resto. Em janeiro, nos triplos, separar por `PJVER`;
  - **cinco da NBA nos minutos** (`pjCin`, `2026-12-26a`): quem passa do banco a titular ganha minutos e quem vai para o banco perde. Peso 1 no cinco confirmado e 0.5 no esperado (`PJCW`). Usa `data/titulares.json` (`scripts/titulares.py`, corre depois da recolha das estatísticas no `local_run.py`). Aprendido em 2025-26, testado em 2026-27 com o cinco verdadeiro: suplente que sobe a titular com uma estrela fora, erro nos minutos 5.9 → 4.5 (195 casos) e pontos também melhoram; ressaltos, assistências e triplos iguais; nos picks não há diferença provada. O meio peso foi escolhido com trocas simuladas em 26% das equipas (só há dois dias de cincos gravados). `BLpicks()` só responde depois de os cincos carregarem (`CINOK`); sem os ficheiros, a projeção fica igual à de antes. `data/proj` tem a coluna `cin` = minutos que vieram do cinco. Segunda exceção ao "não mexer até janeiro". Em janeiro: medir com cincos reais e tirar se não ajudar.
  - painel **Lineups e Impacto** (`luBox`, só informação): abre com os OUT de hoje já em "Off" se tiverem 300+ min na época (`LUOUT`); diferença face à época a cinzento abaixo de 200 min (`LUDIF`); "Limpar" volta à época. "Off" junta minutos no banco e jogos falhados;
    - Desde 28 dez os valores são nos minutos esperados de hoje (`luMin`: modelo; OUT ou sem linha = média da época), não por 36, e o ritmo com filtros é misturado com o da época (`ooMix`).
  - aviso "7.6 com Dončić e Reaves" (`pjCom`): só informação, não entra na conta (sozinha, essa média erra mais do que a projeção);
  - `data/proj` grava também o modelo de antes (`mu0`, `min0`, `pover0`), para comparar os dois em janeiro;
  - ritmo por minuto ponderado (meia-vida 20) × ritmo do jogo (posses de `league.json`);
  - matchup por posição a **25%**;
  - triplos = tentativas × %3 almofadada `(Σ3PM + 250·0.357)/(Σ3PA + 250)`;
  - assistências = assistências potenciais × conversão almofadada `(Σast + 60·0.549)/(Σpa + 60)`; com colegas habituais OUT que fazem 5+ assistências, +1.5% por cada assistência deles (`mAst`, desde 23 dez);
  - binomial negativa para reb/ast/tpm/ra, normal para pts e combinados;
  - hit chance calibrada para a probabilidade sem margem do mercado: `cal = pm + PJK[mk]·(raw − pm)`, `PJK` = metade de `PJK0={pts:.19,reb:.38,ast:.37,tpm:.55,pra:.05,pr:.13,pa:.13,ra:.38}` (`PJK0` não muda: é o do registo). Mudar `PJVER` sempre que a projeção ou os pesos mudarem.
- Filtros das listas (iguais no registo): margem > 0 (no registo), sem linhas FanDuel suspeitas, sem linhas "role" (|proj − linha| > 40% da linha, linha ≥ 3), **sem margem curta** (|proj − linha| < max(20% da linha, 0.3)).
- **Em teste desde 22 dez** (`scripts/rec_store.mjs`): Top modelo e Top 22bet, escolhidos uma vez por dia a partir das 11h; "novos" à parte; extra com o matchup a 50% nos pontos e ressaltos. Não mudar as regras a meio; rever em meados de janeiro.
- Página mostra abertura vs linha atual, "⏳ por mexer" e botão "Só linhas por mexer".
- Backtest (8842 linhas de fecho, 5 nov–20 dez): acerto ≥60% ≈ 55%; com distância ≥20% ≈ 59%.

## Ficheiros
- `index.html` — todo o site (HTML/CSS/JS). Zonas principais das Projeções: `PJMK`, `PJK`, `pjProj`, `pjAll(allMk)`, `pjShort`, `window.BLpicks` (export para o registo), `pjHist` (Histórico), `pjRow`, `pjCard`, `renderPJ`.
  - Projeções em tabela compacta (prefixo `lx`), Histórico simples (prefixo `lh`).
  - Radar (prefixos `rd`, `rb`, `rm`): `renderHoje` com 5 separadores, `rdGames` (Por jogo), `rdPlayers` (Por jogador), `bestMatchups` (Matchups) , `rdBooks`/`bkDiffs` (22bet vs FanDuel) e `npList`/`rdNp` (Diferença na mesma linha). A projeção vem de `pjAll` (`rdMod`), por isso é igual à da página Projeções. O ✓ (`rdYes`) quer dizer que o modelo dá mais de 50% a esse lado na linha mostrada; não quer dizer que a odd compensa, e uma projeção disparada nunca leva ✓.
  - Zonas e Tipos de lançamento: `renderZones`/`renderAZones` e `renderShots`; o jogador é sempre a época e a defesa segue o Período dos filtros (`S.ftf`: 0 = época, 5, 10, 15). Tipos de jogada (`renderPlayTypes`) só têm época.
  - Arquétipos (prefixo `arc`): `ARCH` tem as categorias e os pesos (uma linha por categoria), `ARAW` os valores da defesa, `renderArc` a página.
  - Rotações (prefixo `rot`): `renderRot` e `rotChart`; os dados vêm de `scripts/fetch_rotations.py` → `data/rotations.json`.
  - On/Off: em "Por jogo" a tabela de baixo mostra o ritmo com os filtros nos minutos que o jogador costuma jogar (`ooRow(a,nm)`); "Min filtros" é a amostra. Logos sempre na versão para fundo escuro (`/D/`). Explicações dentro de `<details class="nt">`.
- `scripts/disp_store.mjs` — regista as projeções disparadas em `picks.json` (`disp`), à parte dos picks, 1 por jogador e dia.
- `scripts/record_picks.mjs` — abre o site num Chrome sem janela (playwright-core, Chrome do runner), lê `window.BLpicks()` e junta em `data/picks.json` (`f` = entrada, `z` = última antes do jogo, `f22`/`z22` = 22bet). Teste local: `CHROME_PATH=/caminho/chrome node scripts/record_picks.mjs`.
- `.github/workflows/lines.yml` — linhas FanDuel + lesões + registo de picks (cron `*/15 * * * *`).
- `scripts/fetch_lines.py` — FanDuel via SharpAPI; escolhe a linha mais equilibrada; histórico `[abertura, fecho, odd over, odd under]` (odds de fecho só desde 21 dez). A abertura só passa para `history.json` quando o jogo começa; antes disso está em `lines.json` (`open`, `open_at`).
- `scripts/fetch_books.py` — 22bet via OddsPapi (`SLOTS`, `decide`); `books.yml` só serve para pedir uma recolha à mão.
- `scripts/fetch_stats.py`, `scripts/local_run.py` — estatísticas (corre no PC/Mac).
- `data/*.json` — dados (`stats.json` só tem as equipas que jogam hoje; `league.json` tem a época toda).
- Backtests (fora do repo, na sessão): `/tmp/bt/eval9.py` … `eval13.py`, snapshots em `/tmp/bt/snap/`. Se se perderem, reconstruir a partir de `league.json` + `history.json` + snapshots de `stats.json` tirados dos commits do git.

## O que mudou (últimos commits)
- **1 jan, aba Volume (`#volume`):** top 5 do dia por posição (C/F/G) em assistências potenciais, rebound chances e 3PA, com L3/L5/L10/Época (abre em L5), linha igual à da lista de Jogadores (`liIn`) e # da defesa sempre do L10. Não entra quem está OUT ou não jogou nos últimos 10 jogos da equipa (`volTop`, `renderVol`). `fetch_stats.py` passou a gravar `tG/tF/tC` em `defense[..].opp` (3PA concedidos por posição, sem pedidos novos); sem eles, usa `fg3a`. Saíram as frases explicativas do Radar, On/Off, Projeções e filtros, a pedido do utilizador: **não voltar a pôr comentários destes no site**.
- **1 jan, recolha das estatísticas ao ligar e ao acordar:** `scripts/agendar.py` agenda o Mac (launchd `StartCalendarInterval`, ao minuto 8: recupera a hora perdida ao acordar) e o Windows (tarefa com gatilho de acordar e `StartWhenAvailable`; o arranque continua na pasta Startup). Corre-se uma vez em cada computador; **falta no fixo:** `cd %USERPROFILE%\Barros-Lab && git pull && python scripts\agendar.py` (Windows por testar). `local_run.py` espera até 3 min pela internet e tem mais um corte às 7h (`CUTOFFS`), porque a recolha das 00h14 contava como a de hoje. `lines.yml` faz `pull --rebase -X theirs` (falhou a 1 jan às 4h por chocar com o Mac em `injuries.json`).
- **31 dez, lesões pelo relatório oficial da NBA:** `scripts/relatorio_nba.py` lê o PDF que a NBA publica às :00, :15, :30 e :45 (por colunas, com `pypdf`) e `fetch_injuries.py` usa-o para o estado de cada jogador no próximo jogo da equipa; a ESPN fica para o texto e para equipas que ainda não entregaram. "Available" sai da lista. Razão: a ESPN deixa o "Out" do jogo anterior (Garland, 31 dez). Teste 15–30 dez, 1 h antes de 113 jogos: "Out" que jogaram 16 → 0. O relatório fica guardado em `injuries.json` (`nba`) e é reutilizado até 6 h se falhar ou se o computador não tiver `pypdf` (Mac/PC). `lesoes.yml`: só lesões e cincos, para correr às :15 e :45 pelo cron-job.org.
- **31 dez, quadro do jogo de hoje (rato na barra "?"):** `nextTip` mostra spread, total, minutos esperados (`pjProj`) e até 8 rankings da defesa no L10, conforme o mercado (`NXR`) e o que o jogador mais usa (tipo de lançamento, zonas, zonas de assistência, jogada). Em Pontos, Pts+Reb e Pts+Ast mostra as 2 jogadas de onde ele marca mais, "(Jogador 17%)" = parte dos pontos dele; são da época (a NBA não dá L10), apesar do título L10. Em Assistências não há jogadas: mostra as 2 zonas para onde ele mais assiste, com a % dele (época) e a defesa em L10. Nos combinados a posição vem em separado, e em Triplos e 1.º período não há, porque a recolha só traz L10 por posição de pontos, ressaltos e assistências. Lances livres fora dos filtros do Adversário e da pesquisa.
- **30 dez, Tipos de lançamento em L5/L10/L15 somados jogo a jogo:** a NBA por vezes conta o jogo de ontem sem ter ainda os lançamentos (o L10 estava errado em 24 de 32 recolhas, 21–30 dez, com o ranking até 10 lugares ao lado). `scripts/tipos_dia.py` guarda cada dia em `data/tipos.json` (3 pedidos à NBA por dia novo) só depois de os lançamentos baterem certo com a ficha; se o de ontem ainda faltar, usa os n jogos completos anteriores. A divisão 2/3 pontos vem da NBA até haver 15 jogos por equipa com triplos tentados (fim de janeiro); aí os 9 pedidos antigos param sozinhos. Época, projeções e `PJVER` iguais.
- **30 dez, 22bet repete sozinha:** se uma recolha perde 30% ou mais (e 60+) das linhas de jogos por começar, `fetch_books.py` marca `_rep` em `books.json` e repete uma só vez na corrida seguinte (cerca de 30 min), sem gastar os pedidos das horas fixas que faltam. No histórico de 20 a 30 dez só disparava a 29 dez às 10h (menos 52%; a maior quebra normal foi 17%).
- **29 dez, Sem B2B:** novo split (nem 1.º nem 2.º jogo de um B2B); os três de B2B excluem-se entre si. `markB2B` conta o jogo de hoje e, na época passada, os jogos em que o jogador descansou (vistos pelos colegas). No gráfico, "Linha azul" passou a "Estatística extra".
- **29 dez, quadro do jogo (rato por cima da barra):** OREB e DREB nos mercados com ressaltos, Usage em todos, faltas do 1.º período "3 (0)" e "Ganhou por / Perdeu por". `fetch_stats.py` grava `or` (ressaltos ofensivos) em cada linha, `prev[18]` na época passada e `q1[6]` (faltas do 1.º período); sem esses campos o quadro só não mostra a linha.
- **29 dez, Período e Tipos de jogada:** o Período (Filtros → Adversário) muda também a defesa nas Zonas e nos Tipos de lançamento, com "(L10)" no título, como o PropsMadness; abre na época; saíram os botões Defesa e Jogador por baixo do campo. Zonas de assistência não têm L15 (ficam na época, sem marca). Tipos de jogada em barras: comprimento = pontos do jogador, cor = ranking da defesa (5 cores), Matchup na linha do título.
- **28 dez, Rotações:** próximo jogo à frente do título e botões H2H (jogos desta época entre as duas equipas), que mostram as rotações das duas. `fetch_rotations.py` grava também `next` (próximo jogo e H2H de cada equipa) e `moved` (quem já jogou por outra equipa depois: linha apagada e ⇄ com aviso; só marca depois do primeiro jogo na equipa nova).
- **28 dez, Arquétipos:** abre no 1v1 Defense; topo numa linha (tipo + Época/L10), sem menu lateral, sem exemplos; nomes em inglês; novos 3PT Shooter (50% C&S, 25% cantos, 25% acima do arco) e Playmaker (40% assistências concedidas, 30% AST%, 30% C&S). Teste 11 nov a 27 dez (nota alta contra baixa): nenhuma categoria bateu a linha de fecho; Ressaltador (+0.9%) e Rim Finisher (semelhança 0.84 com o Paint Creator, só 8 jogadores) ficaram de fora.
- 28 dez — Tipos de lançamento: sem botões, sempre a época no jogador e na defesa (em 4 datas de nov/dez previu melhor os 10 dias seguintes do que cerca de 10 jogos: erro da defesa 3.65 contra 4.08 pts/j, jogador 9.1 contra 9.9 pontos percentuais); os pontos sofridos por jogo passam a dividir pelos jogos que a NBA contou (`GP`), porque os últimos podem ainda faltar. Zonas: filtros por baixo (Defesa, Jogador), abrem em L10 por escolha do utilizador (no teste com os lançamentos da época, a Época bate o L10 por cerca de 1%), sem o botão FG%/Cestos.
- 28 dez — 22bet: a recolha das 6h passou para as 8h (às 6h só havia cerca de 75% das linhas).
- 28 dez — Zonas: botões mais justos; Jogador/Matchup/Defesa adv. centrados por cima do campo.
- 28 dez — Posições: mais 39 titulares corrigidos em `POS_FIX` pela posição em que começam os jogos (70% ou mais dos jogos e 3 dos últimos 5). `PJVER` passa a `2026-12-28a`. As posições novas só entram na recolha de estatísticas seguinte, por isso as projeções da noite de 28 dez já levam a versão nova mas ainda as posições antigas: em janeiro comparar só a partir de 29 dez. Ficam como a NBA os lista, por escolha do utilizador: Jaylen Brown G; Brandon Miller, Avdija, Dybantsa e Danny Wolf F. Teste da época (718 jogos): pontos melhoram um pouco, ressaltos pioram um pouco.
- 28 dez — Posições: Evan Mobley passa de C para F em `POS_FIX` (titular a PF ao lado do Jarrett Allen). Entra na recolha de estatísticas seguinte; muda a defesa por posição e as projeções dele.
- 28 dez — Radar, separador **Diferença na mesma linha** (`npList`, `rdNp`, `NPMIN=.1`): over direto e N+ da 22bet na mesma linha com 0.10 ou mais de diferença na odd, para qualquer dos lados. Só informação.
- 28 dez — 22bet "N ou mais": `fetch_books.py` guarda em `books.json` → `22bet.ms` os `Player X` com resultados `7+` (7+ = over 6.5, só over; odds 1.20–7.00), sem pedidos extra. No site: `msAll`, `msAt`, `bkBest` (o N+ substitui o over direto quando paga mais; sem linha direta só entra na mesma linha da FanDuel), `m22`/`pjO` nas Projeções. **O registo do robô não os usa** (`bkLine` e `b22` intactos): Top 22bet só com linhas diretas até à revisão de janeiro.
- `116414f`… `eb0d2ea` — página Projeções, minutos ponderados, lesões por par, minutos editáveis, blowout, ritmo, binomial negativa.
- `b982187` — matchup 25%, triplos por tentativas, assistências por potenciais, recalibração, abertura e "⏳ por mexer".
- `364cf07` — fora das listas as linhas com margem curta.
- `5c17c89` — registo de picks (`picks.json`) e botão 📒 Histórico.
- `b06d85b` — acerto na entrada, na abertura e no fecho; lucro no fecho.
- `81f5513` / `38ee023` — linha e odd da 22bet no registo e no Histórico (Betano retirada do registo).
- `61109f2` — abertura visível antes do jogo (lida de `lines.json`).
- `73cbc24` — recolha de linhas FanDuel 24h.

## Tentativas falhadas (testadas e não melhoram)
- Matchup a 50% (0% ≈ 25% > 50%).
- Minutos do colega OUT, testado a 23 dez: usar os jogos da época passada sem ele não ajuda; passar minutos também a outras posições não é melhor do que só à mesma posição (esta ficou no modelo).
- Testado a 23 dez: mais ressaltos por minuto quando falta um ressaltador (efeito de 2–6% em 2025-26, não confirmado em 2026-27) e aviso "sem X, média Y" contra a pick (as picks com aviso acertaram mais, 62.8% em 43, por isso não foi posto; rever em janeiro).
- Redistribuição genérica de minutos por lesão e "usage boost" (pioram); filtro de minutos mínimos (piora).
- Testadas a 22 dez contra 7151 linhas de fecho, sem melhoria clara: época passada no ritmo, minutos por regressão, total esperado da equipa, probabilidades pelos erros passados. A vigiar: unders do modelo com spread ≥10 (20-8, só 10 jogos).
- Ressaltos por rebound chances × conversão (pior do que o ritmo normal).
- Back-to-back: titulares não perdem minutos; somar minutos a suplentes no B2B não melhora. Casa/fora sem efeito útil.
- Distribuição assimétrica (binomial negativa) nos pontos e combinados (pior em acerto e log-loss).
- Baixar o corte das linhas "role" para 30% (fica igual/pior). As linhas >40% até acertaram mais no teste, mas são poucas e o teste é otimista (sabe quem não jogou).
- Distância mínima de 15% (quase não muda); 20% é que funciona.
- Viés para o under na NBA: não existe em geral (50.9%); só ressaltos 53.5% (no limite do vig).
- Score de matchup da tabela Matchups: nenhuma versão bate as linhas de fecho.
- 22bet: faltam props porque o feed às vezes não traz um jogo inteiro (ex.: MIL@SAS a 21 dez) e a 22bet tem menos mercados por jogador. O utilizador **não quis** recolha extra às 23h45 nem diagnóstico por jogo.

## Próximo passo
**A confirmar (29 dez):**
1. Primeira recolha de estatísticas com o código novo (por volta das 00h15): posições novas (Mobley F), rankings dos Tipos de lançamento com o `GP` da NBA, e `next`/`moved` nas Rotações.
2. Primeira recolha da 22bet às 8h.

**Meados de janeiro (não mudar o modelo nem as regras antes):**
1. Comparar o modelo atual com o de antes (`mu0`, `min0`, `pover0` em `data/proj`), por `PJVER`; `2026-12-26a` contra `2026-12-28a` só a partir de 29 dez.
2. Cinco da NBA: quanto acerta o esperado face ao confirmado, e se `cin` ajuda nos minutos.
3. Posições: repetir o teste (os ressaltos pioraram um pouco; talvez usar só nos pontos).
4. Top modelo, Top 22bet e extra com o matchup a 50%; ver também se os N+ devem entrar no Top 22bet.
5. Regra dos 40%, unders com spread ≥10, e CLV e acerto na entrada, na abertura e no fecho.
6. Recalibrar `PJK` com as odds de fecho guardadas. Treino mensal automático a 22 de janeiro (`treino.yml`, relatório numa Issue).

**Parado por decisão do utilizador:** avisos de lesões, futebol, aviso de mudança de defesa.

## Testes de 26 dez
- Modelo contra a média dos últimos 10 jogos, linhas FanDuel de 7–25 dez: lado certo 53.6% vs 50.4% no fecho e 54.3% vs 51.5% 8h antes. O erro é igual ao da linha da FanDuel.
- Nos testes de lesões usar sempre o relatório que havia à hora (histórico de `data/injuries.json` no git, desde 6 dez). Saber quem jogou infla os resultados de 8h antes (20%+ da linha: 59.7% → 62.2%), no fecho quase nada.
- `league.json` pode ter jogos a meio (recolha de noite): tirar dos testes as equipas com menos de 230 minutos.
- O erro não desce com mais jogos na época (3 épocas).
- **Regra das tendências:** escrever o padrão antes de o confirmar; confirmar em ~100 picks novos; usar só com 64% ou mais; dizer quantas coisas se experimentaram e ter uma razão. Dividir ao meio os dias que já temos não chega. Unders com spread ≥10 (modelo atual, fecho): 14-1 até 20 dez, 11-5 de 21 a 25 dez; continuar só a vigiar.
