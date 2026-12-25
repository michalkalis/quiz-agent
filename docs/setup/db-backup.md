# Záloha a obnova quiz-pack-db (#193 — spevnenie pred betou, úloha 193.4)

Prod databáza je Postgres 17 na Hetzner serveri `trubbo-prod` a drží celý prod stav: otázky, objednávky, účty a prihlásenie, analytiku, hodnotenia. Názov `quiz-pack-db` v zálohách je historický. Tento dokument popisuje zálohy mimo servera.

## Ako to beží

- Každú noc o 02:17 UTC beží workflow `backup.yml` v **súkromnom** repe [michalkalis/quiz-agent-db-backups](https://github.com/michalkalis/quiz-agent-db-backups). Súkromné preto, lebo artefakty a releasy verejného monorepa si môže stiahnuť ktokoľvek s GitHub účtom.
- Workflow spustí `infra/quiz-pack-db/backup.sh` z `main` tohto monorepa. Skript cez SSH kľúč zamknutý na `infra/hetzner/backup-ssh.sh` spustí na serveri `pg_dump` (custom formát) a výstup hneď tam zašifruje `openssl cms` (AES-256) na verejný certifikát. Zo servera odchádza len šifrovaný text.
- Výsledok sa uloží ako release `db-<dátum>` (súbor `quiz-pack-db-<dátum>.dump.cms`, ~35 MB v októbri 2026). Drží sa najnovších 30, staré sa mažú až po úspešnom nahratí novej.
- Zlyhaný beh = e-mail od GitHubu vlastníkovi repa. Beh zlyhá aj vtedy, keď je disk servera zaplnený na 80 % a viac (záloha sa aj tak nahrá).

Tajomstvá v súkromnom repe:

| Názov | Druh | Čo to je |
|---|---|---|
| `HETZNER_BACKUP_SSH_KEY` | secret | SSH kľúč pre server, zamknutý na `backup-ssh.sh` (len šifrovaný dump, zaplnenie disku, base backup). |
| `BACKUP_CERT_B64` | variable | Verejný certifikát (base64 PEM), `CN=quiz-pack-db-backup`. Nie je tajný. Na šifrovanie sa používa kópia na serveri (`~/trubbo/backup-cert.pem`). |

**Súkromný kľúč** (`backup-private-key.pem`) už nie je ako súbor na disku. Kópie:
- macOS login Keychain, položka `quiz-pack-db backup key (base64 PEM)`. Obnova do súboru: `security find-generic-password -s 'quiz-pack-db backup key (base64 PEM)' -w | base64 -d > key.pem && chmod 600 key.pem` (po obnove `key.pem` zmazať).
- GitHub secret `BACKUP_DECRYPT_KEY_PEM` (a `BACKUP_CERT_PEM`) v súkromnom repe, len na zápis. Použiteľný iba cez workflow v tom repe (verify workflow nižšie, alebo obnova spustená v Actions).

Bez kľúča sa žiadna záloha nedá obnoviť; kto má kľúč a prístup k repu, prečíta celú databázu.

**Týždenná kontrola** (workflow `quiz-pack-db backup verify`, pondelky 05:43 UTC + ručne): stiahne najnovšiu zálohu, dešifruje ju secretom `BACKUP_DECRYPT_KEY_PEM`, spustí `pg_restore --list` (postgres 17) a overí, že tabuľka `questions` je v dumpe. Vypisuje len počty. Zlyhanie = e-mail od GitHubu; znamená, že záloha alebo secret kópia kľúča je pokazená.

Sessions, hodnotenia, cache prekladov a stav upozornení quiz-agentu sú od #207.20 v Postgrese, takže ich záloha je súčasťou tohto dumpu. Staré SQLite súbory z volume `quiz-agent-api` boli 2026-10-16 jednorazovo skopírované do Postgresu; volume bol 2026-10-19 zmazaný po kontrole, že v Postgrese aj R2 je všetko (krok 6 návrhu odolnosti).

## Obnova k ľubovoľnému okamihu (PITR, #207.20, od 2026-10-16)

Druhá vrstva vedľa nočného dumpu: Postgres (barman-cloud v našom obraze) posiela každý WAL segment do súkromného R2 bucketu `quiz-pack-db-wal` (firemný Cloudflare účet hello@missinghue.com, jurisdikcia EÚ). Segment sa uzavrie najneskôr každých 300 s, takže strata pri havárii je ≤ ~5 min (RPO). Plná záloha (base backup) raz za 24 h, drží sa 7 dní: obnoviť sa dá ktorákoľvek sekunda za posledných 7 dní.

- **Stráž** (quiz-agent ops watch, `app/monitoring/wal_watch.py`): e-mail pri zlyhaní archivácie alebo keď 15 min nič neodišlo, pri `pg_wal` > 500 MB; pri > 1,5 GB sama vypne archiváciu (`archive_command = '/bin/true'`), aby sa disk nezaplnil, a pošle „PITR gap“.
- **Týždenná skúška obnovy:** workflow `quiz-pack-db PITR restore verify` v súkromnom repe (pondelky 06:17 UTC + ručne). Obnoví najnovšiu base + celý WAL bežným barman-cloud do Postgres 17 + pgvector a overí, že posledný heartbeat workera je ≤ 10 min pred štartom a `questions` > 1000. Token len na čítanie (`PITR_R2_RO_*` secrets, `PITR_*` variables). Ručný beh s `server` = prázdny adresár musí zlyhať (červený test, overené).

**Nastavenie na serveri:** meno barman servera je `trubbo-prod`.
- Obraz [`infra/hetzner/postgres/`](../../infra/hetzner/postgres/): pgvector + `barman-cli-cloud` z PGDG; nastavenia v `trubbo.conf` (`archive_timeout` 300 s), prístup k R2 v `env/wal.env`.
- Base backup každú noc po dumpe: `backup.yml` → `ssh hetzner-db basebackup` (`backup-ssh.sh`), drží sa 7 dní. Ručne na serveri: `SSH_ORIGINAL_COMMAND=basebackup ~/trubbo/bin/backup-ssh.sh`.
- Stráž `wal_watch` funguje bez zmeny: `ALTER SYSTEM` má prednosť pred `trubbo.conf`. **Návrat po oprave R2:** `docker compose exec postgres psql -U postgres -c "ALTER SYSTEM RESET archive_command" -c "SELECT pg_reload_conf()"`, potom base backup.
- Týždenná skúška obnovy: premenná `PITR_SERVER_NAME=trubbo-prod`. Obnova berie barman-cloud z PGDG (nie z pip): verzia 3.10 nevie čítať zálohy z 3.20. Overené lokálne 2026-11-03: obnova k času T aj po koniec archívu.

**Obnova k času T** (skript `scripts/pitr-restore.sh` v súkromnom repe):

1. Potrebuješ token na čítanie (R2 → API tokens, alebo secrets zo súkromného repa) a Docker.
2. `docker run -d --name pitr --entrypoint sleep -e AWS_ACCESS_KEY_ID=… -e AWS_SECRET_ACCESS_KEY=… -e ENDPOINT=https://bff6d086844b7b18fbb5065d179f1fcf.eu.r2.cloudflarestorage.com -e ARCHIVE=s3://quiz-pack-db-wal -e SERVER=trubbo-prod -v <repo>/scripts:/s:ro pgvector/pgvector:pg17 infinity`
3. `docker exec pitr bash /s/pitr-restore.sh "2026-10-16 13:34:33+00"` (bez času = koniec archívu). Base (223 MB) ~10 s, potom prehrávanie WAL ~2,5 s na segment: tesne po base backupe ~1 min, deň po ňom (~220 segmentov) ~9 min, najhoršie (24 h WAL) ~12 min.
4. Kontrola: `docker exec -u postgres pitr psql -p 5499 -d quiz_pack -c "…"`. Potom buď vybrané riadky ručne späť do produ, alebo celá DB (postup pre prod zatiaľ nie je napísaný, pozri Obnova).

Overené 2026-10-16 naostro na produ: obnova k 13:34:33 UTC vrátila presne stav z toho okamihu (heartbeat 13:34:14, 3439 otázok, 3 sessions, 319 analytických udalostí, ako v prode v tej sekunde); posledná transakcia 13:34:29, nasledujúca (13:34:34) už nie. Skúška na kópii: zmazanie 1000 riadkov po čase T bolo v obnove vrátené.

Pozn.: obraz `pgvector/pgvector:pg17` má staršiu glibc (2.36) než DB stroj (2.39); Postgres to len ohlási ako varovanie o verzii collation. Pri obnove, ktorá má nahradiť prod, sprav na obnovenej DB `REINDEX DATABASE` alebo obnovuj do nášho obrazu (`infra/hetzner/postgres/`).

## Obnova

> Overený postup obnovy do prod DB na Hetzner serveri zatiaľ nie je napísaný. Skúška A nižšie a obnova k času T vyššie fungujú. Starý postup pre Fly: [archív](../archive/fly/db-restore-fly.md).

Potrebuješ: `gh` prihlásený na účet `michalkalis`, `openssl` 3 (`brew install openssl@3`), Docker, súkromný kľúč uložený do súboru `key.pem` (`chmod 600 key.pem`, po obnove zmazať).

### A. Skúška obnovy naostro bez zásahu do produkcie (overené 2026-10-08)

Databáza beží v RAM kontajnera (tmpfs), po `docker stop` po nej nič nezostane.

1. `gh release list -R michalkalis/quiz-agent-db-backups --limit 5` a vyber tag.
2. `gh release download <tag> -R michalkalis/quiz-agent-db-backups`
3. `docker run -d --rm --name qp-restore-test -e POSTGRES_PASSWORD=restoretest --tmpfs /var/lib/postgresql/data:rw,size=2g pgvector/pgvector:pg17`
4. `docker exec qp-restore-test createdb -U postgres quiz_pack`
5. `openssl cms -decrypt -binary -inform DER -inkey key.pem -in quiz-pack-db-<dátum>.dump.cms | docker exec -i qp-restore-test pg_restore -U postgres -d quiz_pack --no-owner --no-privileges --exit-on-error`
6. Kontrola: `docker exec qp-restore-test psql -U postgres -d quiz_pack -Atc "select count(*) from questions" -c "select version_num from alembic_version"` — počty porovnaj s produkciou.
7. `docker stop qp-restore-test`, zmaž `key.pem` a stiahnutý súbor.

### B. Po každej obnove do produkcie: zaplatené objednávky

Objednávky zaplatené po čase zálohy v obnovenej DB chýbajú. Na serveri v `~/trubbo/repo/infra/hetzner`: `docker compose exec pack-web python -m app.storekit.reconcile --since <čas zálohy> --source-db <DATABASE_URL pôvodnej DB>` (na tomto serveri zatiaľ nevyskúšané). Opýta sa App Store Server API na nákupy balíčkov všetkých zákazníkov, ktorých DB pozná, a vypíše tie bez objednávky; `--apply` ich obnoví. `no_source_row` = zadanie nepozná nikto: refund cez Apple alebo nová objednávka. Podrobnosti: `apps/quiz-pack-api/app/storekit/reconcile.py`.

## Miesto na disku

Nočná záloha hlási zaplnenie disku servera nad 80 % (beh zlyhá, záloha sa predtým nahrá). Čo miesto berie: na serveri `df -h /` a `docker system df`.
