# Prepínače appky bez reštartu (#207 — pripravenosť na produkciu, úloha 207.18)

Vynútená aktualizácia (minimálna verzia), odporúčaná aktualizácia, režim údržby, vypínač objednávok vlastných balíčkov a oznam sa menia cez admin endpoint quiz-agent. Zmena sa prejaví hneď, bez reštartu servera (zmena env by reštartovala kontajner počas kvízu). Appka si `/app-config` načíta pri spustení a pri návrate do popredia (cache do 60 s).

| Prepínač | Hodnota | Účinok |
|---|---|---|
| `min_version_app_store`, `min_version_testflight` | `"1.2"` / `"1.2.3"`, `null` = bez minima | buildy pod verziou musia aktualizovať |
| `orders_enabled` | `true` / `false` | `false` skryje objednávanie v appke a quiz-pack-api odmietne nové objednávky (existujúce bežia ďalej) |
| `notice_sk`, `notice_cs`, `notice_uk`, `notice_en` | text do 300 znakov, `null` = bez oznamu | pruh s oznamom; chýbajúci jazyk padne na `en` |
| `recommended_version_app_store`, `recommended_version_testflight` (#214 — odporúčaná aktualizácia a údržba) | ako minimum, `null` = vypnuté | buildy pod verziou dostanú na Home kartu „Nová verzia Trubbo je pripravená“ s tlačidlom do obchodu; hráč ju zavrie a pri tej istej verzii sa už neukáže |
| `maintenance_enabled` | `true` / `false` | celá obrazovka „Hneď sme späť“ cez celú appku; appka sa každých 30 s pýta znova a po vypnutí pokračuje sama |
| `multiplayer_enabled_app_store` (#217 — Together v App Store buildi) | `true` / `false` | App Store build ukáže záložku Spolu a otvorí pozvánky len pri `true` (predvolene `false`); TestFlight buildy ju ignorujú a riadi ich `multiplayer_enabled`. Starší server pole nepošle = skryté |
| `maintenance_sk`, `maintenance_cs`, `maintenance_en` | text do 300 znakov, `null` = predvolený text | text na obrazovke údržby (napr. „Späť o 10:00.“) |
| `triage_bridge_enabled` (#218 — automatizácia pádov a spätnej väzby) | `true` / `false` | most do súkromného repa `trubbo-triage`: nové problémy zo Sentry, hlásenia z TestFlightu (webhook App Store Connect) a spätná väzba z appky. `false` = nič neposiela (napr. pri lavíne pádov); predvolene zapnutý. Bez `GITHUB_TRIAGE_DISPATCH_TOKEN` most nič neposiela ani so zapnutým prepínačom |
| `voice_limit_old_builds` (2026-11-21 — 30 hlasových odpovedí z bezplatných 150 otázok) | `true` / `false` | server odmietne hlasovú odpoveď po minutí bezplatných hlasových odpovedí aj buildom bez schopnosti `voice-allowance` (App Store 1.2 a TestFlight do 90). Takýto build ukáže len všeobecnú chybu „Too many requests“ s Try Again (späť na otázku, kde ide písať aj ťukať) a Go Home, nepovie prečo. `false` (predvolené) = starým buildom sa hlas len počíta, neodmieta; nové buildy so schopnosťou odmieta server vždy |
| `free_monthly_questions`, `free_monthly_voice_answers`, `plus_monthly_questions` (2026-11-26 — limity bez reštartu) | celé číslo; otázky zadarmo a Plus aspoň 1 (0 by bol tvrdý paywall), hlasové odpovede aj 0; `reset` = späť na env | mesačný limit otázok zadarmo (150), z nich hlasom (30) a v Trubbo Plus (1000) platí od ďalšej otázky. `/app-config` posiela `plus_monthly_questions`, aby paywall menoval to isté číslo. **Pozor:** buildy pred touto zmenou majú na paywalli „1,000“ natvrdo, limit Plus preto nemeň, kým ich hráči ešte používajú (App Store 1.2 a staršie, TestFlight buildy pred touto zmenou) |
| `voice_only_limit`, `voice_only_min_build`, `voice_only_max_build`, `voice_only_free_voice_answers` (#256 — limit len na hlas, úloha 256.5b) | `true` / `false`; číslo buildu, `null` = žiadny; číslo buildu, `null` = bez hornej hranice; celé číslo 0 až 100000, reset = ako `free_monthly_voice_answers` | pri `true` majú buildy od `voice_only_min_build` vyššie (číslo z hlavičky `X-App-Version`) bez celkového limitu otázok, len mesačný limit hlasových odpovedí, aj s Plus. Otázky sa ďalej počítajú, ale nikdy neminú denný bonus ani kredit. Bez hlavičky, so starším buildom, vo vlastnom balíku, zdieľanom kvíze, dennej výzve, rodinnom kole a v hre spolu platia dnešné pravidlá. `voice_only_max_build` drží model len do daného buildu (od 2026-12-30 bez hornej hranice: platí pre betu aj App Store od buildu 97, teda od verzie 1.4). `voice_only_free_voice_answers` je mesačný bezplatný limit hlasových odpovedí len pre požiadavky na tomto modeli (hlásený v `monthly_voice_limit`), ostatné ostávajú na `free_monthly_voice_answers`. Predvolene vypnuté, `voice_only_limit` a `voice_only_min_build` musia byť nastavené |
| `plus_monthly_voice_answers` (#256 — úloha 256.5b) | celé číslo, aspoň 1; `reset` = späť na env (1000) | mesačný limit hlasových odpovedí pre Plus, len na modeli „limit len na hlas“ |
| `sound_questions_enabled` (#267 — zvukové otázky) | `true` / `false` | pri `true` dostane zmiešaný kvíz najviac jednu zvukovú otázku z desiatich, ak o ne appka požiada (staršie buildy nežiadajú). App Store aj tak dostane len schválené otázky. Predvolene vypnuté |
| `emoji_questions_enabled` (#269 — emoji hádanky) | `true` / `false` | pri `true` dostane zmiešaný kvíz najviac jednu emoji hádanku z desiatich, v jazyku hráča a v každej verzii appky. App Store aj tak dostane len schválené. Predvolene vypnuté |

Bez zmeny cez endpoint platí hodnota z env na serveri (`env/quiz-agent.env`) (`MIN_APP_VERSION_*`, `PACK_ORDERS_ENABLED`, `APP_NOTICE_*`), presne ako predtým. Zmena cez endpoint má prednosť. Odporúčaná verzia, údržba, `multiplayer_enabled_app_store`, `voice_limit_old_builds` a `triage_bridge_enabled` nemajú env hodnotu, sú len v DB (predvolene vypnuté, `triage_bridge_enabled` predvolene zapnutý).

**Pozor pri odporúčanej verzii a údržbe:**
- Odporúčanú ani minimálnu verziu nezvyšuj, kým nový build nie je v App Store naozaj dostupný (pri postupnom vydaní ho hráč vie stiahnuť ručne, takže odporúčaná verzia je v poriadku od prvého dňa, minimum radšej až po dokončení).
- Údržbu poznajú len buildy, ktoré ju už majú (od verzie po 1.1). Staršie (1.1) uvidia len oznam, preto pri údržbe zapni aj `notice_*`.
- Údržba ide cez tento server. Keď server úplne spadne, appka, ktorá sa práve spúšťa, údržbu nezistí a ukáže bežnú chybu; zapni ju preto **pred** plánovaným odstavením.

Bez kľúča na počítači: workflow `app-switches` (`gh workflow run app-switches.yml -f set='{"family_mode_enabled_app_store": true}' -f apply=true`; bez `apply` len ukáže stav a čo by poslal).

Sekcia „S deťmi“: `family_mode_enabled` (beta), `family_mode_enabled_app_store` (hráči z App Store, nerozlišuje verziu appky), `family_mode_hidden_storefronts` (zoznam krajín obchodu, kde je skrytá).

Admin kľúč je v GitHub secrete `QUIZ_AGENT_ADMIN_API_KEY` (na laptope v `.env` ako `ADMIN_API_KEY`).

```bash
# stav: čo appka dostáva, čo je prepnuté v DB, čo je v env
curl -s -H "X-Admin-Key: $KEY" https://api.trubbo.app/api/v1/admin/app-switches

# pozastaviť objednávky + oznam
curl -s -X PUT -H "X-Admin-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"set": {"orders_enabled": false, "notice_sk": "Objednávky sú dnes pozastavené."}}' \
  https://api.trubbo.app/api/v1/admin/app-switches

# údržba zapnúť (s oznamom pre staršie buildy) / vypnúť
curl -s -X PUT -H "X-Admin-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"set": {"maintenance_enabled": true, "maintenance_sk": "Späť o 10:00.", "notice_sk": "Dnes 9:00 až 10:00 údržba."}}' \
  https://api.trubbo.app/api/v1/admin/app-switches
curl -s -X PUT -H "X-Admin-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"set": {"maintenance_enabled": false}, "reset": ["maintenance_sk", "notice_sk"]}' \
  https://api.trubbo.app/api/v1/admin/app-switches

# zapnúť Spolu (Together) pre App Store build (bez novej verzie appky) / vrátiť skryté
curl -s -X PUT -H "X-Admin-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"set": {"multiplayer_enabled_app_store": true}}' \
  https://api.trubbo.app/api/v1/admin/app-switches
curl -s -X PUT -H "X-Admin-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"reset": ["multiplayer_enabled_app_store"]}' \
  https://api.trubbo.app/api/v1/admin/app-switches

# vypnúť most do triáže (#218) / zapnúť späť
curl -s -X PUT -H "X-Admin-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"set": {"triage_bridge_enabled": false}}' \
  https://api.trubbo.app/api/v1/admin/app-switches
curl -s -X PUT -H "X-Admin-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"reset": ["triage_bridge_enabled"]}' \
  https://api.trubbo.app/api/v1/admin/app-switches

# vrátiť na hodnoty z env
curl -s -X PUT -H "X-Admin-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"reset": ["orders_enabled", "notice_sk"]}' \
  https://api.trubbo.app/api/v1/admin/app-switches
```

Chybná hodnota (napr. verzia `v1.2`) vráti 422 a nezmení nič, ani ostatné prepínače z tej istej požiadavky. Uložené je to v tabuľke `app_switches` (migrácia quiz-agent `0015_app_switches`); quiz-pack-api z nej číta `orders_enabled` pri každej novej objednávke a pri chybe čítania použije svoju env hodnotu.
