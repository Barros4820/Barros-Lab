# Props Lab

Pesquisa de player props da NBA, para uso pessoal.

- **Site:** `index.html`, publicado pelo GitHub Pages.
- **Estatísticas:** `scripts/fetch_stats.py`. Vai buscar ao NBA.com os game logs, as zonas de lançamento, os tipos de lançamento e as defesas. Corre todos os dias através do workflow *Estatisticas NBA*.
- **Linhas:** `scripts/fetch_lines.py`. Vai buscar as linhas da FanDuel à SharpAPI de 15 em 15 minutos, através do workflow *Linhas FanDuel*. A primeira linha que encontra fica como abertura e a última antes do jogo fica como fecho.

## Configuração (uma vez)

1. **Chave da SharpAPI:** em Settings → Secrets and variables → Actions → New repository secret, crie `SHARPAPI_KEY` com a sua chave.
2. **Site:** em Settings → Pages → Source, escolha "Deploy from a branch", depois `main` / `(root)`.
3. **Primeira recolha:** em Actions, abra cada workflow e carregue em **Run workflow** para os correr pela primeira vez.

Se o NBA.com bloquear o GitHub (o workflow *Estatisticas NBA* falha com timeout), corra a recolha no seu computador:

```
pip install -r requirements.txt
python scripts/fetch_stats.py
```

Depois faça commit de `data/stats.json`.
