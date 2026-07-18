# WP1.2 -- Mac-bazli Sofascore endpoint probe raporu

Lig 52 sezonlari (ilk 3): [(98080, '26/27'), (77805, '25/26'), (63814, '24/25')]

## Secilen mac (sezon 25/26, id=77805)

```json
{
  "eventState": {},
  "tournament": {
    "name": "Trendyol Süper Lig",
    "slug": "trendyol-super-lig",
    "category": {
      "name": "Turkey",
      "slug": "turkey",
      "sport": {
        "name": "Football",
        "slug": "football",
        "id": 1
      },
      "priority": 0,
      "country": {
        "alpha2": "TR",
        "alpha3": "TUR",
        "name": "Türkiye",
        "slug": "turkiye"
      },
      "id": 46,
      "flag": "turkey",
      "alpha2": "TR",
      "fieldTranslations": {
        "nameTranslation": {
          "ar": "تركيا",
          "ru": "Турция"
        },
        "shortNameTranslation": {}
      }
    },
    "uniqueTournament": {
      "name": "Trendyol Süper Lig",
      "slug": "trendyol-super-lig",
      "primaryColorHex": "#e51937",
      "secondaryColorHex": "#adacac",
      "category": {
        "name": "Turkey",
        "slug": "turkey",
        "sport": {
          "name": "Football",
          "slug": "football",
          "id": 1
        },
        "priority": 0,
        "country": {
          "alpha2": "TR",
          "alpha3": "TUR",
          "name": "Türkiye",
          "slug": "turkiye"
        },
        "id": 46,
        "flag": "turkey",
        "alpha2": "TR",
        "fieldTranslations": {
          "nameTranslation": {
            "ar": "تركيا",
            "ru": "Турция"
          },
          "shortNameTranslation": {}
        }
      },
      "userCount": 115631,
      "hasPerformanceGraphFeature": true,
      "
```


## lineups: `/api/v1/event/14109894/lineups`

```
  ust-seviye anahtarlar: ['confirmed', 'home', 'away', 'statisticalVersion']
  'home' bir dict, anahtarlari: ['players', 'supportStaff', 'formation', 'playerColor', 'goalkeeperColor', 'missingPlayers']
  'away' bir dict, anahtarlari: ['players', 'supportStaff', 'formation', 'playerColor', 'goalkeeperColor', 'missingPlayers']
```


### DERINLESTIRME: ilk oyuncunun tam yapisi

```
  home.players: 21 oyuncu
    ilk oyuncu ust-anahtarlar: ['player', 'teamId', 'shirtNumber', 'jerseyNumber', 'position', 'substitute', 'statistics']
    p0['statistics'] anahtarlari: ['totalPass', 'accuratePass', 'totalLongBalls', 'accurateLongBalls', 'goalAssist', 'accurateOwnHalfPasses', 'totalOwnHalfPasses', 'accurateOppositionHalfPasses', 'totalOppositionHalfPasses', 'duelWon', 'ballRecovery', 'savedShotsFromInsideTheBox', 'saves', 'minutesPlayed', 'touches', 'rating', 'possessionLostCtrl', 'expectedAssists', 'totalBallCarriesDistance', 'ballCarriesCount', 'totalProgression', 'progressiveBallCarriesCount', 'keeperSaveValue', 'ratingVersions', 'totalShots', 'goalsPrevented', 'passValueNormalized', 'dribbleValueNormalized', 'defensiveValueNormalized', 'goalkeeperValueNormalized', 'statisticsType']
    ilk oyuncu TAM ORNEK: {"player": {"name": "Paulo Victor", "slug": "paulo-victor", "shortName": "P. Victor", "position": "G", "height": 187, "userCount": 212, "gender": "M", "sofascoreId": "p9ym87", "country": {"alpha2": "BR", "alpha3": "BRA", "name": "Brazil", "slug": "brazil"}, "id": 34142, "marketValueCurrency": "EUR", "dateOfBirthTimestamp": 537408000, "proposedMarketValueRaw": {"value": 55000, "currency": "EUR"}, "fieldTranslations": {"nameTranslation": {"ar": "باولو فيكتور", "bn": "পল ভিক্টর", "hi": "पाउलो विक्टर", "ru": "Пауло Виктор"}, "shortNameTranslation": {"ar": "ب. فيكتور", "bn": "পি. ভিক্টর", "hi": "पी. विक्टर", "ru": "П. Виктор"}}}, "teamId": 6362, "shirtNumber": 48, "jerseyNumber": "48", "position": "G", "substitute": false, "statistics": {"totalPass": 37, "accuratePass": 23, "totalLongBalls": 17, "accurateLongBalls": 4, "goalAssist": 0, "accurateOwnHalfPasses": 18, "totalOwnHalfPasses": 20, "accurateOppositionHalfPasses": 5, "totalOppositionHalfPasses": 17, "duelWon": 1, "ballRecovery": 9, "savedShotsFromInsideTheBox": 3, "saves": 3, "minutesPlayed": 90, "touches": 47, "rating": 6.2, "possessionLostCtrl": 14, "expectedAssists": 0.00148813, "totalBallCarriesDistance": 61.067518982094, "ba
```


## statistics: `/api/v1/event/14109894/statistics`

```
  ust-seviye anahtarlar: ['statistics']
  'statistics' bir liste, ilk oge anahtarlari: ['period', 'groups']
    ornek: {"period": "ALL", "groups": [{"groupName": "Match overview", "statisticsItems": [{"name": "Ball possession", "home": "48%", "away": "52%", "compareCode": 2, "statisticsType": "positive", "valueType": "event", "homeValue": 48, "awayValue": 52, "renderType": 2, "key": "ballPossession"}, {"name": "Distance covered", "home": "101.7 km", "away": "104.8 km", "compareCode": 2, "statisticsType": "positive
```


## incidents: `/api/v1/event/14109894/incidents`

```
  ust-seviye anahtarlar: ['incidents', 'home', 'away']
  'incidents' bir liste, ilk oge anahtarlari: ['text', 'homeScore', 'awayScore', 'isLive', 'time', 'addedTime', 'timeSeconds', 'incidentType', 'reversedPeriodTime', 'reversedPeriodTimeSeconds', 'periodTimeSeconds']
    ornek: {"text": "FT", "homeScore": 2, "awayScore": 3, "isLive": false, "time": 90, "addedTime": 999, "timeSeconds": 5400, "incidentType": "period", "reversedPeriodTime": 1, "reversedPeriodTimeSeconds": 0, "periodTimeSeconds": 2700}
  'home' bir dict, anahtarlari: ['goalkeeperColor', 'playerColor']
  'away' bir dict, anahtarlari: ['goalkeeperColor', 'playerColor']
```


### DERINLESTIRME: incidentType ornekleri

```
  bulunan incidentType'lar: ['period', 'goal', 'varDecision', 'substitution', 'injuryTime', 'card']
  --- ornek 'period' ---
    anahtarlar: ['text', 'homeScore', 'awayScore', 'isLive', 'time', 'addedTime', 'timeSeconds', 'incidentType', 'reversedPeriodTime', 'reversedPeriodTimeSeconds', 'periodTimeSeconds']
    TAM: {"text": "FT", "homeScore": 2, "awayScore": 3, "isLive": false, "time": 90, "addedTime": 999, "timeSeconds": 5400, "incidentType": "period", "reversedPeriodTime": 1, "reversedPeriodTimeSeconds": 0, "periodTimeSeconds": 2700}
  --- ornek 'goal' ---
    anahtarlar: ['homeScore', 'awayScore', 'player', 'assist1', 'footballPassingNetworkAction', 'id', 'time', 'addedTime', 'isHome', 'incidentClass', 'incidentType', 'reversedPeriodTime']
    TAM: {"homeScore": 2, "awayScore": 3, "player": {"name": "Meschak Elia", "firstName": "Meschak", "lastName": "Elia", "slug": "meschak-elia", "shortName": "M. Elia", "position": "F", "jerseyNumber": "12", "height": 173, "userCount": 37333, "gender": "M", "sofascoreId": "meschackelialina", "id": 862078, "marketValueCurrency": "EUR", "dateOfBirthTimestamp": 870825600, "proposedMarketValueRaw": {"value": 1600000, "currency": "EUR"}, "fieldTranslations": {"nameTranslation": {"ar": "ميشاك ايليا", "bn": "মেশাক ইলিয়াস", "hi": "मेस्चैक एलिया", "ru": "Мешак Элия"}, "shortNameTranslation": {"ar": "م. ايليا",
  --- ornek 'varDecision' ---
    anahtarlar: ['confirmed', 'player', 'isHome', 'id', 'time', 'addedTime', 'incidentClass', 'incidentType', 'reversedPeriodTime']
    TAM: {"confirmed": false, "player": {"name": "Marius Mouandilmadji", "firstName": "", "lastName": "", "slug": "marius-mouandilmadji", "shortName": "M. Mouandilmadji", "position": "F", "jerseyNumber": "9", "height": 190, "userCount": 2276, "gender": "M", "sofascoreId": "8jk9gb", "id": 943593, "marketValueCurrency": "EUR", "dateOfBirthTimestamp": 885427200, "proposedMarketValueRaw": {"value": 7600000, "currency": "EUR"}, "fieldTranslations": {"nameTranslation": {"ar": "مارياس مووانديلماجي", "ru": "Мариус Муанди́лмаджи"}, "shortNameTranslation": {"ar": "م. مووانديلماجي", "ru": "М. Муанди́лмаджи"}}}, "
  --- ornek 'substitution' ---
    anahtarlar: ['playerIn', 'playerOut', 'id', 'time', 'injury', 'isHome', 'incidentClass', 'incidentType', 'reversedPeriodTime']
    TAM: {"playerIn": {"name": "Enes Albak", "firstName": "", "lastName": "", "slug": "albak-enes", "shortName": "E. Albak", "position": "D", "jerseyNumber": "23", "height": 175, "userCount": 149, "gender": "M", "sofascoreId": "iwbwbd", "id": 1431471, "marketValueCurrency": "EUR", "dateOfBirthTimestamp": 1116201600, "proposedMarketValueRaw": {"value": 155000, "currency": "EUR"}, "fieldTranslations": {"nameTranslation": {"ar": "ألباك، إينس", "ru": "Энес Албак"}, "shortNameTranslation": {"ar": "إ. ألباك", "ru": "Э. Албак"}}}, "playerOut": {"name": "Josafat Mendes", "firstName": "", "lastName": "", "slug"
  --- ornek 'injuryTime' ---
    anahtarlar: ['length', 'time', 'addedTime', 'incidentType', 'reversedPeriodTime']
    TAM: {"length": 5, "time": 90, "addedTime": 0, "incidentType": "injuryTime", "reversedPeriodTime": 1}
  --- ornek 'card' ---
    anahtarlar: ['player', 'playerName', 'reason', 'rescinded', 'id', 'time', 'isHome', 'incidentClass', 'incidentType', 'reversedPeriodTime']
    TAM: {"player": {"name": "Soner Gönül", "firstName": "Soner", "lastName": "Gonul", "slug": "soner-gonul", "shortName": "S. Gönül", "position": "D", "jerseyNumber": "28", "height": 177, "userCount": 65, "gender": "M", "sofascoreId": "igjgve", "id": 867727, "marketValueCurrency": "EUR", "dateOfBirthTimestamp": 865987200, "proposedMarketValueRaw": {"value": 455000, "currency": "EUR"}, "fieldTranslations": {"nameTranslation": {"ar": "سونر غونول", "ru": "Сонер Гёнюль"}, "shortNameTranslation": {"ar": "س. غونول", "ru": "С. Гёнюль"}}}, "playerName": "Soner Gönül", "reason": "Time wasting", "rescinded": fa
```
