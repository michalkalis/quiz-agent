# Obnova databázy na Fly.io (archív)

> Archív. Fly.io je od 2026-12-02 zrušené, príkazy nižšie nemajú na čom bežať. Platné postupy: `docs/setup/db-backup.md` a `docs/setup/incident-runbook.md`.

## Nastavenie WAL archívu

- Zapnuté Fly secretom `S3_ARCHIVE_CONFIG` na `quiz-pack-db` (`https://<key>:<secret>@<účet>.eu.r2.cloudflarestorage.com/quiz-pack-db-wal/quiz-pack-db`; posledná časť = meno barman servera). Token je zapisovací, len na tento bucket.
- `archive_timeout` 300 s: `flexctl backup config update --archive-timeout 300s` (platí po reštarte) a zároveň `ALTER SYSTEM SET archive_timeout = 300` (hneď, prežije reštart). Kontrola: `SHOW archive_timeout`, `flexctl backup list`.
- Stav: `fly ssh console -a quiz-pack-db -C "flexctl backup list"`, v DB `select * from pg_stat_archiver`.

### B. Obnova do produkcie (DB stroj žije, dáta sú poškodené alebo zmazané)

Obnovuje sa do novej databázy vedľa pôvodnej, prepne sa až po kontrole, takže pôvodné dáta ostanú pre prípad omylu. Zápisy od času zálohy sú potom len v `quiz_pack_broken`.

Zapisovateľov nezastavuj cez `fly machine stop`: obe appky majú `auto_start_machines`, takže ich prvá požiadavka z iOS znova zobudí. A keďže sa pripájajú ako superuser, `REVOKE CONNECT` ich nezastaví. Spoľahlivé je zamknúť samotnú databázu (krok 4); appky medzitým vracajú chyby, to je pri obnove v poriadku.

1. Zastav oba pack workery, nech počas obnovy nič negenerujú: Fly worker `fly machine stop <id stroja worker z fly status> -a quiz-pack-api` (worker nemá službu, sám sa nezobudí) a záložný worker na mba `apps/quiz-pack-api/scripts/session_worker_local.sh uninstall-launchd`.
2. V druhom termináli: `fly proxy 15432:5432 -a quiz-pack-db`
3. Heslo a skratka:
   `export PGPASSWORD=$(fly ssh console -a quiz-pack-db -C 'printenv OPERATOR_PASSWORD' | tail -1 | tr -d '\r')`
   `PSQL="docker run --rm -i -e PGPASSWORD postgres:17 psql -h host.docker.internal -p 15432 -U postgres -d postgres"`
4. Zamkni starú databázu a odpoj všetkých (aj spojenia držané proxy na porte 5432):
   `$PSQL -c "ALTER DATABASE quiz_pack WITH ALLOW_CONNECTIONS false" -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'quiz_pack'"`
5. `$PSQL -c 'CREATE DATABASE quiz_pack_restore'`
6. `openssl cms -decrypt -binary -inform DER -inkey key.pem -in <súbor>.dump.cms | docker run --rm -i -e PGPASSWORD postgres:17 pg_restore -h host.docker.internal -p 15432 -U postgres -d quiz_pack_restore --no-owner --no-privileges --exit-on-error`
7. Over počty ako v A.6 (`docker run --rm -e PGPASSWORD postgres:17 psql -h host.docker.internal -p 15432 -U postgres -d quiz_pack_restore -Atc "select count(*) from questions"`).
8. Prepni: `$PSQL -c 'ALTER DATABASE quiz_pack RENAME TO quiz_pack_broken' -c 'ALTER DATABASE quiz_pack_restore RENAME TO quiz_pack'`
9. `fly apps restart quiz-agent-api` (drží mŕtve spojenia), `quiz-pack-api` sa zobudí sám pri prvej požiadavke. Skontroluj `https://quiz-agent-api.fly.dev/api/v1/health` a `https://quiz-pack-api.fly.dev/health`, potom `fly machine start <id worker> -a quiz-pack-api` a na mba `session_worker_local.sh install-launchd`. Do `quiz_pack_broken` sa dá nahliadnuť po `ALTER DATABASE quiz_pack_broken WITH ALLOW_CONNECTIONS true`; zmaž ju, až keď je všetko v poriadku (najprv krok 10).
10. Zaplatené objednávky po čase zálohy (#207 — pripravenosť na produkciu, úloha 207.6 — kontrola objednávok po obnove): `fly ssh console -a quiz-pack-api -C "python -m app.storekit.reconcile --since <čas zálohy, napr. 2026-10-16T02:17:00Z> --source-db <DATABASE_URL s menom quiz_pack_broken>"`. Opýta sa App Store Server API na nákupy balíčkov všetkých zákazníkov, ktorých DB pozná, a vypíše tie bez objednávky. `would_recreate` = riadok je v `quiz_pack_broken`, rovnaký príkaz s `--apply` objednávku obnoví a zaradí na generovanie (opakované spustenie nič nezdvojí). `no_source_row` = prompt nepozná nikto (appka si ho po prijatí objednávky nedrží): zákazník dostane refund cez Apple alebo ho požiadaj o novú objednávku. Ďalší známy nákup (napr. z e-mailu zákazníka) pridáš cez `--transaction-id`. Potrebuje Fly secrets `APP_STORE_SERVER_KEY_ID`, `APP_STORE_SERVER_ISSUER_ID`, `APP_STORE_SERVER_PRIVATE_KEY` (In-App Purchase kľúč z App Store Connect, obsah `.p8` ako PEM alebo base64).

Ak zmizol celý DB stroj alebo volume: do 5 dní najprv skús Fly snapshot (`fly volumes snapshots list vol_vxm60y5nq10xpmw4 -a quiz-pack-db`, potom `fly volumes create pg_data --snapshot-id <id> -a quiz-pack-db`). Inak vytvor nový stroj z vlastného obrazu (`infra/quiz-pack-db/README.md`) a pokračuj krokmi 2, 3, 5 až 7, potom len `$PSQL -c 'ALTER DATABASE quiz_pack_restore RENAME TO quiz_pack'` a krok 9.

## Miesto na disku

Volume nemá auto-extend: Fly Postgres stroj ho dostane len cez úpravu konfigurácie stroja, ktorá stroj reštartuje. Namiesto toho nočná záloha hlási zaplnenie nad 80 %. Zväčšenie za behu, bez reštartu: `fly volumes extend vol_vxm60y5nq10xpmw4 -a quiz-pack-db -s 2` (každý GB navyše ~0,15 $ mesačne).

### 5a. Výpadok celého regiónu cdg (DB aj appky preč)

> **Platilo pre Fly (pred 2026-11-06).** Prod je teraz jeden Hetzner server; postup pre jeho výpadok zatiaľ nie je napísaný. Fly príkazy nižšie nespúšťaj na `quiz-agent-api` / `quiz-pack-api` (prepíšu presmerovač); R2 token a čísla RPO/RTO platia ďalej.

Všetky prod stroje (quiz-agent, quiz-pack-api, quiz-pack-db, Redis) sú v `cdg`. Pri výpadku regiónu nemá kto poslať `[Trubbo ALERT]` a nefungujú ani prepínače (sú v DB): signál je len zlyhaný `prod-monitor` a https://status.flyio.net. Krátky výpadok (Fly ho rieši, odhad < ~1 h) sa prečká; dlhší = obnova z R2 inde.

Čo sa líši od bodu 5:

1. **Token na R2 archív je mimo cdg.** Zapisovací token je len Fly secret `S3_ARCHIVE_CONFIG` na `quiz-pack-db` (pri výpadku nečitateľný). Obnova berie čítací token z root `.env` na laptope: `PITR_R2_ACCESS_KEY_ID`, `PITR_R2_SECRET_ACCESS_KEY`, `PITR_R2_ENDPOINT` (EU endpoint) a `PITR_R2_BUCKET` (token `pitr-restore-readonly`, len čítanie `quiz-pack-db-wal`, overené 2026-10-19). Ďalší čítací token je v GitHub secrets súkromného repa (len pre workflow).
2. **Obnova v inom regióne** (`fra` / `ams`, cvičenie 2026-10-19 v `fra`): `fly apps create <app>`, token cez `fly secrets import` (AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, ENDPOINT `https://bff6d086844b7b18fbb5065d179f1fcf.eu.r2.cloudflarestorage.com`, ARCHIVE `s3://quiz-pack-db-wal`, SERVER `quiz-pack-db`) **pred** vytvorením stroja (`fly secrets deploy` na appke bez deployu nefunguje), potom `fly machine run pgvector/pgvector:pg17 infinity --entrypoint sleep --region fra --vm-memory 2048 --file-local /s/pitr-restore.sh=<súkromné repo>/scripts/pitr-restore.sh` a `fly ssh console -C "bash /s/pitr-restore.sh"` (koniec archívu). Kontrola počtov a `alembic_version` (obe hlavy) ako v [db-backup.md](../../setup/db-backup.md).
3. **Namerané 2026-10-19:** RPO ~1,5 min (posledná obnovená transakcia 07:34:24 UTC, obnova hotová ~07:36; zaručené ≤ 5 min cez `archive_timeout`). RTO databázy ~11 min od štartu stroja (base 10 s, 218 WAL segmentov 549 s ≈ 2,5 s/segment, rastie s časom od posledného base backupu, najhoršie ~12 min), ~15 min od `fly apps create`. 20 tabuliek (otázky, preklady, účty, objednávky, kredity, sessions, hodnotenia, nahrávky, analytika…) a obe migračné hlavy zhodné s prodom k času T. Cena < 0,01 $.
4. **Neskúšané, odhad +30–60 min:** pre ostrý beh obnovovať do stroja s volume a naším obrazom `quiz-pack-db` (heslo, `listen_addresses` na 6PN; pri `pgvector` obraze `REINDEX DATABASE` kvôli inej glibc), nastaviť `DATABASE_URL` oboch appiek na nový stroj, appky naklonovať do nového regiónu (`fly machine clone <id> --region fra`, alebo `fly deploy` s novým `primary_region`), nový prázdny Redis (objednávky z fronty dorovná sweep). Názvy appiek a `*.fly.dev` sú globálne, iOS sa nemení. Potom bod 5, krok 10 (reconcile objednávok po čase T).
