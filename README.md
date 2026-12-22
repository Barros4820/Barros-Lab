# Barros Lab

Pesquisa de player props da NBA, para uso pessoal.

- **Site:** `index.html`, publicado pelo GitHub Pages.
- **Estatísticas:** `scripts/fetch_stats.py`. Vai buscar ao NBA.com os game logs, as zonas de lançamento, os tipos de lançamento e as defesas. O NBA.com bloqueia o GitHub, por isso corre nos computadores de casa através de `scripts/local_run.py`: ao iniciar sessão e de hora a hora. Recolhe se ainda não houve recolha hoje, ou outra vez depois das 14h (Lisboa) se a de hoje foi de manhã.
- **Instalar num computador:** Windows: `instalar-windows.bat`. Mac: `instalar-mac.command`.
- **Linhas:** `scripts/fetch_lines.py`. Vai buscar as linhas da FanDuel à SharpAPI de 15 em 15 minutos, através do workflow *Linhas FanDuel*. A primeira linha que encontra fica como abertura e a última antes do jogo fica como fecho.
- **22bet:** `scripts/fetch_books.py`, no mesmo workflow. Vai à OddsPapi às 2h30, 6h, 10h, 17h e 22h30 (Lisboa) e até mais 3 vezes por dia quando há lesões ou linhas a mexer (máximo de 8 pedidos por dia).

## Configuração (uma vez)

1. **Chave da SharpAPI:** em Settings → Secrets and variables → Actions → New repository secret, crie `SHARPAPI_KEY` com a sua chave.
2. **Site:** em Settings → Pages → Source, escolha "Deploy from a branch", depois `main` / `(root)`.
3. **Primeira recolha:** em Actions, abra cada workflow e carregue em **Run workflow** para os correr pela primeira vez.

## Registo de todas as projeções (`data/proj/AAAA-MM-DD.json`)

Um ficheiro por dia de jogos, com todas as projeções que têm linha, incluindo as que ficam fora das listas. O robô das linhas guarda três momentos: a 1.ª vez, a 1.ª recolha a 10h ou menos do jogo e a última antes do jogo. As regras e o significado das colunas estão em `scripts/proj_store.mjs`. Os picks das listas continuam à parte, em `data/picks.json`. Sempre que a projeção ou os pesos mudarem, mudar também `PJVER` no `index.html`.

## Top do dia em teste (`rec` e `top` em `data/picks.json`)

Uma vez por dia, na primeira recolha a partir das 14h45 de Lisboa e só se nenhum jogo tiver começado, o robô escolhe até 20 picks com margem positiva, 1 por jogador, em listas paralelas: `m` (vantagem do modelo), `e` (margem na FanDuel, só registada) e `b` (só os que compensam à odd da 22bet). Essa lista não muda mais. Os que só passam a cumprir as regras depois ficam marcados com `nov` e contam à parte. É só para comparar: não muda as listas nem os outros campos dos picks. As regras estão em `scripts/rec_store.mjs`.

Na mesma altura é escolhido o **extra** (`extra` em `data/picks.json`): os picks que só cumprem as regras com o matchup a 50% nos pontos e ressaltos, em vez dos 25% do site. Serve só para comparar os dois pesos; o modelo do site não muda.
