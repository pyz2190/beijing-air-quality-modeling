"""重算导出结果，发现数据边界、界面与发布材料之间的漂移。"""
from pathlib import Path
import json
import sys
import tarfile
import unittest

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, average_precision_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))
from protocol import CUT, MIN_HOURS, annual_folds, next_day, read_panel, valid_days
from forecast import distribution

MET = ROOT / "outputs" / "metrics"


def csv(name):
    return pd.read_csv(MET / f"{name}.csv")


def summary(prefix):
    def invalid(token):
        raise ValueError(f"non-JSON constant: {token}")
    path, = MET.glob(f"{prefix}_*.json")
    return json.loads(path.read_text(encoding="utf8"), parse_constant=invalid)


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = read_panel(ROOT / "data")
        cls.s1, cls.s2, cls.s3, cls.s4 = [summary(n) for n in ("01","02","03","04")]

    def test_bundled_data(self):
        data = ROOT / "data"
        self.assertLess(sum(p.stat().st_size for p in data.rglob("*") if p.is_file()), 10_000_000)
        with tarfile.open(data/"hourly.tar.xz", "r:xz") as tar:
            names = tar.getnames()
        expected = {f"PRSA_Data_{s}_20130301-20170228.csv" for s in self.df.station.unique()}
        self.assertCountEqual(names, expected)
        self.assertEqual(self.s1["total_hourly_rows"], len(self.df)*24)

    def test_observed_targets(self):
        d = self.df
        raw = pd.read_csv(ROOT/"data/beijing_daily_panel_raw.csv.xz", parse_dates=["date"])
        raw = raw.set_index(["station","date"])
        self.assertTrue(raw.index.is_unique)
        keys = pd.MultiIndex.from_frame(d[["station","date"]])
        r = raw.loc[keys].reset_index()
        np.testing.assert_array_equal(r.PM25_valid_hrs,d.PM25_valid_hrs)
        np.testing.assert_array_equal(r.PM25_valid_hrs.lt(6),d.PM25_imputed.eq(1))
        obs = r.PM25.where(r.PM25_valid_hrs >= MIN_HOURS)
        self.assertEqual(len(valid_days(d)),self.s1["valid_target_days"])
        self.assertTrue(d.grade.notna().equals(obs.notna()))
        expected = obs.groupby(d.station).shift(-1)
        np.testing.assert_allclose(d.PM25_next, expected, atol=.01, equal_nan=True)
        self.assertTrue(d.target_date.equals(d.date.groupby(d.station).shift(-1)))
        self.assertTrue(d.target_hours.equals(d.PM25_valid_hrs.groupby(d.station).shift(-1)))
        valid = expected.notna()
        for field in ["grade_next","log_PM25_next","heavy_poll_next"]:
            self.assertTrue(d[field].notna().equals(valid))
        np.testing.assert_array_equal(d.grade_next[valid],np.searchsorted([35.,75.,150.],expected[valid]))
        np.testing.assert_array_equal(d.heavy_poll_next[valid],expected[valid]>150)

    def test_chronology(self):
        train, test = next_day(self.df,["PM25_lag1"])
        self.assertEqual(train.target_date.max(),CUT-pd.Timedelta(days=1))
        self.assertEqual(test.target_date.min(), CUT)
        self.assertEqual([len(train),len(test)], [self.s4["train_n"],self.s4["test_n"]])
        self.assertEqual(len(test[test.date==CUT-pd.Timedelta(days=1)]),12)
        for frame in (csv("warning_holdout"),csv("forecast_holdout")):
            for key in ["station","date","target_date"]:
                np.testing.assert_array_equal(frame[key],test[key].astype(str))
        bad = test.head(1).copy()
        bad["target_hours"] = 19
        with self.assertRaises(ValueError):
            next_day(bad,[])
        folds = list(annual_folds(train, "target_date"))
        self.assertEqual(len(folds),2)
        self.assertEqual(len(csv("regression_rolling_cv")),len(folds))
        for a,b in folds:
            self.assertLess(train.iloc[a].target_date.max(),train.iloc[b].target_date.min())
            self.assertLess(train.iloc[b].target_date.max(), CUT)
        with self.assertRaises(ValueError):
            list(annual_folds(test,"target_date"))

    def test_json_and_regression(self):
        models = csv("regression_model_comparison")
        self.assertEqual(len(models),len(self.s3["task_r1_attribution_models"]))
        for row,js in zip(models.itertuples(),self.s3["task_r1_attribution_models"]):
            self.assertEqual(row.model,js["model"])
            self.assertEqual(row.MAE_orig,js["MAE_orig"])
            self.assertEqual(None if pd.isna(row.AIC) else row.AIC,js["AIC"])
        self.assertIn("cos_doy", self.s2["vif_selected"])
        self.assertEqual(len(self.s3["lmm_diagnostics"]["station_acf"]),7)
        self.assertEqual(len(list((ROOT/"outputs/figures").glob("fig*.png"))),10)

    def test_forecast_selection_windows(self):
        d = csv("forecast_rolling_cv")
        loss = self.s3["forecast_interval"]["validation_mae"]
        self.assertEqual(set(loss), set(d.model))
        for name, group in d.groupby("model"):
            self.assertEqual(group.valid_from.tolist(),["2014-03-01","2014-06-01","2014-09-01","2014-12-01"])
            self.assertTrue((group.train_end < group.valid_from).all())
            self.assertEqual(group.valid_to.max(),"2015-02-28")
            self.assertAlmostEqual(np.average(group.MAE,weights=group.n),loss[name])

    def test_sensitivity_outputs(self):
        basis = csv("gam_basis_sensitivity")
        self.assertEqual(basis.groupby("basis").size().to_dict(),{8:4,10:4,12:4})
        np.testing.assert_allclose(basis.PM25,basis.standard+basis.weather+basis.unexplained)
        reference = csv("annual_weather_emission_decomposition")
        np.testing.assert_allclose(basis.loc[basis.basis==10,"weather"],reference.weather)
        audit = self.s3["meteorological_normalisation_trends"]["gam_normalised"]["weather_audit"]
        self.assertEqual(len(audit),12)
        for row in audit:
            self.assertAlmostEqual(row["covariance"], row["mean_weather"])
        rf = csv("rf_retransform_holdout")
        np.testing.assert_allclose(rf.bias,rf.predicted_mean-rf.observed_mean)
        self.assertTrue((rf.test_n==self.s3["sample_sizes"]["test"]).all())
        odds = csv("ordinal_sensitivity")
        self.assertTrue((odds.n==self.s4["train_n"]).all())
        np.testing.assert_allclose(odds.OR,np.exp(odds.beta))

    def test_real_scenarios(self):
        examples = csv("scenario_replay")
        self.assertEqual(examples.scenario.nunique(),4)
        cols = ["station","date","target_date"]
        scored = examples.merge(csv("forecast_holdout"),on=cols,validate="1:1")
        self.assertEqual(len(scored),4)
        for field in ["PM25_next","prediction","lower","upper"]:
            np.testing.assert_allclose(scored[field+"_x"],scored[field+"_y"],atol=1e-6)
        np.testing.assert_allclose(examples[["p0","p1","p2","p3"]].sum(axis=1),1.)
        np.testing.assert_allclose(scored.p3,scored.p_heavy,atol=1e-6)
        np.testing.assert_array_equal(examples.alert_r5,examples.p3>=1/6)

    def test_readme_summary(self):
        from release import metrics_text
        self.assertIn(metrics_text(), (ROOT/"README.md").read_text(encoding="utf8"))

    def test_decomposition(self):
        d = csv("annual_weather_emission_decomposition")
        np.testing.assert_allclose(d.fitted-d.pm25_gam_seasonal_norm,d.weather,atol=2e-7)
        np.testing.assert_allclose(d.pm25_obs-d.fitted,d.unexplained,atol=2e-7)
        for suffix in ("","_yoy","_vs_Y1"):
            expected = sum(d[k+suffix] for k in ("pm25_gam_seasonal_norm","weather","unexplained"))
            np.testing.assert_allclose(d["pm25_obs"+suffix],expected,atol=3e-7,equal_nan=True)
        np.testing.assert_allclose(d.pm25_obs.diff(),d.pm25_obs_yoy,atol=2e-7,equal_nan=True)
        trends = self.s3["meteorological_normalisation_trends"]["gam_normalised"]
        self.assertEqual(trends["months"],48)
        self.assertEqual([b["block_days"] for b in trends["sensitivity"]],[14,30,60])

    def test_probabilities_and_all_cost_ratios(self):
        d = csv("warning_holdout")
        y = d.heavy_poll_next.eq(1)
        p = d.probability
        self.assertTrue(p.between(0,1).all())
        row = next(m for m in self.s4["binary_models"] if m["model"].startswith("GAM-Logit"))
        self.assertAlmostEqual(roc_auc_score(y,p),row["ROC_AUC"],places=4)
        self.assertAlmostEqual(average_precision_score(y,p),row["PR_AUC"],places=4)
        costs = csv("cost_sensitive_thresholds")
        self.assertEqual(costs.cost_ratio_FN_to_FP.tolist(),list(range(1,11)))
        for c in costs.itertuples():
            r = c.cost_ratio_FN_to_FP
            self.assertAlmostEqual(c.bayes_optimal_threshold,1/(1+r))
            pred = p.ge(1/(1+r))
            totals = pred.groupby(d.target_date).sum()
            self.assertEqual((c.target_days,c.alert_days,c.six_station_days),
                             (len(totals),totals.gt(0).sum(),totals.ge(6).sum()))
            self.assertEqual((c.TP,c.FP,c.FN,c.TN),
                ((pred&y).sum(),(pred&~y).sum(),(~pred&y).sum(),(~pred&~y).sum()))
            self.assertAlmostEqual(c.TP/(c.TP+c.FN),c.opt_recall,places=4)
            self.assertAlmostEqual(c.TP/(c.TP+c.FP),c.opt_precision,places=4)
            baseline = r*costs.iloc[0].FN+costs.iloc[0].FP
            self.assertAlmostEqual(100*(1-(r*c.FN+c.FP)/baseline),c.cost_reduction_pct,places=2)

    def test_wald(self):
        w = self.s4["parallel_wald"]
        self.assertEqual(w["df"],2*len(w["per_feature"]))
        for row in w["per_feature"]:
            self.assertAlmostEqual(row["p_bonferroni"],min(1,row["p_value"]*w["features"]))
        self.assertEqual(sum(t["p_bonferroni"]<.05 for t in w["per_feature"]),w["n_adjusted"])
        cm = np.array(self.s4["confusion_matrices"]["multinomial_4class"])
        self.assertEqual(cm.sum(),self.s4["test_n"])
        row = next(m for m in self.s4["ordinal_models"] if m["model"].startswith("多项 Logistic"))
        self.assertAlmostEqual(np.trace(cm)/cm.sum(),row["Accuracy"],places=4)
        ordinal = csv("ordinal_classification_comparison").set_index("model")
        lda = ordinal.loc["LDA 同特征 (16 项)"]
        self.assertIn("QDA 同特征 (16 项)", ordinal.index)
        self.assertLess(lda.RPS, row["RPS"])
        self.assertGreater(lda.Macro_F1, row["Macro_F1"])
        self.assertLess(lda.Macro_AUC, row["Macro_AUC"])

    def test_calibration_split_and_width(self):
        from validation import grouped_intervals
        engine = joblib.load(ROOT/"outputs/models/regression_artifacts.joblib")
        columns = engine["forecast_features"]
        train, test = next_day(self.df, columns)
        cal = train[train.target_date >= "2015-03-01"]
        self.assertLess(cal.target_date.max(),test.target_date.min())
        x = test[["station","target_date"]+columns]
        params, assigned, endpoints = grouped_intervals(engine,cal,x)
        d = csv("paired_holdout")
        np.testing.assert_array_equal(assigned,d.group)
        np.testing.assert_allclose(endpoints,d[["group_lower","group_upper"]])
        self.assertEqual(params.n.sum(),len(cal))
        self.assertEqual(len(params),12)
        self.assertTrue(params.n.ge(20).all())
        np.testing.assert_allclose(params, csv("calibration_groups"))
        iv = csv("interval_comparison").set_index(["method", "subset"])
        for subset in ("heavy", "winter"):
            self.assertGreater(iv.loc[("stratified", subset), "coverage"], iv.loc[("pooled", subset), "coverage"])
        self.assertLess(iv.loc[("stratified", "spring"), "coverage"], iv.loc[("pooled", "spring"), "coverage"])
        self.assertLess(iv.loc[("stratified", "all"), "score"], iv.loc[("pooled", "all"), "score"])
        eta = engine["forecast_model"].predict(cal)
        np.testing.assert_allclose(params.loc[0,["cut_low","cut_high"]],np.quantile(eta,[1/3,2/3]))
        # 换序或单条推理不应改变分组界限和结果。
        rows = np.arange(len(test)-1,0,-61)
        _,_,batch = grouped_intervals(engine,cal,x.iloc[rows])
        np.testing.assert_allclose(batch,endpoints[rows])
        season = pd.to_datetime(d.target_date).dt.month % 12 // 3
        parts = {"all":d,"heavy":d[d.heavy_poll_next.eq(1)]}
        parts.update({name:d[season==k] for k,name in enumerate(("winter","spring","summer","autumn"))})
        for r in csv("interval_comparison").itertuples():
            block = parts[r.subset]
            y = block.PM25_next
            lo, hi = ((block.group_lower,block.group_upper) if r.method=="stratified" else (block.lower,block.upper))
            self.assertTrue((hi>=lo).all())
            self.assertEqual(len(y), r.n)
            self.assertAlmostEqual(y.between(lo,hi).mean(), r.coverage)
            self.assertEqual(((y<lo).sum(),(y>hi).sum()),(r.below,r.above))
            self.assertAlmostEqual((hi-lo).mean(), r.width)
            self.assertAlmostEqual(((hi-lo)+10*abs(y-y.clip(lo,hi))).mean(),r.score)

    def test_paired_costs(self):
        d = csv("paired_holdout")
        compare = csv("decision_comparison")
        self.assertEqual(len(compare),30)
        keys = ["station","date","target_date"]
        self.assertFalse(d.duplicated(keys).any())
        for name in ("warning_holdout","forecast_holdout"):
            src = csv(name)
            for field in src:
                if pd.api.types.is_numeric_dtype(d[field]):
                    np.testing.assert_allclose(d[field],src[field],rtol=1e-10)
                else:
                    self.assertTrue(d[field].equals(src[field]),field)
        y = d.heavy_poll_next.eq(1)
        for r in compare.itertuples():
            p = {"Logistic":d.logistic,"GAM-Logit":d.probability,"Ridge":d.p_heavy}[r.model]
            fire = p.ge(1/(1+r.ratio))
            self.assertEqual((r.FN,r.FP,r.TP,r.TN), ((y&~fire).sum(),(~y&fire).sum(),(y&fire).sum(),(~y&~fire).sum()))
            self.assertEqual(r.disagree_gam,(fire!=d.probability.ge(1/(1+r.ratio))).sum())
            self.assertEqual(r.alert_days,d.target_date[fire].nunique())
            self.assertEqual(r.loss,r.FN*r.ratio+r.FP)

    def test_offline_replay(self):
        from offline import payload,OUTPUT
        data = json.loads(OUTPUT.read_text(encoding="utf8").split('id="payload">',1)[1].split("</script>",1)[0])
        self.assertEqual(data,payload())
        self.assertEqual(len(data["rows"]),self.s4["test_n"])
        self.assertEqual(len(data["presets"]),4)
        for (name,i), case in zip(data["presets"],csv("scenario_replay").itertuples(), strict=True):
            self.assertEqual((name,data["rows"][i][2]),(case.scenario,case.target_date))
            self.assertAlmostEqual(data["rows"][i][9],case.prediction,places=5)

    def test_same_sample_baselines(self):
        comparison = csv("forecast_comparison")
        actual = csv("forecast_holdout")
        for key in ("date","station","target_date","PM25_next"):
            self.assertTrue(actual[key].equals(comparison[key]))
        self.assertEqual(comparison.columns[5], "OLS")
        y = comparison.PM25_next
        self.assertAlmostEqual((comparison.persistence-y).abs().mean(),
                               self.s3["forecast_interval"]["persistence_mae"],places=2)
        for row in self.s3["task_r2_nextday_forecast"]:
            pred = comparison[row["model"]]
            self.assertAlmostEqual((pred-y).abs().mean(),row["MAE_orig"],places=2)
            self.assertAlmostEqual(1-((pred-y)**2).sum()/((y-y.mean())**2).sum(),row["R2_orig"],places=4)
            if row["selected"]:
                np.testing.assert_allclose(pred,actual.prediction,atol=1e-6)

    def test_forecast_holdout(self):
        d = csv("forecast_holdout")
        detail = self.s3["forecast_interval"]
        winner = min(detail["validation_mae"],key=detail["validation_mae"].get)
        selected, = [r for r in self.s3["task_r2_nextday_forecast"] if r["selected"]]
        self.assertEqual(selected["model"],winner)
        self.assertEqual(detail["model"],winner)
        self.assertAlmostEqual((d.PM25_next-d.prediction).abs().mean(),selected["MAE_orig"],places=2)
        self.assertTrue((d.prediction+1e-4 >= 150*d.p_heavy).all())
        self.assertTrue(d.covered.equals(d.PM25_next.between(d.lower,d.upper)))
        season = pd.to_datetime(d.target_date).dt.month % 12 // 3
        groups = {"all":d,"above150":d[d.PM25_next>150]}
        groups.update({k:d[season==i] for i,k in enumerate(["winter","spring","summer","autumn"])})
        for key,group in groups.items():
            stats = detail["coverage_by_group"][key]
            self.assertEqual(len(group),stats["n"])
            self.assertAlmostEqual(group.covered.mean(),stats["coverage"],places=4)
            self.assertAlmostEqual((group.upper-group.lower).mean(),stats["mean_width"],places=2)

    def test_exported_forecast_distribution(self):
        model = joblib.load(ROOT/"outputs/models/regression_artifacts.joblib")
        train,test = next_day(self.df,model["forecast_features"])
        ncal = (train.target_date >= "2015-03-01").sum()
        self.assertEqual(ncal,len(model["calibration_errors"]))
        self.assertEqual(self.s3["forecast_interval"]["n_fit"],len(train)-ncal)
        mean,low,high,p = distribution(model,test.iloc[::29])
        self.assertTrue((p>=0).all())
        np.testing.assert_allclose(p.sum(axis=1),1)
        stored = csv("forecast_holdout").iloc[::29]
        np.testing.assert_allclose(np.c_[mean,low,high,p[:,3]],stored[["prediction","lower","upper","p_heavy"]],atol=1e-6)


class StreamlitViews(unittest.TestCase):
    def test_all_controls(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(ROOT/"code/app.py"), default_timeout=45).run()
        def check():
            self.assertFalse(list(app.exception), [e.message for e in app.exception])
            return " ".join(t.value for t in app.markdown)
        check()
        pages = app.sidebar.radio[0].options
        self.assertEqual(len(pages),5)
        for page in pages[1:]:
            app.sidebar.radio[0].set_value(page).run()
            check()
            if page==pages[1]:
                self.assertIn("高值处理",check())
                self.assertIn("普通最小二乘",check())
                bands = app.segmented_control(key="hours_band").options
                source = read_panel(ROOT/"data")
                masks = (source.PM25_valid_hrs.lt(6), source.PM25_valid_hrs.between(6,19),
                         source.PM25_valid_hrs.ge(20))
                for band,mask in zip(bands,masks,strict=True):
                    app.segmented_control(key="hours_band").set_value(band).run()
                    check()
                    shown, = [t.value for t in app.dataframe if "原始均值" in t.value.columns]
                    np.testing.assert_allclose(shown["模型输入"],source.loc[mask,"PM25"])
            if page==pages[3]:
                for c in csv("cost_sensitive_thresholds").itertuples():
                    app.slider[0].set_value(float(c.cost_ratio_FN_to_FP)).run()
                    body = check()
                    self.assertIn(f"当前阈值为 {1/(1+c.cost_ratio_FN_to_FP):.2%}",body)
                    summaries = [t.value for t in app.dataframe if "与 GAM-Logit 判定不同" in t.value.columns]
                    self.assertEqual(len(summaries),1)
                    self.assertEqual(summaries[0].iloc[1]["漏报"], c.FN)
                    for value in (f"{c.bayes_optimal_threshold:.3f}",f"{c.opt_precision:.1%}",
                                  f"{c.opt_recall:.1%}",f"{c.cost_reduction_pct:.1f}%",f"漏报 {c.FN}",f"{c.alert_days} 天",f"{c.TP+c.FP} 条站点预警"):
                        self.assertIn(value,body)
        options = app.segmented_control[0].options
        self.assertEqual(len(options),5)
        for preset in options:
            app.segmented_control[0].set_value(preset).run()
            body = check()
            self.assertIn("重污染概率",body)
            if preset != "自选站点日":
                case = csv("scenario_replay").set_index("scenario").loc[preset]
                self.assertIn(f"次日实测 {case.PM25_next:.2f}",body)
                self.assertIn(f"重污染概率 {case.p3:.1%}",body)
        app.checkbox(key="custom_inputs").check().run()
        check()
        self.assertEqual(len(app.number_input),8)
        app.number_input[0].set_value(175.).run()
        app.selectbox[-1].set_value("NW · 西北风").run()
        app.slider[0].set_value(6).run()
        self.assertIn("修改后的假设条件",check())
        self.assertIn("不评分"," ".join(c.value for c in app.caption))
        self.assertNotRegex(check(),r"次日实测 [0-9]")
