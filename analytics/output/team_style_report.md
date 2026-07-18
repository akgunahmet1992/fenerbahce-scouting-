# WP3.2 takim stili raporu — k=5, silhouette=0.152

Kume merkezleri (z-score):
```
   possession_pct  total_shots  shots_on_target  corners  fouls  total_passes  accurate_passes_pct  big_chances  offsides
0            0.58         0.31             0.37     0.25  -0.59          0.61                 0.62         0.25     -0.33
1            0.02         0.26             0.13     0.32   0.64         -0.19                -0.08         0.12      0.77
2           -0.50        -0.61            -0.58    -0.56  -0.06         -0.37                -0.16        -0.51     -0.28
3           -1.13        -0.85            -0.90    -0.72   0.80         -1.23                -1.45        -0.80      0.05
4            1.62         1.77             1.80     1.47  -0.65          1.68                 1.21         1.77      0.21
```

Etiketler (otomatik-betimsel; elle degistirme = DB UPDATE):
- kume 0 [pas-isabet+ / pas+]: Burnley, West Bromwich Albion, West Bromwich Albion, West Bromwich Albion, Coventry City, Coventry City
- kume 1 [ofsayt+ / faul+]: Crystal Palace, Birmingham City, Sheffield Wednesday, Sheffield United, Watford, Millwall
- kume 2 [sut- / isabet-]: Queens Park Rangers, Queens Park Rangers, Queens Park Rangers, Portsmouth, Wolverhampton, Wolverhampton
- kume 3 [pas-isabet- / pas-]: Portsmouth, Birmingham City, Sheffield Wednesday, Sheffield Wednesday, Rotherham United, Sheffield United
- kume 4 [isabet+ / sut+]: Manchester City, Manchester City, Manchester City, Brighton & Hove Albion, Leicester City, Tottenham Hotspur

Goz kontrolu: bilinen possession takimlari (City/Barcelona/PSG gibi) ayni kumede toplaniyor mu? Degilse Fable'a not dus.