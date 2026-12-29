"""Rapordaki tüm sayıları üretir: python proje_deneyleri.py"""
import json
import numpy as np
from scipy import stats
from app.simulation import proje as P

plans = [P.Plan("S0 Mevcut"), P.Plan("S1 Örtüşmeli devir", overlap=True), P.Plan("S2 Paralel makine", parallel=True),
         P.Plan("S3 Ek teknisyen", technician=True), P.Plan("S4 Devir + teknisyen", overlap=True, technician=True)]
res = {p.name: P.summarize_runs(p, 160) for p in plans}
base = res["S0 Mevcut"]
diff = {}
for p in plans[1:]:
    b = P.breakeven(base, res[p.name], P.MACHINE_PRICE if p.parallel else 0)
    d = np.array(res[p.name]["profit"]["values"]) - np.array(base["profit"]["values"])
    hw = stats.t.ppf(1 - 0.05 / 4 / 2, 159) * d.std(ddof=1) / 160 ** 0.5   # Bonferroni, 4 karşılaştırma
    diff[p.name] = {**b, "low": d.mean() - hw, "high": d.mean() + hw}
# En iyi iki aday: S4 ile S2 eşleştirilmiş fark
d = np.array(res["S4 Devir + teknisyen"]["profit"]["values"]) - np.array(res["S2 Paralel makine"]["profit"]["values"])
hw = stats.t.ppf(.975, 159) * d.std(ddof=1) / 160 ** 0.5
s4s2 = [d.mean(), d.mean() - hw, d.mean() + hw]
# Pilot: duyarlılık ve gerekli tekrar sayısı
sens = {f"p={f} onarım={r}": P.summarize_runs(P.Plan("x", failure_pct=f, repair_hours=r), 10)["good"]["mean"]
        for f, r in [(1, 2), (2, 2), (3, 2), (2, 1), (2, 3)]}
pilot = P.summarize_runs(P.Plan("x"), 10)["good"]
n_need = int(np.ceil((stats.t.ppf(.975, 9) * pilot["std"] / (0.02 * pilot["mean"])) ** 2))
# Doğrulama: arızasız tek gün
check = P.run_once(P.Plan("x", failure_pct=0), 1, days=1)
# Geçerleme GÖSTERİMİ: modelden bağımsız basit bir hesapla üretilen SAHTE "gerçek sistem" verisi
rng = np.random.default_rng(7)
fake = np.round(rng.normal(base["good"]["mean"] * 0.99, base["good"]["std"], 20))
model = np.array(base["good"]["values"])
tt = stats.ttest_ind(model, fake, equal_var=False)
data = P.synthetic_repair_times()
fits = [{k: v for k, v in r.items() if k != "params"} for r in P.fit_distributions(data)]
for r in res.values():
    for v in r.values():
        v.pop("values")
json.dump(dict(s4s2=s4s2, res=res, diff=diff, sens=sens, pilot=pilot, n_need=n_need, check=check, fits=fits,
               data=data.tolist(), valid=dict(model=float(model.mean()), fake=float(fake.mean()), p=float(tt.pvalue))),
          open("proje_sonuclari.json", "w"), ensure_ascii=False, indent=1)
