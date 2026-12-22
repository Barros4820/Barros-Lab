# Guia "Como ler o consenso das casas nos props da NBA" (DCRACKS): resumo para o Barros Lab

> Resumo em português de um guia de 8 páginas, em espanhol, da DCRACKS (@danicrack18_, 21 dez 2026), enviado em fotos. Está escrito por palavras minhas e só com o que interessa para o modelo de projeções do Barros Lab. No fim há a ligação ao nosso modelo e as perguntas para o Claude Code.

---

## 1. A linha e o preço
- Um prop tem duas partes: a **linha** (o que o jogador tem de fazer) e a **odd** (quanto pagam, incluindo a unidade apostada).
- **Exemplo:** várias casas dão over 30.5 pontos a 1.80; uma casa local dá over 28.5 a 1.85.
  - Para o over 30.5 ganhar são precisos 31 pontos; para o over 28.5 bastam 29.
  - Se o jogador fizer 29 ou 30 pontos, uma aposta ganha e a outra perde.
- A odd 1.85 só dá lucro a longo prazo se acertar mais de 1/1.85 ≈ **54.05%** das vezes.
- A pergunta certa não é "qual é a melhor linha", é "com que frequência é que o jogador chega aos 29?".

## 2. Fontes de referência (as casas "sharp")
- **Ordem de consulta do autor:** FanDuel, Novig (uma bolsa entre utilizadores: olha para o preço, o volume disponível e as comissões), DraftKings, Circa Sports e Pinnacle.
- Em cada casa que tem a linha, recolhe a odd do **over e do under**.
- PrizePicks serve só para contrastar a linha. Não entra no preço, porque o multiplicador depende da combinação de seleções e do formato.
- **Regra importante:** a casa que estás a avaliar **não entra no consenso**. Se entrar, o próprio preço dela influencia a referência com que a medes.
- Antes de comparar, confirmar que é o mesmo jogador, o mesmo jogo, a mesma estatística, o mesmo período e a mesma hora.

## 3. Detetar quem se mexeu (notícias de lesões)
- **Sequência hipotética:** 17:00 sai no relatório da NBA a baixa do principal marcador; 17:03 as casas de referência mexem a linha do colega para 30.5; 17:05 o comparador ainda mostra 28.5 na casa local.
- Se a casa local ainda oferecer 28.5, ver o preço. Se ao abrir já pedir 30.5, a diferença desapareceu.
- **O que guardar:** a hora do relatório oficial, a primeira mudança vista em cada fonte, a hora em que se confirmou a oferta local e as suspensões de mercados.
- Para afirmar que uma casa é mais lenta, é preciso repetir a comparação em muitas notícias e com o mesmo relógio.

## 4. Construir o consenso
- **Linha de consenso:** ordenar as linhas principais das casas e usar a **mediana**, para uma casa isolada pesar menos.
  - Exemplo: 29.5, 30.5, 30.5 dá 30.5.
  - Com número par, a média dos dois do meio (29.5 e 30.5 dá 30), mesmo que nenhuma casa tenha essa linha.
- **Preço de consenso para uma linha concreta (ex.: over 28.5):** procurar essa linha alternativa em cada referência.
  - O autor exige **pelo menos 3 casas com as duas odds nessa linha exata**.
  - Sem isso, deixa o alerta pendente, porque o preço de chegar a 31 não diz quanto vale chegar a 29.
  - Também verifica como cada casa trata o prolongamento, um jogador que não joga e uma saída por lesão.

## 5. Tirar a margem (método proporcional)
- Converter as odds de cada casa em probabilidades. A soma dos inversos passa de 100%, e essa diferença é a margem.
- **Proporcional:** P(over) = (1/odd over) ÷ (1/odd over + 1/odd under).
- **Versão curta** para mercados com dois resultados: P(over) = odd under ÷ (odd over + odd under).
- **Exemplo:**

| Casa | Over | Under | P(over) |
|---|---|---|---|
| A | 1.75 | 2.05 | 53.95% |
| B | 1.71 | 2.09 | 55.00% |
| C | 1.67 | 2.13 | 56.05% |

- O consenso é a **mediana das probabilidades sem margem**: 55%, o que dá uma odd justa de 1/0.55 ≈ 1.82.

## 6. Valor esperado
- Ponto de equilíbrio = 1 ÷ odd (1.85 → 54.05%).
- VE por unidade = probabilidade × odd − 1.
- Com 55%: a 1.85 dá **+1.75%**; a 1.80 dá −1.00%; a 1.75 dá −3.75%.
- Se a probabilidade real for 53%, até a 1.85 o VE é −1.95%. Pequenos erros na estimativa apagam a vantagem.

## 7. Caso real: pontos de Zach LaVine (25 out 2026, Memphis em Sacramento, captura da OddsPapi às 11:12 de Colômbia)

| Fonte | Over 20.5 | Under 20.5 | P(over) |
|---|---|---|---|
| FanDuel | 1.893 | 1.847 | 49.39% |
| DraftKings | 1.833 | 1.943 | 51.46% |
| Pinnacle | 1.885 | 1.855 | 49.60% |

- A mediana é **49.60%**, o que dá uma odd justa de ≈ 2.02. A Circa não tinha preços nessa captura. Novig e PrizePicks também mostravam 20.5, mas só serviram para confirmar a linha.
- A RushBet (casa local) dava over 20.5 a ≈ 1.82 (−122). Isso exige ≈ 54.95%, e o VE era **−9.75%** pelo consenso. O autor não apostava.
- O LaVine fez 37 pontos (40 min, 25 lançamentos, 8/8 em lances livres). **Lição:** uma aposta pode ganhar mesmo quando o preço era mau.

## 8. Quando falta uma linha: ressaltos de Domantas Sabonis
- FanDuel, Novig e Pinnacle tinham 13.5; DraftKings e RushBet tinham 14.5 (RushBet over 14.5 a 2.05).
- Para avaliar o 14.5 é preciso estimar a probabilidade de ele fazer **exatamente 14**, que é o ponto entre as duas linhas.
- Só a DraftKings tinha 14.5 entre as referências. Sem 3 pares de preços comparáveis, o alerta fica pendente.
- **Ressaltos potenciais (tracking da NBA):** uma oportunidade de ressalto conta quando o jogador é o mais próximo da bola em algum momento entre a bola sair do aro e alguém a agarrar.
  - Sabonis teve 22 oportunidades e 15 ressaltos (5 ofensivos e 10 defensivos) em 34:34.
- **Sugestão:** comparar as oportunidades por minuto quando joga como único poste e quando joga com outro interior; ver quem ocupa a zona e quantos lançamentos o adversário costuma falhar. Separar duas perguntas: quantas bolas vai ter perto e que proporção costuma agarrar nesse papel.

## 9. Assistências: Ty Jerome (mesmo jogo)

| Fonte | Over 6.5 | Under 6.5 | P(over) |
|---|---|---|---|
| FanDuel | 2.100 | 1.680 | 44.45% |
| DraftKings | 2.060 | 1.719 | 45.49% |
| Pinnacle | 2.020 | 1.735 | 46.21% |

- O consenso é 45.49%. A RushBet pagava 2.23, o que exige 44.84%: são só +0.65 pontos percentuais.
- Se a odd descer de 2.23 para 2.18, o VE passa de +1.45% para −0.82%. **Vantagens pequenas são muito sensíveis ao preço e aos minutos previstos.**
- **Assistências potenciais (tracking):** o colega recebe o passe e lança com 0 ou 1 drible, entre ou não.
  - Ty Jerome: 14 potenciais e 7 assistências oficiais.
- Antes de projetar assistências: quanto tempo dirige o ataque, a quem passa a bola e que lançadores vão estar disponíveis.
- **Atenção às fontes:** o ficheiro de tracking mostrava 6 assistências e a ficha oficial deu 7. Usar o tracking para as oportunidades e a ficha oficial para o resultado. Ver também a fonte e o prazo de correção de cada casa.

## 10. Testar a vantagem
- Três exemplos do mesmo jogo não provam nada. É preciso repetir em jogos novos e **guardar também os alertas descartados**.
- **O que registar em cada linha:**

| Dado | O que guardar |
|---|---|
| Mercado | Jogador, linha e lado |
| Momento | Data e hora da captura |
| Consenso | Fontes e as duas odds |
| Oferta | Preço local confirmado |
| Fecho | Preço na mesma linha |
| Resultado | Acerto, falha ou anulação |

- **CLV:** registaste over 28.5 a 1.85 e, no fecho, a mesma linha pagava 1.70. Apanhaste um preço melhor. Se no fecho só houver 30.5, procurar o 28.5 alternativo.
- **Agregar** por mercado e por casa, medir o saldo simulado e verificar **quantas vezes se cumpriu cada faixa de probabilidade** (calibração).
- **Teste honesto:** fixar as regras antes de começar. Se mudarem, avaliar a versão nova com outros jogos.

## 11. Antes de decidir (lista de verificação)
1. É o mesmo jogador, jogo, período e critério de liquidação?
2. A odd continua disponível na casa local depois da última notícia?
3. Tenho over e under de três referências para essa linha exata?
4. O preço continua a fazer sentido se a minha estimativa estiver um pouco errada?
5. Os minutos e as oportunidades do jogador justificam o que vejo no mercado?

---

## Ligação ao Barros Lab (o que já temos e o que falta)

| Ideia do guia | Barros Lab hoje |
|---|---|
| Consenso de várias casas, sem margem (mediana) | ❌ Só FanDuel sem margem (`pm` em `pjProj`, calibração `cal = pm + PJK·(raw − pm)`) |
| Excluir do consenso a casa avaliada | ❌ A margem na FanDuel é medida contra a própria FanDuel |
| Avaliar o preço **na linha exata** da casa local | ⚠️ O pick é escolhido pela linha da FanDuel e depois contado na 22bet, mesmo que a linha da 22bet seja outra |
| Tirar a margem proporcionalmente | ✅ |
| Assistências potenciais × conversão | ✅ (testado, melhorou) |
| Ressaltos potenciais × conversão | ❌ Testado e piorou; o guia sugere separar por papel (único poste vs dois interiores), o que não testámos |
| Registo com entrada, fecho, CLV e resultado | ✅ `data/picks.json` + 📒 Histórico |
| Guardar também os alertas descartados | ❌ Margem curta e linhas "role" não são registadas |
| Calibração por faixa de probabilidade | ❌ Falta no Histórico |
| Casas lentas depois de notícias de lesões | ⚠️ Temos lesões de 15 em 15 min e a 22bet só 5×/dia; o selo "🩹 colega OUT" está por fazer (campo `om` já registado) |

## Perguntas para o Claude Code
1. **Consenso:** a OddsPapi (que já usamos para a 22bet) tem props da NBA da Pinnacle e da DraftKings? Quanto custa em pedidos recolhê-las nas mesmas horas da 22bet? Proposta: recolher 1–2 semanas sem mudar o site e depois testar no backtest se calibrar contra a mediana das casas sem margem (sem a casa avaliada) melhora o acerto e o CLV face a só a FanDuel.
2. **22bet na linha dela:** usar a distribuição do modelo para calcular a probabilidade e o VE **na linha e na odd da 22bet**, em vez de herdar o pick da linha da FanDuel. Aplicar no "Top 22bet" e no Histórico.
3. **Calibração:** acrescentar ao Histórico uma tabela por faixas da hit chance (50–55, 55–60, 60–65, 65%+) com o acerto real.
4. **Descartados:** registar em `picks.json`, com uma marca, os picks cortados por margem curta e por "role", fora das listas, para validar os cortes com jogos novos.
5. **Ressaltos por papel:** testar no backtest os ressaltos potenciais por minuto separados por "único poste" vs "com outro interior" (com colegas em campo/fora), já que a versão simples piorou.
6. **Lesões e casas lentas:** quando um jogador passa a OUT, comparar a linha atual da FanDuel com a última da 22bet para os colegas e marcar os casos em que a 22bet ainda não ajustou.

Regras do projeto: discutir antes de alterar, testar no backtest e reportar antes de adicionar. Ver `handoff.md` no repositório.
