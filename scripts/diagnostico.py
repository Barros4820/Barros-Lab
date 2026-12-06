"""Diagnóstico: mostra o que o NBA.com responde a partir deste computador.
Correr:  python scripts\\diagnostico.py   (Mac: python3 scripts/diagnostico.py)
"""
import requests

try:
    from nba_api.stats.library.http import STATS_HEADERS
except Exception:  # noqa: BLE001
    STATS_HEADERS = {}

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Referer": "https://www.nba.com/", "Origin": "https://www.nba.com", "Accept": "application/json, text/plain, */*"}

TESTS = [
    ("calendario", "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json", UA),
    ("scoreboard", "https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json", UA),
    ("stats (nba_api)", "https://stats.nba.com/stats/leaguegamelog?Counter=0&DateFrom=&DateTo=&Direction=ASC&LeagueID=00&PlayerOrTeam=T&Season=2026-27&SeasonType=Regular+Season&Sorter=DATE", STATS_HEADERS),
    ("stats (browser)", "https://stats.nba.com/stats/leaguegamelog?Counter=0&DateFrom=&DateTo=&Direction=ASC&LeagueID=00&PlayerOrTeam=T&Season=2026-27&SeasonType=Regular+Season&Sorter=DATE", {**UA, "x-nba-stats-origin": "stats", "x-nba-stats-token": "true"}),
]

for name, url, hdr in TESTS:
    print(f"\n=== {name}")
    try:
        r = requests.get(url, headers=hdr, timeout=40)
        print("estado:", r.status_code, "| tipo:", r.headers.get("Content-Type"), "| tamanho:", len(r.content))
        print("início:", r.text[:250].replace("\n", " "))
    except Exception as e:  # noqa: BLE001
        print("erro:", type(e).__name__, str(e)[:250])
input("\nEnter para fechar")
